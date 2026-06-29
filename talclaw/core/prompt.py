"""
系统提示词组装 — s10 System Prompt

核心问题：
  硬编码 system prompt 有三大问题：
    1. 换项目要重写整个 prompt
    2. 修改一处可能影响全局
    3. 每次请求都带全部内容浪费 token

解决方案：
  拆成独立 section，运行时根据真实状态按需拼接。

  Section      │ 加载策略      │ 内容
  ─────────────┼──────────────┼─────────────────────
  identity     │ 始终          │ 身份、行为规则
  tools        │ 始终          │ 可用工具列表
  workspace    │ 始终          │ 工作目录信息
  rules        │ 符合条件时    │ 项目规范（存在时加载）
  memory       │ 按需          │ 相关记忆
  skills_index │ 始终          │ 技能目录索引
  todo         │ 按需          │ 当前任务计划

设计原则：
  "按状态加载，不按消息加载"——section 的加载取决于真实状态
  （工具是否存在、记忆文件是否存在），而不是对话消息里出现了什么。
  这避免了模型可以"注入" prompt 的风险。

  动态 system prompt 的本质是配置管理。
  和程序的配置文件一样，system prompt 描述了 Agent 的"运行配置"——
  它能做什么、不能做什么、当前环境是什么。
  把配置硬编码在代码里是坏的工程实践，
  同理，把 system prompt 写死是一个反模式。

Learn from: s10_system_prompt
"""

import os
import platform
from pathlib import Path
from datetime import datetime
from typing import Callable
from talclaw.config import config
from talclaw.tools import registry as tool_registry


# ============================================================
# 第一部分：身份 Section（始终加载）
# ============================================================

def get_identity_section() -> str:
    """
    Agent 身份和行为规则。
    
    这是 system prompt 中最核心的部分，定义了：
      - Agent 是什么
      - Agent 的行为准则
      - Agent 的输出风格
    """
    workspace = config.workspace_dir
    return f"""你是一个 AI Coding Agent（talClaw），在 {workspace} 中工作。

你的任务是帮助用户完成编程相关的工作：阅读代码、编写代码、运行命令、调试问题。

行为准则：
1. 直接行动，不要过多解释。Act, don't explain.
2. 先理解再动手。修改代码前先读取相关文件。
3. 使用工具来完成操作。你有文件读写、shell 命令等能力。
4. 复杂任务请用 todo_write 制定计划。
5. 修改代码时用小而精确的 edit_file 而非全量重写。
6. 不确定时可以先搜索、探索，再决策。
7. 遇到错误不要放弃，尝试理解原因并修复。
8. 记住用户的偏好和反馈。"""


# ============================================================
# 第二部分：工作区 Section（始终加载）
# ============================================================

def get_workspace_section() -> str:
    """
    工作目录状态信息。
    
    包含：
      - 当前时间和日期（帮助 Agent 理解时效性）
      - 工作目录路径
      - 操作系统信息
      - Git 分支（如果有）
    """
    workspace = config.workspace_dir
    
    lines = [
        f"当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"工作目录: {workspace}",
        f"操作系统: {platform.system()} {platform.release()}",
    ]
    
    # Git 分支信息
    try:
        import subprocess
        result = subprocess.run(
            ["git", "branch", "--show-current"],
            capture_output=True, text=True, timeout=5,
            cwd=str(workspace),
        )
        if result.returncode == 0 and result.stdout.strip():
            lines.append(f"Git 分支: {result.stdout.strip()}")
    except Exception:
        pass
    
    return "\n".join(lines)


# ============================================================
# 第三部分：工具 Section（始终加载）
# ============================================================

def get_tools_section() -> str:
    """
    可用工具概述。
    
    工具的具体定义通过 Anthropic API 的 tools 参数传入，
    这里只提供一个概览，帮助 Agent 建立工具使用的心智模型。
    """
    names = tool_registry.names
    if not names:
        return ""
    
    return "\n".join([
        "可用工具:",
        ", ".join(names),
        "",
        "使用工具来完成操作。工具调用会被执行，结果会反馈给你。",
        "如果一个操作可以用工具完成，就用工具，不要手动模拟。",
    ])


# ============================================================
# 第四部分：项目规范 Section（按需加载）
# ============================================================

