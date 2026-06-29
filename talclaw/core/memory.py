"""
记忆系统 — s09 Memory

核心问题：
  autoCompact 丢细节，新开会话连摘要都没了。
  Agent 需要一个跨压缩、跨会话、不丢失的持久存储。

解决方案：
  文件系统作为记忆仓库，三个子系统协同工作：

四类记忆：

  类型      │ 回答什么                   │ 示例
  ──────────┼───────────────────────────┼─────────────────────
  user      │ 用户的偏好/习惯             │ "用 tab 不用空格"
  feedback  │ 用户对 Agent 行为的反馈     │ "别 mock 数据库"
  project   │ 项目当前状态/背景          │ "auth 模块正在重写"
  reference │ 东西在哪找                 │ "CI 在 INGEST-42"

三个子系统：

  1. 提取（每轮结束）：检查对话中是否有值得记住的信息
  2. 加载（每轮开始）：索引常驻 SYSTEM；选出相关记忆注入
  3. 整理（阈值触发）：去重、合并矛盾、淘汰过时记忆

核心认知跃迁（睡眠巩固类比）：
  压缩是"减法"——删掉不重要的。
  记忆是"加法"——把重要的复制到持久层。
  两者协同：压缩前先把关键信息写入记忆 →
            压缩安全地丢弃细节 →
            新会话从记忆恢复上下文。

  这和人类的"睡眠巩固"过程惊人相似：
  海马体把短期记忆巩固为长期记忆。
  Agent 的压缩+记忆做同样的事。

按需加载 vs 全量加载：
  记忆不是全塞进 prompt，而是用语义选择（关键词匹配）。
  这和 RAG（检索增强生成）是一样的设计：
  索引 → 检索 → 注入。

Learn from: s09_memory
"""

import json
import re
import os
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from talclaw.config import config


# ============================================================
# 第一部分：记忆条目
# ============================================================

