"""
Agent 主循环 — s01 核心 + s11 错误恢复 + 集成所有组件

这是整个工程的"心脏"。从 s01 到 s20，这个循环的核心逻辑始终不变。

核心循环模式（HARNESS_LOOP）：
  while True:
    response = call_llm(messages, system_prompt, tools)   # 调用 LLM
    if no_tool_use_in_response:                            # 模型认为完成
        return
    for each tool_call:                                    # 执行工具
        check_permissions                                  # s03 权限检查
        trigger_pre_tool_hooks                             # s04 钩子（前）
        result = execute_tool                              # 执行
        trigger_post_tool_hooks                            # s04 钩子（后）
    append_results_to_messages                             # 回传结果

所有 20 章的机制都通过以下方式挂在循环上：
  - Hooks（s04）：生命周期事件回调
  - Tool Registry（s02）：工具发现和调度
  - Permission Gate（s03）：三道闸门管线
  - System Prompt（s10）：动态组装
  - Todo Manager（s05）：计划追踪
  - Error Recovery（s11）：重试、降级、恢复

核心理念（全书最重要的结论）：
  "机制很多，循环一个"
  模型做决策，你提供工具、知识、上下文管理、权限和团队协作
  ——所有这些都是环境（Harness），不是智能（Agency）。

Learn from: s01_agent_loop + s11_error_recovery + s20_comprehensive
"""

import time
import random
from typing import Optional
from anthropic import Anthropic

from talclaw.config import config
from talclaw.tools import registry as tool_registry
from talclaw.agent.hooks import HookManager, HookEvent, HookContext


# ============================================================
# 第一部分：错误恢复系统（s11）
# ============================================================

class ErrorRecovery:
    """
    错误恢复系统 — s11 Error Recovery
    
    核心理念：错误不是结束，是重试的开始。
    
    四种恢复策略（按代价从低到高）：
    
    策略            | 触发条件              | 行为
    ───────────────┼──────────────────────┼──────────────────────────
    自动扩容        | max_tokens 不够       | 8K→64K 升级
    上下文压缩      | 上下文超限            | 调用 compact → 重试
    指数退避重试    | 临时故障（429/529）   | 等待后重试，最多3次
    切换备用模型    | 连续3次529           | 降级到备用模型
    
    指数退避公式：
      delay = min(500 × 2^attempt, 32000) + random(0~25%)
      抖动（Jitter）的目的是防止雷群效应（Thundering Herd）——
      多个重试请求同时到达服务端。
    
    续写提示设计：
      "Output token limit hit. Resume directly — no apology, 
       no recap of what you were doing. Pick up mid-thought."
      核心指令：不要道歉，不要总结，直接从断点继续。
      因为道歉和总结本身就消耗 token，在 token 紧张时是浪费。
    
    Learn from: s11_error_recovery
    """
    
    def __init__(self):
        self.max_retries = 3           # 最大重试次数
        self.base_delay = 500          # 基础延迟（毫秒）
        self.max_delay = 32000         # 最大延迟（毫秒）
        self.consecutive_529 = 0       # 连续 529 错误计数
        self.backup_model = None       # 备用模型 ID
    
    def should_retry(self, error: Exception, attempt: int) -> bool:
        """
        判断错误是否应该重试。
        
        可重试的错误（临时性）：
          - 429 Too Many Requests（临时限流）
          - 529 Overloaded（服务过载）
          - 5xx 服务器错误
        
        不可重试的错误（永久性）：
          - 400 Bad Request（请求格式错误，重试也没用）
          - 401 Unauthorized（认证失败）
          - 403 Forbidden（权限不足）
          - 429 + quota/exceeded/suspended/insufficient（余额不足/账户暂停）
        
        """
        if attempt >= self.max_retries:
            return False
        
        error_str = str(error).lower()
        
        # 先排除永久性错误：余额不足、账户暂停等
        permanent_quota = [
            "exceeded_current_quota", "insufficient_balance",
            "account_suspended", "suspended", "quota_exceeded",
        ]
        if any(kw in error_str for kw in permanent_quota):
            return False
        
        # 可重试的错误码（临时性限流/过载）
        retryable = ["429", "529", "overloaded", "rate_limit", "server_error", "timeout"]
        return any(code in error_str for code in retryable)
    
    def calculate_delay(self, attempt: int) -> float:
        """
        计算指数退避延迟。
        
        公式: min(base × 2^attempt, max) × (1 + random(0~0.25))
        
        示例:
          attempt=0 → ~500ms   (第一次重试)
          attempt=1 → ~1s      (第二次重试)
          attempt=2 → ~2s      (第三次重试)
        
        加入 25% 随机抖动避免雷群效应。
        """
        delay_ms = min(self.base_delay * (2 ** attempt), self.max_delay)
        jitter = delay_ms * 0.25 * random.random()
        return (delay_ms + jitter) / 1000.0  # 转换为秒
    
    def check_token_truncation(self, response) -> bool:
        """
        检查响应是否被截断（max_tokens 不够）。
        
        如果 stop_reason 是 "max_tokens"，说明输出被截断了，
        需要用更大的 max_tokens 重新请求，并注入续写提示。
        """
        return getattr(response, 'stop_reason', '') == "max_tokens"
    
    def check_context_overflow(self, error: Exception) -> bool:
        """
        检查是否是上下文超限错误。
        
        上下文超限时应该触发压缩（compact），然后重试。
        """
        error_str = str(error).lower()
        return any(kw in error_str for kw in [
            "context_length", "prompt_too_long", "token", "exceed"
        ])
    
    def check_529_chain(self, is_529: bool):
        """
        追踪连续 529 错误计数。
        
        连续 3 次 529 → 应该切换到备用模型。
        这是因为服务端可能正在经历持续的过载。
        """
        if is_529:
            self.consecutive_529 += 1
        else:
            self.consecutive_529 = 0
    
    @property
    def should_switch_model(self) -> bool:
        """是否需要切换到备用模型"""
        return self.consecutive_529 >= 3