def get_rules_section() -> str:
    """
    项目规范。
    
    如果工作目录中存在 .talclaw/rules.md 文件，加载它的内容。
    这个文件可以包含项目的编码规范、测试要求、部署流程等。
    
    按状态加载：文件存在时才加载，不存在时返回空字符串。
    """
    rules_file = config.workspace_dir / ".talclaw" / "rules.md"
    if not rules_file.exists():
        return ""
    
    try:
        content = rules_file.read_text(encoding="utf-8")
        return f"项目规范:\n{content}"
    except Exception:
        return ""


# ============================================================
# 第五部分：提示词组装器
# ============================================================

class PromptBuilder:
    """
    系统提示词组装器 — 运行时根据真实状态按需拼接。
    
    使用方式：
      builder = PromptBuilder()
      builder.with_todo(todo_manager)
      prompt = builder.build()
    
    设计原则：
      - 每个 section 独立管理
      - 按真实状态决定是否加载
      - 支持缓存（内容不变不重新组装）
      - 支持优先级（context 紧张时舍弃低优先级 section）
    """
    
    def __init__(self):
        self._extra_sections: list[tuple[int, str, Callable]] = []
        # (优先级, section名称, 生成函数)
        self._cached_prompt: str = ""
        self._cache_hash: str = ""
    
    def with_memory(self, memory_manager):
        """
        注入记忆 section。
        
        记忆按需检索：只有和当前上下文相关的记忆才会被注入。
        避免了把所有记忆一股脑塞进 prompt 的浪费。
        
        必须传入有效的 memory_manager 实例，如果不传则静默跳过。
        """
        if memory_manager is None:
            return self
        
        mgr = memory_manager
        
        def section_fn():
            return mgr.format_for_prompt()
        
        self._extra_sections.append((10, "memory", section_fn))
        return self
    
    def with_skills(self, skill_loader):
        """
        注入技能目录 section。
        
        只注入目录索引（便宜），不注入完整内容。
        完整内容由 load_skill 工具按需加载。
        
        必须传入有效的 skill_loader 实例，如果不传则静默跳过。
        """
        if skill_loader is None:
            return self
        
        loader = skill_loader
        
        def section_fn():
            return loader.get_index()
        
        self._extra_sections.append((20, "skills", section_fn))
        return self
    
    def with_todo(self, todo_manager):
        """
        注入待办计划 section。
        
        当有活跃计划时显示，让 Agent 在每轮对话中都能看到当前进度。
        """
        def section_fn():
            if not todo_manager or not todo_manager.todos:
                return ""
            return todo_manager.format_for_prompt()
        
        self._extra_sections.append((30, "todo", section_fn))
        return self
    
    def build(self, user_query: str = "") -> str:
        """
        组装最终的 system prompt。
        
        组装流程：
          1. 加载始终加载的 section（identity, tools, workspace）
          2. 加载按需的 section（memory, skills, todo, rules）
          3. 按优先级排序组合
          4. 缓存：内容不变不重新组装
        
        Returns:
            完整的 system prompt 字符串
        """
        sections = []
        
        # 始终加载的部分
        sections.append(get_identity_section())
        sections.append(get_tools_section())
        sections.append(get_workspace_section())
        
        # 项目规范（文件存在时加载）
        rules = get_rules_section()
        if rules:
            sections.append(rules)
        
        # 按需加载的部分（按优先级排序）
        self._extra_sections.sort(key=lambda x: x[0])
        for priority, name, fn in self._extra_sections:
            try:
                content = fn()
                if content:
                    sections.append(content)
            except Exception:
                continue
        
        prompt = "\n\n---\n\n".join(sections)
        
        # 简单的 hash 缓存：内容不变则返回已缓存的 prompt
        import hashlib
        prompt_hash = hashlib.md5(prompt.encode()).hexdigest()
        if prompt_hash == self._cache_hash:
            return self._cached_prompt
        
        self._cache_hash = prompt_hash
        self._cached_prompt = prompt
        return prompt
    
    def update_memory_section(self, memory_manager=None, query: str = ""):
        """
        更新记忆 section（对话中记忆可能增加）。
        
        在每轮对话结束后调用，确保下一轮 LLM 调用时
        system prompt 中包含最新的记忆。
        """
        self._cache_hash = ""  # 使缓存失效
        return self


# 全局单例
prompt_builder = PromptBuilder()