@dataclass
class MemoryEntry:
    """
    单条记忆。
    
    每条记忆存储在 .talclaw/memory/ 目录下的独立 JSON 文件中。
    文件名使用记忆 ID，保证唯一性和可追溯性。
    """
    memory_id: str                        # 唯一标识
    memory_type: str                      # user | feedback | project | reference
    title: str                            # 记忆标题（用于检索）
    content: str                          # 记忆内容
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    access_count: int = 0                 # 访问次数（用于热度排序）
    last_accessed: str = ""               # 最后访问时间
    tags: list[str] = field(default_factory=list)  # 标签（辅助检索）
    
    def to_dict(self) -> dict:
        return {
            "memory_id": self.memory_id,
            "memory_type": self.memory_type,
            "title": self.title,
            "content": self.content,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "access_count": self.access_count,
            "last_accessed": self.last_accessed,
            "tags": self.tags,
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> "MemoryEntry":
        return cls(**d)
    
    def mark_accessed(self):
        """标记记忆被访问"""
        self.access_count += 1
        self.last_accessed = datetime.now().isoformat()
    
    @property
    def filepath(self) -> Path:
        """记忆文件存储路径"""
        return config.memory_dir / f"{self.memory_id}.json"


# ============================================================
# 第二部分：记忆管理器
# ============================================================

class MemoryManager:
    """
    记忆管理器 — 提取、存储、检索、整理。
    
    三个核心流程：
    
    1. 提取（extract）：对话结束后，判断是否有值得记忆的信息
    2. 检索（retrieve）：对话开始前，按关键词提取相关记忆
    3. 整理（consolidate）：定期清理重复/矛盾/过时的记忆
    
    整理（Consolidation）是最容易被忽略的环节：
      很多记忆系统只管写不管整理，很快就变成垃圾场——
      重复记忆、矛盾记忆、过时记忆堆积。
      Consolidation 是记忆系统的"垃圾回收"。
    """
    
    def __init__(self):
        self.memory_dir = config.memory_dir
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self._index: dict[str, MemoryEntry] = {}
        self._client = None  # LLM 客户端，用于智能提取
        self._load_all()
    
    def set_client(self, client):
        """设置 LLM 客户端，启用智能记忆提取"""
        self._client = client
    
    # ----------------------------------------------------------
    # 基础操作
    # ----------------------------------------------------------
    
    def _load_all(self):
        """加载所有记忆到内存索引"""
        self._index.clear()
        for filepath in self.memory_dir.glob("*.json"):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    entry = MemoryEntry.from_dict(json.load(f))
                    self._index[entry.memory_id] = entry
            except (json.JSONDecodeError, KeyError):
                continue
    
    def _save(self, entry: MemoryEntry):
        """保存单条记忆到文件"""
        entry.updated_at = datetime.now().isoformat()
        with open(entry.filepath, "w", encoding="utf-8") as f:
            json.dump(entry.to_dict(), f, ensure_ascii=False, indent=2)
        self._index[entry.memory_id] = entry
    
    def add(self, memory_type: str, title: str, content: str, 
            tags: list[str] = None) -> MemoryEntry:
        """
        添加一条新记忆。
        
        自动生成 ID，去重检查（同标题的记忆会更新而非新增）。
        """
        # 检查是否有同标题的现有记忆
        for existing in self._index.values():
            if existing.title.lower() == title.lower():
                # 更新已有记忆
                existing.content = content
                existing.tags = tags or []
                self._save(existing)
                return existing
        
        # 创建新记忆
        entry = MemoryEntry(
            memory_id=f"mem_{datetime.now().strftime('%Y%m%d%H%M%S')}_{len(self._index)}",
            memory_type=memory_type,
            title=title,
            content=content,
            tags=tags or [],
        )
        self._save(entry)
        return entry
    
    def delete(self, memory_id: str) -> bool:
        """删除一条记忆"""
        entry = self._index.pop(memory_id, None)
        if entry and entry.filepath.exists():
            entry.filepath.unlink()
            return True
        return False
    
    @property
    def count(self) -> int:
        """记忆总数"""
        return len(self._index)
    
    @property
    def needs_consolidation(self) -> bool:
        """判断是否需要整理（超过 15 条时触发）"""
        return self.count >= 15
    
    # ----------------------------------------------------------
    # 检索（Retrieve）
    # ----------------------------------------------------------
    
    def retrieve(self, query: str, max_results: int = 5) -> list[MemoryEntry]:
        """
        按关键词检索相关记忆。
        
        使用简单的 TF（词频）匹配，不依赖外部检索库。
        进阶方案：使用 embedding 做语义检索（需要 vector DB）。
        
        检索策略：
          1. 将查询分词
          2. 对每条记忆计算匹配分数
          3. 按分数 + 访问热度排序
          4. 返回 top-N
        """
        query_terms = self._tokenize(query.lower())
        if not query_terms:
            return []
        
        scored = []
        for entry in self._index.values():
            score = self._score_entry(entry, query_terms)
            if score > 0:
                scored.append((score, entry))
        
        # 按分数降序排列，取前 N 条
        scored.sort(key=lambda x: x[0], reverse=True)
        results = [entry for _, entry in scored[:max_results]]
        
        # 标记访问
        for entry in results:
            entry.mark_accessed()
        
        return results
    
    def _tokenize(self, text: str) -> list[str]:
        """
        分词：英文按空格，中文按 bigram 切分。
        
        中文无空格，query.split() 对中文无效。
        使用 bigram（二字组合）作为中文检索的最小单元。
        同时保留英文单词和数字。
        """
        terms = []
        # 提取英文单词和数字
        for m in re.finditer(r'[a-zA-Z0-9]+', text):
            terms.append(m.group())
        # 提取中文字符并做 bigram
        chinese_chars = re.sub(r'[a-zA-Z0-9\s]+', '', text)
        if len(chinese_chars) >= 2:
            for i in range(len(chinese_chars) - 1):
                terms.append(chinese_chars[i:i+2])
        elif len(chinese_chars) == 1:
            terms.append(chinese_chars)
        return terms
    
    def _score_entry(self, entry: MemoryEntry, terms: list[str]) -> int:
        """
        计算记忆条目与查询关键词的匹配分数。
        
        匹配权重：
          - 标题匹配: 3 分/词
          - 内容匹配: 1 分/词
          - 标签匹配: 2 分/词
          - 访问热度加成: 每 10 次访问 +1 分
        """
        title_lower = entry.title.lower()
        content_lower = entry.content.lower()
        tags_lower = [t.lower() for t in entry.tags]
        
        score = 0
        for term in terms:
            if term in title_lower:
                score += 3
            if term in content_lower:
                score += 1
            for tag in tags_lower:
                if term in tag:
                    score += 2
        
        # 热度加成
        score += entry.access_count // 10
        
        return score
    
    # ----------------------------------------------------------
    # 提取（Extract）
    # ----------------------------------------------------------
    
    def extract_from_conversation(self, messages: list[dict]) -> list[MemoryEntry]:
        """
        从对话中提取值得记忆的信息。
        
        策略：LLM 智能提取优先，关键词匹配兜底。
        
        提取规则（LLM 模式）：
          让 LLM 通读整个对话，自主判断哪些信息值得跨会话保留。
          四种记忆类型：user / feedback / project / reference
        
        提取规则（关键词兜底，LLM 不可用时）：
          1. 用户偏好（"我喜欢"等模式）
          2. 用户反馈（"不要"、"以后"等模式）
        
        返回新提取的记忆条目列表。
        """
        # 优先使用 LLM 智能提取
        if self._client:
            try:
                llm_memories = self._extract_with_llm(messages)
                if llm_memories:
                    return llm_memories
            except Exception:
                pass  # LLM 提取失败，回退到关键词
        
        # 关键词提取（兜底方案）
        return self._extract_by_keywords(messages)
    
    def _extract_with_llm(self, messages: list[dict]) -> list[MemoryEntry]:
        """
        使用 LLM 从对话中智能提取记忆。
        
        让 LLM 阅读完整对话，自主判断值得跨会话保留的信息。
        比关键词匹配更准确，能捕捉隐式偏好和项目背景。
        """
        # 构建提取提示
        conversation_text = self._format_messages_for_extraction(messages)
        
        prompt = f"""你是一个记忆提取系统。请阅读以下用户与 AI 编程助手的对话，提取值得跨会话保留的信息。

只提取真正有价值的信息，不要提取琐碎细节。如果没有值得记住的内容，返回空列表。

四种记忆类型：
- user: 用户的偏好、习惯、工作方式（如"用户喜欢用 tab 缩进"）
- feedback: 用户对 AI 行为的反馈（如"用户说不要 mock 数据库"）
- project: 项目当前状态、架构决策、进展（如"正在将 auth 模块从 JWT 迁移到 OAuth"）
- reference: 关键信息的位置（如"CI 配置在 .github/workflows/"）

返回 JSON（只返回 JSON，不要其他内容）：
{{"memories": [
  {{"type": "project", "title": "简短标题", "content": "详细内容", "tags": ["tag1", "tag2"]}},
  ...
]}}

对话：
{conversation_text}"""

        response = self._client.messages.create(
            model=config.model_id,
            system="只返回 JSON，不要任何解释。",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1024,
        )
        
        # 解析 LLM 响应
        response_text = ""
        for block in response.content:
            if hasattr(block, 'text'):
                response_text += block.text
            elif isinstance(block, dict) and block.get('type') == 'text':
                response_text += block.get('text', '')
        
        return self._parse_llm_memories(response_text)
    
    def _format_messages_for_extraction(self, messages: list[dict]) -> str:
        """将对话消息格式化为 LLM 可读的文本"""
        lines = []
        for msg in messages[-20:]:  # 只取最近 20 条，防止超长
            role = msg.get("role", "?")
            content = msg.get("content", "")
            
            if isinstance(content, list):
                # Anthropic content blocks: 只提取文本
                texts = []
                for block in content:
                    if isinstance(block, dict):
                        if block.get("type") == "text":
                            texts.append(block.get("text", ""))
                        elif block.get("type") == "tool_use":
                            texts.append(f"[调用工具: {block.get('name', '?')}]")
                        elif block.get("type") == "tool_result":
                            result_text = str(block.get("content", ""))[:200]
                            texts.append(f"[工具结果: {result_text}]")
                    elif hasattr(block, 'type'):
                        if block.type == "text":
                            texts.append(getattr(block, 'text', ''))
                        elif block.type == "tool_use":
                            texts.append(f"[调用工具: {getattr(block, 'name', '?')}]")
                content = "\n".join(texts)
            
            content = str(content)[:500]  # 每条消息截断
            lines.append(f"[{role}]: {content}")
        
        return "\n\n".join(lines)
    
    def _parse_llm_memories(self, response_text: str) -> list[MemoryEntry]:
        """解析 LLM 返回的 JSON 记忆列表"""
        # 提取 JSON（LLM 可能包裹在 markdown 代码块中）
        json_match = re.search(r'\{[\s\S]*\}', response_text)
        if not json_match:
            return []
        
        try:
            data = json.loads(json_match.group())
        except json.JSONDecodeError:
            return []
        
        entries = []
        for item in data.get("memories", []):
            entry = self.add(
                memory_type=item.get("type", "reference"),
                title=item.get("title", "未命名记忆"),
                content=item.get("content", ""),
                tags=item.get("tags", []),
            )
            entries.append(entry)
        
        return entries
    
    def _extract_by_keywords(self, messages: list[dict]) -> list[MemoryEntry]:
        """
        关键词启发式提取（LLM 不可用时的兜底方案）。
        """
        extracted = []
        
        for msg in messages:
            if msg.get("role") != "user":
                continue
            
            content = msg.get("content", "")
            if isinstance(content, list):
                continue
            
            if any(kw in content for kw in ["我喜欢", "我更喜欢", "偏好", "习惯用", "一直用"]):
                entry = self.add(
                    memory_type="user",
                    title=f"偏好: {content[:50]}...",
                    content=content,
                    tags=["preference"],
                )
                extracted.append(entry)
            
            if any(kw in content for kw in ["不要", "以后", "总是", "请用", "请使用"]):
                entry = self.add(
                    memory_type="feedback",
                    title=f"反馈: {content[:50]}...",
                    content=content,
                    tags=["feedback"],
                )
                extracted.append(entry)
        
        return extracted
    
    # ----------------------------------------------------------
    # 整理（Consolidate）
    # ----------------------------------------------------------
    
    def consolidate(self) -> int:
        """
        整理记忆：去重相似、合并矛盾。
        
        使用简单的标题相似度匹配。
        进阶方案：让 LLM 做语义层面的去重和合并。
        
        两阶段执行：先收集要删除的 ID，再统一删除，
        避免在遍历过程中修改 _index 导致遗漏或重复删除。
        
        Returns:
            清理的记忆数量
        """
        removed = 0
        to_delete: set[str] = set()
        
        entries = list(self._index.values())
        
        for i, entry in enumerate(entries):
            if entry.memory_id in to_delete:
                continue
            for j in range(i + 1, len(entries)):
                other = entries[j]
                if other.memory_id in to_delete:
                    continue
                
                # 标题高度相似 → 认为是重复记忆
                similarity = self._title_similarity(entry.title, other.title)
                if similarity > 0.8:
                    # 保留更新的那条，删除旧的
                    if entry.updated_at >= other.updated_at:
                        to_delete.add(other.memory_id)
                    else:
                        to_delete.add(entry.memory_id)
                        break  # entry 被标记删除，跳出内层循环
        
        for mid in to_delete:
            self.delete(mid)
            removed += 1
        
        return removed
    
    def _title_similarity(self, title1: str, title2: str) -> float:
        """计算两个标题的相似度（Jaccard 相似度）"""
        words1 = set(title1.lower().split())
        words2 = set(title2.lower().split())
        if not words1 or not words2:
            return 0.0
        intersection = words1 & words2
        union = words1 | words2
        return len(intersection) / len(union)
    
    # ----------------------------------------------------------
    # 格式化输出
    # ----------------------------------------------------------
    
    def format_for_prompt(self, query: str = "", max_results: int = 5) -> str:
        """
        格式化记忆，用于注入到 system prompt 中（s10）。
        
        如果提供了 query，会检索相关记忆；
        否则返回最常访问的记忆。
        """
        if query:
            entries = self.retrieve(query, max_results)
        else:
            # 返回最常访问的记忆
            entries = sorted(
                self._index.values(),
                key=lambda e: e.access_count,
                reverse=True,
            )[:max_results]
        
        if not entries:
            return ""
        
        lines = ["相关记忆:"]
        for entry in entries:
            type_label = {
                "user": "用户偏好",
                "feedback": "用户反馈",
                "project": "项目背景",
                "reference": "参考信息",
            }.get(entry.memory_type, entry.memory_type)
            
            lines.append(f"- [{type_label}] {entry.title}")
            if len(entry.content) > 200:
                lines.append(f"  {entry.content[:200]}...")
            else:
                lines.append(f"  {entry.content}")
        
        return "\n".join(lines)


# 全局单例
memory_manager = MemoryManager()
