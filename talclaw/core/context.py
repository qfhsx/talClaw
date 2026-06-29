"""
上下文压缩系统 — s08 Context Compact

核心问题：
  Agent 读了大文件、跑了大量命令，messages 列表堆满。
  上下文窗口满了 API 直接拒绝。
  即使没满，早期信息被"挤出"注意力，Agent 表现下降。

解决方案（四层压缩策略）：
  便宜的（零 API 调用）先跑，贵的（需要 LLM 摘要）后跑。

  ┌──────────┬─────────────┬──────┬─────────────────────┐
  │ 层       │ 名称         │ API  │ 代价    触发条件      │
  ├──────────┼─────────────┼──────┼─────────────────────┤
  │ L1       │ snip_compact │ 0    │ 低      消息 > 50    │
  │ L2       │ micro_compact│ 0    │ 低      L1 不够      │
  │ L3       │ result_budget│ 0    │ 中      结果 > 200KB │
  │ L4       │ auto_compact │ 1    │ 高      前三层不够   │
  └──────────┴─────────────┴──────┴─────────────────────┘

执行顺序（不能换）：L3 → L1 → L2 → L4

设计类比：
  压缩是上下文管理的"垃圾回收"。
  和编程语言的 GC 一样，压缩把不再需要但还占着空间的"垃圾"
  （中间文件内容、已完成的工具输出）回收掉。
  但和 GC 不同的是，压缩不能只靠纯规则，还需要判断重要性——
  所以最贵的 L4 用了 LLM。

压缩后的"失忆"问题：
  压缩丢弃了中间过程，但可能丢掉了对后续有用的信息。
  这引出 s09 的 Memory 系统——压缩会丢细节，
  需要一个不参与压缩的持久化存储。

Learn from: s08_context_compact
"""

from talclaw.config import config


# ============================================================
# 第一部分：Token 估算
# ============================================================

def estimate_tokens(text: str) -> int:
    """
    粗略估算文本的 token 数量。
    
    使用简单的 4 字符 ≈ 1 token 的规则。
    这是粗略估算，不精确但足够用于压缩决策。
    
    精确的 token 计数需要调用 tokenizer（如 tiktoken），
    但在压缩场景中，相差 10-20% 的估算不会影响决策正确性。
    """
    return max(1, len(text) // 4)


def estimate_message_tokens(messages: list[dict]) -> int:
    """估算消息列表的总 token 数"""
    total = 0
    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, str):
            total += estimate_tokens(content)
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict):
                    for key in ("text", "content"):
                        if key in block:
                            total += estimate_tokens(str(block[key]))
                elif hasattr(block, 'text'):
                    total += estimate_tokens(block.text)
    return total


# ============================================================
# 第二部分：压缩上下文
# ============================================================

