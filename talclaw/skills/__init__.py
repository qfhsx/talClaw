"""
技能加载系统 — s07 Skill Loading

核心问题：
  把所有规范文档塞进 system prompt（假设 6500 行），
  每次调用 LLM 都带着，但 99% 内容和当前任务无关。

解决方案（两层设计）：

  ┌─────────────────────────────────────────────────────┐
  │ 层 1: 目录（技能清单）                               │
  │   - 位置: system prompt                             │
  │   - 时机: 启动时注入                                 │
  │   - 代价: ~100 tokens/技能                          │
  │   - 内容: 技能名称 + 简短描述 + 触发条件             │
  │                                                      │
  │ 层 2: 内容（技能详情）                               │
  │   - 位置: tool_result                               │
  │   - 时机: Agent 调 load_skill 时                     │
  │   - 代价: ~2000 tokens/技能                         │
  │   - 内容: 完整的 SKILL.md                           │
  └─────────────────────────────────────────────────────┘

设计类比：
  和操作系统的按需分页（demand paging）是同一个设计模式。
  不是把所有知识塞进 prompt，而是建立一个索引让 Agent 知道
  "有什么可用的"，需要时再加载。

技能 vs 工具的区别：
  - 工具是"手"——提供行动能力
  - 技能是"脑"——提供知识和指导
  一个技能可能描述"使用 pytest 的最佳实践"，
  不提供新工具，但告诉 Agent 怎么写测试。

Learn from: s07_skill_loading
"""

import os
import yaml
from pathlib import Path
from talclaw.tools import BaseTool, ToolResult, registry
from talclaw.config import config


# ============================================================
# 第一部分：技能定义
# ============================================================

class Skill:
    """
    单个技能的定义。
    
    SKILL.md 格式示例：
    
      ---
      name: pytest-testing
      description: pytest 测试最佳实践
      when_to_use: 编写或运行 Python 测试时
      ---
      
      # pytest 测试指南
      
      1. 测试文件命名: test_*.py
      2. 使用 fixtures 而非 setUp/tearDown
      ...
    
    frontmatter 是 YAML 格式的元数据，
    正文是 Markdown 格式的详细指导。
    """
    
    def __init__(self, name: str, description: str, 
                 content: str, path: Path, 
                 when_to_use: str = ""):
        self.name = name                         # 技能名称
        self.description = description           # 简短描述（用于目录）
        self.when_to_use = when_to_use           # 触发条件
        self.content = content                   # 完整内容（Markdown）
        self.path = path                         # 文件路径
    
    def to_index_entry(self) -> str:
        """
        生成目录条目（轻量级，约 100 tokens）。
        
        注入到 system prompt 中，让 Agent 知道这个技能的存在。
        Agent 看到后如果觉得需要，会调用 load_skill 加载完整内容。
        """
        parts = [f"- **{self.name}**: {self.description}"]
        if self.when_to_use:
            parts.append(f"  (使用场景: {self.when_to_use})")
        return "\n".join(parts)


# ============================================================
# 第二部分：技能加载器
# ============================================================