# ============================================================
# 第二部分：Agent 循环实现
# ============================================================

class AgentLoop:
    """
    Agent 主循环 —— 整个工程的中心。
    
    这个类封装了：
      - LLM 客户端
      - 系统提示词
      - 对话历史管理
      - 工具调用调度
      - 钩子触发器
      - 权限检查
      - 错误恢复
    
    生命周期：
      1. 初始化配置和状态
      2. 调用 run(user_message) 处理用户输入
      3. 内部 agent_loop 循环直到模型停止
      4. 返回最终结果
    
    设计原则：
      - 循环永远不变（从 s01 到 s20）
      - 机制通过外部组件挂在循环上
      - 所有副作用通过 hooks 和 tools 注入
    """
    
    def __init__(
        self,
        system_prompt: str = "",
        hook_manager: Optional[HookManager] = None,
        permission_gate=None,
        todo_manager=None,
    ):
        """
        初始化 Agent 循环。
        
        Args:
            system_prompt: 系统提示词（s10 动态组装）
            hook_manager: 钩子管理器（s04）
            permission_gate: 权限闸门（s03）
            todo_manager: 待办管理器（s05）
        """
        # LLM 客户端
        self.client = Anthropic(
            api_key=config.api_key,
            base_url=config.base_url,
        )
        self.model = config.model_id
        self.max_tokens = config.max_tokens
        
        # 系统提示词和组件
        self.system_prompt = system_prompt
        self.hooks = hook_manager or HookManager()
        self.permissions = permission_gate
        self.todo_manager = todo_manager
        
        # 错误恢复
        self.error_recovery = ErrorRecovery()
        
        # 对话历史
        self.messages: list[dict] = []
        
        # 统计信息
        self.stats = {
            "llm_calls": 0,
            "tool_calls": 0,
            "tokens_used": 0,
            "rounds": 0,
            "errors_recovered": 0,
            "permissions_asked": 0,
            "permissions_denied": 0,
        }
    
    # ----------------------------------------------------------
    # LLM 调用（带错误恢复）
    # ----------------------------------------------------------
    
    def _call_llm(self, extra_tools: list[dict] = None):
        """
        调用 LLM，内置错误恢复机制。
        
        恢复策略：
          1. 临时故障（429/529）→ 指数退避重试
          2. 上下文超限 → 压缩后重试
          3. Token 截断 → 扩容后续写
          4. 连续服务过载 → 切换备用模型
        
        这个方法是 s11 的核心——把原始 LLM 调用封装成
        带自愈能力的调用。
        """
        tools = tool_registry.to_anthropic_format()
        if extra_tools:
            tools = tools + extra_tools
        
        for attempt in range(self.error_recovery.max_retries + 1):
            try:
                response = self.client.messages.create(
                    model=self.model,
                    system=self.system_prompt,
                    messages=self.messages,
                    tools=tools,
                    max_tokens=self.max_tokens,
                )
                
                # 兼容性检查：某些第三方 API 可能返回 None
                # （如 Kimi/GLM 兼容端点在某些错误情况下）
                if response is None:
                    _base = config.base_url or "(default)"
                    print(f"[调试] API 返回 None（第 {attempt + 1} 次尝试）")
                    print(f"  模型: {self.model}")
                    print(f"  Base URL: {_base}")
                    print(f"  消息数: {len(self.messages)}")
                    if attempt < self.error_recovery.max_retries:
                        delay = self.error_recovery.calculate_delay(attempt)
                        print(f"  将在 {delay:.1f}s 后重试...")
                        time.sleep(delay)
                        continue
                    else:
                        raise RuntimeError(
                            "API 返回空响应（None），已重试 "
                            f"{self.error_recovery.max_retries} 次。"
                            "请检查 API 密钥、Base URL 和网络连接。"
                        )
                
                # 成功调用，重置错误计数器
                self.error_recovery.check_529_chain(is_529=False)
                
                # 检查 token 截断
                if self.error_recovery.check_token_truncation(response):
                    # Token 不够，扩容后续写
                    if self.max_tokens < 64000 and attempt < self.error_recovery.max_retries:
                        self.max_tokens = min(self.max_tokens * 2, 64000)
                        # 注入续写提示：让 LLM 从断点直接继续
                        self.messages.append({
                            "role": "user",
                            "content": "[输出被截断。请直接从断点继续，不要道歉，不要总结之前的内容。]"
                        })
                        continue  # 重试（带更大的 token 限制）
                    # 无法扩容或已达最大重试：直接返回截断响应
                
                self.stats["llm_calls"] += 1
                if hasattr(response, 'usage'):
                    self.stats["tokens_used"] += getattr(
                        response.usage, 'input_tokens', 0
                    ) + getattr(response.usage, 'output_tokens', 0)
                
                return response
                
            except Exception as e:
                error_str = str(e)
                # 仅打印异常类型，不打印完整异常信息（可能含 API 密钥片段）
                print(f"[调试] API 异常（第 {attempt + 1} 次尝试）: {type(e).__name__}")
                is_529 = "529" in error_str or "overloaded" in error_str.lower()
                self.error_recovery.check_529_chain(is_529=is_529)
                
                # 上下文超限 → 需要压缩后重试
                if self.error_recovery.check_context_overflow(e):
                    self.messages.append({
                        "role": "user",
                        "content": "[上下文过长。前面的交互已被压缩。请继续当前任务。]"
                    })
                    # 保留前2条和后10条消息，中间截断
                    if len(self.messages) > 15:
                        self.messages = (
                            self.messages[:2] +
                            self.messages[-10:]
                        )
                    continue
                
                # 可重试的临时故障
                if self.error_recovery.should_retry(e, attempt):
                    delay = self.error_recovery.calculate_delay(attempt)
                    self.stats["errors_recovered"] += 1
                    time.sleep(delay)
                    
                    # 连续服务过载 → 切换模型
                    if self.error_recovery.should_switch_model:
                        # 尝试使用备用模型或降级参数
                        self.max_tokens = min(self.max_tokens, 4000)
                        self.error_recovery.consecutive_529 = 0
                    
                    continue
                
                # 不可恢复的错误
                raise
        
        # 安全兜底：如果循环耗尽所有重试还没返回（理论上不应到达这里）
        raise RuntimeError(
            f"LLM 调用失败：已重试 {self.error_recovery.max_retries} 次，"
            "所有重试均已耗尽。请检查 API 连接和配置。"
        )
    
    # ----------------------------------------------------------
    # 工具执行（带权限和钩子）
    # ----------------------------------------------------------
    
    def _execute_tool_with_safety(self, tool_name: str, 
                                   tool_input: dict) -> dict:
        """
        执行工具，中间穿过权限检查和钩子系统。
        
        执行流程：
          1. 触发 PreToolUse 钩子 → 钩子可以阻止执行
          2. 权限检查 → 需要确认则询问用户
          3. 执行工具 → 产生结果
          4. 触发 PostToolUse 钩子 → 钩子可以修改结果
        
        这个方法是 s03（权限）和 s04（钩子）的集成点——
        工具执行不是简单的一步，而是一个有检查点的管线。
        """
        # --------------------------------------------------
        # 步骤1：PreToolUse 钩子
        # --------------------------------------------------
        ctx = HookContext(
            event=HookEvent.PreToolUse,
            tool_name=tool_name,
            tool_input=tool_input,
        )
        ctx = self.hooks.trigger(HookEvent.PreToolUse, ctx)
        
        # 钩子可以阻止执行
        if ctx.block:
            return {
                "type": "tool_result",
                "tool_use_id": "",  # 会在外层设置
                "content": f"工具执行被阻止: {ctx.block_reason}",
                "is_error": True,
            }
        
        # --------------------------------------------------
        # 步骤2：权限检查
        # --------------------------------------------------
        if self.permissions:
            perm_result = self.permissions.check(tool_name, tool_input)
            
            if perm_result.is_denied:
                self.stats["permissions_denied"] += 1
                return {
                    "type": "tool_result",
                    "tool_use_id": "",
                    "content": f"权限拒绝: {perm_result.reason}",
                    "is_error": True,
                }
            
            if perm_result.needs_approval:
                self.stats["permissions_asked"] += 1
                from talclaw.agent.permissions import ask_user_approval
                approved = ask_user_approval(
                    tool_name, tool_input, perm_result.reason
                )
                if not approved:
                    return {
                        "type": "tool_result",
                        "tool_use_id": "",
                        "content": "用户拒绝了此操作",
                        "is_error": True,
                    }
        
        # --------------------------------------------------
        # 步骤3：执行工具
        # --------------------------------------------------
        result = tool_registry.execute(tool_name, **tool_input)
        self.stats["tool_calls"] += 1
        
        # --------------------------------------------------
        # 步骤4：PostToolUse 钩子
        # --------------------------------------------------
        ctx = HookContext(
            event=HookEvent.PostToolUse,
            tool_name=tool_name,
            tool_input=tool_input,
            tool_result=result,
        )
        ctx = self.hooks.trigger(HookEvent.PostToolUse, ctx)
        
        # 钩子可能修改结果
        if ctx.modified_result:
            result = ctx.tool_result
        
        return {
            "type": "tool_result",
            "tool_use_id": "",  # 在外层设置
            "content": result.content,
            "is_error": result.error,
            "_metadata": getattr(result, 'metadata', {}),  # 传递元数据（如 compact 信号）
        }
    
    # ----------------------------------------------------------
    # 主循环（★ 全书核心）
    # ----------------------------------------------------------
    
    def _agent_loop(self) -> list[dict]:
        """
        Agent 主循环 —— 整个工程的"心脏"。
        
        这个循环从 s01 到 s20 核心逻辑不变：
        
          while True:
              response = LLM(messages, system, tools)
              if no tool_use in response:
                  return                          # 模型认为完成
              execute all tool_calls              # 执行工具
              append results to messages          # 回传结果
        
        所有的扩展（权限、钩子、压缩、记忆……）都挂在循环周围，
        不进入循环核心。这就是"机制很多，循环一个"的含义。
        
        在循环的每一次迭代中：
          1. LLM 看到完整的对话历史 + 系统提示词 + 工具列表
          2. LLM 决定：继续调用工具 还是 给出最终回答
          3. 如果调用工具 → 执行 → 结果追加 → 回到步骤1
          4. 如果给出回答 → 退出循环
        
        这是一个完整的 OODA 循环（观察-判断-决策-行动）：
          Observe:  LLM 看到工具结果（观察）
          Orient:   LLM 理解当前状态（判断）
          Decide:   LLM 选择下一个动作（决策）
          Act:      执行工具调用（行动）
        """
        while True:
            self.stats["rounds"] += 1
            
            # --------------------------------------------------
            # Nag Reminder（s05）：提醒模型使用 todo_write
            # --------------------------------------------------
            if self.todo_manager:
                self.todo_manager.mark_round_passed()
                if self.todo_manager.needs_nag:
                    nag = self.todo_manager.get_nag_message()
                    self.messages.append({
                        "role": "user",
                        "content": nag,
                    })
            
            # --------------------------------------------------
            # 第一步：调用 LLM（输出进度指示）
            # --------------------------------------------------
            print(f"\n⏺ 第 {self.stats['rounds']} 轮 · 思考中", end="", flush=True)
            
            try:
                response = self._call_llm()
            except Exception as e:
                # 不可恢复的错误：给出明确的诊断信息
                error_str = str(e).lower()
                
                # 检测余额/账户问题
                if any(kw in error_str for kw in [
                    "exceeded_current_quota", "insufficient_balance",
                    "suspended", "quota_exceeded",
                ]):
                    error_msg = (
                        "API 调用失败：账户余额不足或已被暂停。\n"
                        "请前往 https://platform.moonshot.cn 充值或检查账户状态。\n"
                        f"（原始错误: {type(e).__name__}）"
                    )
                else:
                    # 只打印异常类型，不泄露完整 error message
                    error_msg = f"LLM 调用失败: {type(e).__name__}"
                
                print(f"\n{error_msg}")
                self.messages.append({
                    "role": "assistant",
                    "content": [{"type": "text", "text": error_msg}],
                })
                return self.messages
            
            # 安全检查：防止 _call_llm 返回 None（兼容第三方 API 异常）
            if response is None:
                error_msg = "API 返回了空响应，请检查 API 密钥和网络连接。"
                self.messages.append({
                    "role": "assistant",
                    "content": [{"type": "text", "text": error_msg}],
                })
                return self.messages
            
            # 将 LLM 响应追加到对话历史
            self.messages.append({
                "role": "assistant",
                "content": response.content,
            })
            
            # --------------------------------------------------
            # 第二步：检查是否需要继续
            # --------------------------------------------------
            # 
            # 不依赖 stop_reason 字段（流式模式下不可靠），
            # 直接检查 content 中是否有 tool_use 块。
            # 这是 CC 的真实做法。
            has_tool_use = any(
                getattr(block, 'type', None) == "tool_use"
                for block in response.content
            )
            
            if not has_tool_use:
                # 模型认为任务完成了
                print(" → 完成", flush=True)
                # 触发 Stop 钩子
                ctx = HookContext(
                    event=HookEvent.Stop,
                    messages=self.messages,
                )
                ctx = self.hooks.trigger(HookEvent.Stop, ctx)
                
                # Stop 钩子可以强制续跑
                if ctx.keep_running:
                    continue
                
                return self.messages
            
            # --------------------------------------------------
            # 第三步：执行工具调用（带实时输出）
            # --------------------------------------------------
            tool_results = []
            tool_blocks = [b for b in response.content 
                          if getattr(b, 'type', None) == "tool_use"]
            
            print(f" → {len(tool_blocks)} 个工具调用", flush=True)
            
            for block in tool_blocks:
                tool_name = block.name
                tool_input = dict(block.input) if hasattr(block, 'input') else {}
                tool_use_id = block.id
                
                # 显示正在执行的工具
                input_summary = self._format_input_brief(tool_name, tool_input)
                print(f"  ⚙ {tool_name}{input_summary}", end="", flush=True)
                
                # 执行工具（穿过权限和钩子管线）
                result = self._execute_tool_with_safety(tool_name, tool_input)
                result["tool_use_id"] = tool_use_id
                tool_results.append(result)
                
                # 显示执行结果摘要
                status = "✗" if result.get("is_error") else "✓"
                summary = self._format_result_brief(result)
                print(f" {status} {summary}", flush=True)
            
            # 将工具结果追加到对话历史
            # 以 user 角色追加（Anthropic API 协议要求）
            self.messages.append({
                "role": "user",
                "content": tool_results,
            })
            
            # s08: 检测 compact 请求并实际执行压缩
            for result in tool_results:
                if isinstance(result, dict):
                    meta = result.get("_metadata", {})
                    if meta.get("action") == "compact_requested":
                        keep = meta.get("keep_recent", 15)
                        from talclaw.core.context import compactor
                        self.messages = compactor.compact(self.messages)
                        break
    
    # ----------------------------------------------------------
    # 公共接口
    # ----------------------------------------------------------
    
    def run(self, user_message: str) -> str:
        """
        处理一条用户消息，返回 Agent 的最终文本回复。
        
        这是 Agent 循环的外部接口。调用方（CLI）使用它来处理用户输入。
        
        Args:
            user_message: 用户输入的文本
            
        Returns:
            Agent 最终回复的文本内容
        """
        # 触发 UserPromptSubmit 钩子
        ctx = HookContext(
            event=HookEvent.UserPromptSubmit,
            user_message=user_message,
            system_prompt=self.system_prompt,
        )
        ctx = self.hooks.trigger(HookEvent.UserPromptSubmit, ctx)
        
        # 钩子可能修改用户消息
        if ctx.user_message != user_message:
            user_message = ctx.user_message
        
        # 添加用户消息到对话历史
        self.messages.append({
            "role": "user",
            "content": user_message,
        })
        
        # 运行主循环
        try:
            self._agent_loop()
        except Exception as e:
            # 捕获循环中的未处理异常（不打印 traceback 避免泄露敏感信息）
            error_msg = f"Agent 循环异常退出: {type(e).__name__}"
            self.messages.append({
                "role": "assistant",
                "content": [{"type": "text", "text": error_msg}],
            })
        
        # 提取最终回复
        return self._extract_final_response()
    
    def _extract_final_response(self) -> str:
        """
        从对话历史中提取 Agent 的最终文本回复。
        
        跳过 tool_use 块，只提取纯文本内容。
        多轮对话可能有多条 assistant 消息，取最后一条的文本。
        """
        if not self.messages:
            return ""
        
        # 从后向前找最后一条 assistant 消息
        for msg in reversed(self.messages):
            if msg.get("role") == "assistant":
                texts = []
                content = msg.get("content", [])
                if isinstance(content, str):
                    return content
                for block in content:
                    if isinstance(block, dict):
                        if block.get("type") == "text":
                            texts.append(block.get("text", ""))
                    elif hasattr(block, 'type') and block.type == "text":
                        texts.append(block.text)
                return "\n".join(texts)
        
        return ""
    
    # ----------------------------------------------------------
    # 终端输出辅助（过程感）
    # ----------------------------------------------------------
    
    @staticmethod
    def _format_input_brief(tool_name: str, tool_input: dict) -> str:
        """格式化工具输入的简短摘要（用于终端显示）"""
        if not tool_input:
            return "()"
        
        # 针对常见工具做人性化展示
        if tool_name == "write_file":
            path = tool_input.get("file_path", tool_input.get("path", "?"))
            content = tool_input.get("content", "")
            size = len(content) if isinstance(content, str) else "?"
            return f'("{path}", {size}B)'
        elif tool_name == "read_file":
            path = tool_input.get("file_path", tool_input.get("path", "?"))
            return f'("{path}")'
        elif tool_name == "bash":
            cmd = tool_input.get("command", "?")
            short = cmd[:60] + ("..." if len(cmd) > 60 else "")
            return f'("{short}")'
        elif tool_name == "edit_file":
            path = tool_input.get("file_path", "?")
            return f'("{path}")'
        elif tool_name == "glob":
            pat = tool_input.get("pattern", "?")
            return f'("{pat}")'
        elif tool_name == "grep":
            pat = tool_input.get("pattern", "?")
            return f'("{pat}")'
        elif tool_name == "task":
            desc = tool_input.get("description", tool_input.get("prompt", ""))
            short = desc[:40] + ("..." if len(desc) > 40 else "")
            return f'("{short}")'
        else:
            # 通用：取第一个参数的值
            first_val = next(iter(tool_input.values()), "?")
            if isinstance(first_val, str) and len(first_val) > 40:
                first_val = first_val[:40] + "..."
            return f'({first_val})'
    
    @staticmethod
    def _format_result_brief(result: dict) -> str:
        """格式化工具执行结果的简短摘要（用于终端显示）"""
        content = result.get("content", "")
        is_error = result.get("is_error", False)
        
        if is_error:
            short = str(content)[:50].replace("\n", " ")
            return short if short else "失败"
        
        if isinstance(content, str):
            lines = content.count("\n") + 1
            size = len(content)
            if size > 0:
                if lines > 1:
                    return f"{lines}行, {size}B"
                else:
                    short = content[:60].replace("\n", " ")
                    return short if len(content) <= 60 else f"{size}B"
            return "空"
        
        return "OK"
    
    def get_stats(self) -> dict:
        """获取运行统计信息"""
        return self.stats.copy()
    
    def reset(self):
        """重置对话历史和统计（用于新会话）"""
        self.messages = []
        self.stats = {
            "llm_calls": 0,
            "tool_calls": 0,
            "tokens_used": 0,
            "rounds": 0,
            "errors_recovered": 0,
            "permissions_asked": 0,
            "permissions_denied": 0,
        }