class ContextCompactor:
    """
    上下文压缩器 — 四层压缩策略的实现。
    
    使用方式：
      compactor = ContextCompactor()
      messages = compactor.compact(messages)
      
    在 agent_loop 的每一轮之前调用，
    确保上下文不会超过限制。
    """
    
    def __init__(self, max_tokens: int = 100000):
        """
        Args:
            max_tokens: 上下文窗口的 token 上限（约 100K）
        """
        self.max_tokens = max_tokens
    
    def needs_compaction(self, messages: list[dict]) -> bool:
        """判断是否需要压缩"""
        # 当 token 数超过上限的 70% 时开始压缩
        threshold = self.max_tokens * 0.7
        return estimate_message_tokens(messages) > threshold
    
    def compact(self, messages: list[dict]) -> list[dict]:
        """
        执行压缩管线（L3 → L1 → L2 → L4）。
        
        顺序不能颠倒，因为：
          - L3 先处理单条过大的消息（最局部的问题）
          - L1 删除最旧的多余消息
          - L2 进一步压缩内容
          - L4 最后才用 LLM 摘要（最昂贵的手段）
        """
        if not self.needs_compaction(messages):
            return messages
        
        # L3: 单条工具结果截断（处理局部过大）
        messages = self._budget_tool_results(messages)
        
        # L1: 删除最旧的多余消息（snip compact）
        messages = self._snip_compact(messages)
        
        if not self.needs_compaction(messages):
            return messages
        
        # L2: 进一步截断消息内容（micro compact）
        messages = self._micro_compact(messages)
        
        if not self.needs_compaction(messages):
            return messages
        
        # L4: LLM 摘要（最昂贵的手段）
        # 由于需要 LLM 调用，这里只做标记
        # 实际的 LLM 摘要在 agent_loop 中触发
        messages = self._mark_for_auto_compact(messages)
        
        return messages
    
    # ----------------------------------------------------------
    # L3: 单条工具结果预算
    # ----------------------------------------------------------
    
    def _budget_tool_results(self, messages: list[dict]) -> list[dict]:
        """
        L3: 截断过大的单条工具结果。
        
        如果某个工具返回了超过 200KB 的结果，
        只保留开头和结尾部分，中间截断。
        因为 200KB 的结果中大部分内容对后续任务无用。
        
        设计要点：
          - 保留开头（前 2000 字符）：通常包含最重要的信息
          - 保留结尾（后 500 字符）：可能有错误信息
          - 中间用占位符替换
        """
        MAX_RESULT = 5000  # 每条结果最大字符数
        
        for msg in messages:
            content = msg.get("content", [])
            if not isinstance(content, list):
                continue
            
            for block in content:
                if not isinstance(block, dict):
                    continue
                
                text = block.get("content", "") or block.get("text", "")
                if len(text) > MAX_RESULT:
                    # 保留头尾，截断中间
                    block["content"] = (
                        text[:2000] +
                        f"\n...(中间 {len(text)-2500} 字符被截断)...\n" +
                        text[-500:]
                    )
        
        return messages
    
    # ----------------------------------------------------------
    # L1: Snip Compact
    # ----------------------------------------------------------
    
    def _snip_compact(self, messages: list[dict]) -> list[dict]:
        """
        L1: 删除最旧的多余消息。
        
        策略：保留前 2 条 + 后 20 条，中间的消息删除。
        
        为什么保留前 2 条？
          前 2 条通常是系统设置和初始任务描述，
          对 Agent 理解整体目标很重要。
        
        为什么保留后 20 条？
          最近的消息包含当前的上下文和执行状态，
          是 Agent 做下一步决策的依据。
        """
        if len(messages) <= 25:
            return messages
        
        # 保留头尾
        return messages[:2] + messages[-20:]
    
    # ----------------------------------------------------------
    # L2: Micro Compact
    # ----------------------------------------------------------
    
    def _micro_compact(self, messages: list[dict]) -> list[dict]:
        """
        L2: 进一步截断消息内容。
        
        对文本消息进行更激进的截断：
          - 工具结果只保留前 1000 字符
          - 用户消息只保留前 2000 字符
        
        这是比 L3 更激进的截断策略。
        """
        for msg in messages:
            content = msg.get("content", [])
            if isinstance(content, str):
                # 用户消息
                if len(content) > 2000:
                    msg["content"] = content[:2000] + "...(截断)"
                continue
            
            if not isinstance(content, list):
                continue
            
            for block in content:
                if not isinstance(block, dict):
                    continue
                
                text = block.get("content", "") or block.get("text", "")
                if len(text) > 1500:
                    block["content"] = text[:1500] + "...(截断)"
        
        return messages
    
    # ----------------------------------------------------------
    # L4: 标记需要 LLM 摘要
    # ----------------------------------------------------------
    
    def _mark_for_auto_compact(self, messages: list[dict]) -> list[dict]:
        """
        L4: 标记需要 LLM 摘要。
        
        在最前面插入一条提示，告诉 LLM 前面的对话已被压缩。
        Agent 循环在检测到这条消息后可以调用 compact 工具
        让 LLM 做语义摘要。
        
        由于 LLM 调用是昂贵的操作，L4 只有在 L1-L3 都不够时才触发。
        """
        summary_msg = {
            "role": "user",
            "content": (
                "[对话历史过长，之前的交互已被压缩。"
                "以下是最近的关键对话。如果需要之前的上下文信息，"
                "请使用记忆系统或重新查询。]"
            ),
        }
        
        # 在"保留头部"和"保留尾部"之间插入压缩提示
        head = messages[:2]
        tail = messages[-20:]
        
        if len(messages) > 22:
            return head + [summary_msg] + tail
        
        return messages


# ============================================================
# 第三部分：Compact 工具（供 Agent 主动调用）
# ============================================================

from talclaw.tools import BaseTool, ToolResult

class CompactTool(BaseTool):
    """
    Compaction 工具 — Agent 可以主动调用它来压缩上下文。
    
    当 Agent 发现自己在重复问同样的问题或上下文太长时，
    可以主动调用 compact 来释放空间。
    """
    
    @property
    def name(self) -> str:
        return "compact"
    
    @property
    def description(self) -> str:
        return (
            "压缩对话历史，释放上下文空间。"
            "当上下文过长、Agent 开始遗忘早期信息时使用。"
            "会保留关键信息，丢弃不重要的中间过程。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "keep_recent": {
                    "type": "integer",
                    "description": "保留最近的 N 条消息，默认 15",
                    "default": 15,
                },
            },
            "required": [],
        }
    
    def execute(self, keep_recent: int = 15, **kwargs) -> ToolResult:
        """
        执行压缩。
        
        这个工具的作用更多是通知 Agent 循环：上下文需要压缩。
        实际的压缩操作由 Agent 循环中的 compactor 处理。
        
        当 Agent 调用此工具时，说明它意识到上下文过长，
        这本身就是一个有用的信号。
        """
        return ToolResult(
            content=(
                f"已请求压缩上下文（保留最近 {keep_recent} 条消息）。"
                "系统将在下一轮 LLM 调用前执行压缩。"
            ),
            metadata={"keep_recent": keep_recent, "action": "compact_requested"},
        )


# 全局实例
compactor = ContextCompactor()
compact_tool = CompactTool()

# 注册 compact 工具
from talclaw.tools import registry
registry.register(compact_tool)