class SkillLoader:
    """
    技能加载器 — 发现和管理技能文件。
    
    扫描技能目录，解析 SKILL.md 文件，
    提供目录索引和按需加载能力。
    """
    
    def __init__(self, skills_dir: Path = None):
        self.skills_dir = skills_dir or config.skills_dir
        self._skills: dict[str, Skill] = {}
        self._loaded = False
    
    def discover(self) -> list[Skill]:
        """
        扫描技能目录，发现所有可用技能。
        
        扫描规则：
          1. 遍历 skills_dir 下的所有子目录
          2. 查找每个子目录中的 SKILL.md
          3. 解析 YAML frontmatter 和 Markdown 正文
        
        SKILL.md 格式：
          ---
          name: skill-name
          description: 简短描述
          when_to_use: 可选触发条件
          ---
          正文内容（Markdown）
        """
        if self._loaded:
            return list(self._skills.values())
        
        skills = []
        
        if not self.skills_dir.exists():
            self._loaded = True
            return skills
        
        for item in self.skills_dir.iterdir():
            if not item.is_dir():
                continue
            
            skill_file = item / "SKILL.md"
            if not skill_file.exists():
                continue
            
            try:
                skill = self._parse_skill_file(skill_file)
                if skill:
                    skills.append(skill)
                    self._skills[skill.name] = skill
            except Exception:
                # 跳过解析失败的技能文件
                continue
        
        self._loaded = True
        return skills
    
    def _parse_skill_file(self, filepath: Path) -> Skill | None:
        """
        解析 SKILL.md 文件。
        
        解析 YAML frontmatter（在 --- 之间）和 Markdown 正文。
        """
        with open(filepath, "r", encoding="utf-8") as f:
            raw = f.read()
        
        # 解析 frontmatter
        if raw.startswith("---"):
            parts = raw.split("---", 2)
            if len(parts) >= 3:
                try:
                    meta = yaml.safe_load(parts[1]) or {}
                except yaml.YAMLError:
                    meta = {}
                content = parts[2].strip()
            else:
                meta = {}
                content = raw
        else:
            meta = {}
            content = raw
        
        name = meta.get("name", filepath.parent.name)
        description = meta.get("description", "")
        when_to_use = meta.get("when_to_use", "")
        
        if not description:
            # 无描述的技能没有价值（无法在目录中展示）
            return None
        
        return Skill(
            name=name,
            description=description,
            when_to_use=when_to_use,
            content=content,
            path=filepath,
        )
    
    def get(self, name: str) -> Skill | None:
        """按名称获取技能"""
        self.discover()
        return self._skills.get(name)
    
    def get_index(self) -> str:
        """
        生成技能目录索引。
        
        这个索引会被注入到 system prompt 中（s10）。
        只包含名称和简短描述，不包含详细内容。
        代价约 100 tokens/技能。
        
        如果 Agent 看到某个技能可能有用，
        它会调用 load_skill 工具来加载完整内容。
        """
        skills = self.discover()
        if not skills:
            return "（当前没有可用的技能）"
        
        lines = ["可用技能:"]
        for skill in skills:
            lines.append(skill.to_index_entry())
        
        return "\n".join(lines)
    
    @property
    def skill_count(self) -> int:
        """已发现的技能数量"""
        self.discover()
        return len(self._skills)


# ============================================================
# 第三部分：load_skill 工具
# ============================================================

class LoadSkillTool(BaseTool):
    """
    技能加载工具 — 按需加载技能详情。
    
    Agent 看到目录中的技能名后，
    调用 load_skill(name) 来获取完整内容。
    
    这个模式将"知识发现"和"知识加载"分离：
      - 目录（便宜，常驻 system prompt）
      - 内容（昂贵，按需加载）
    
    在 token 成本模型下，这种设计直接转化为经济效益。
    """
    
    def __init__(self, loader: SkillLoader):
        self.loader = loader
    
    @property
    def name(self) -> str:
        return "load_skill"
    
    @property
    def description(self) -> str:
        return (
            "加载指定技能的完整文档。"
            "在开始需要特定领域知识的任务前调用此工具。"
            "加载后的内容会在当前对话中保持可用。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "要加载的技能名称"
                },
            },
            "required": ["name"],
        }
    
    def execute(self, name: str = "", **kwargs) -> ToolResult:
        skill = self.loader.get(name)
        if not skill:
            available = ", ".join(self.loader._skills.keys())
            return ToolResult(
                content=f"未找到技能 '{name}'。可用技能: {available or '(无)'}",
                error=True,
            )
        
        return ToolResult(
            content=f"# 技能: {skill.name}\n\n{skill.content}",
            metadata={"skill_name": skill.name},
        )


# ============================================================
# 注册技能工具
# ============================================================

skill_loader = SkillLoader()
registry.register(LoadSkillTool(skill_loader))
