"""
钩子系统 — s04 Hooks

核心思想：挂在循环上，不写进循环里。

问题背景：
  每次加新功能（日志、权限、通知、自动 git add）都要修改 agent_loop。
  循环越来越臃肿，且新功能之间互相耦合。

解决方案：
  Hooks 是挂在 Agent 生命周期关键节点上的回调函数。
  循环本身只调用 trigger_hooks(event, context)，
  具体逻辑全在外部回调里。

设计类比：
  HTTP 框架（Express/Koa）用中间件处理请求管道，
  Agent 框架用 Hooks 处理决策-执行管道。
  本质上都是 AOP（面向切面编程）思想：
  核心流程不变，横切关注点通过事件回调注入。

四个生命周期事件：

  UserPromptSubmit ─ 用户输入后、LLM 前   → 输入验证、注入上下文
  PreToolUse       ─ 工具执行前            → 权限检查、日志记录
  PostToolUse      ─ 工具执行后            → 自动 git add、输出检查
  Stop             ─ 循环即将退出          → 收尾清理、强制续跑

Learn from: s04_hooks — 事件粒度是一个权衡，CC 有 27 个 hook 事件。
"""

from enum import Enum, auto
from typing import Any, Callable
from dataclasses import dataclass, field


# ============================================================
# 第一部分：事件定义
# ============================================================

class HookEvent(Enum):
    """
    Agent 生命周期中的钩子事件。
    
    四个事件精确覆盖了 Agent 循环的关键节点：
      - 每个事件有明确的触发时机和典型用途
      - 事件粒度经过权衡：太少则回调要做额外判断，太多则注册成本增加
    """
    
    # 用户提交提示词后，LLM 调用前触发
    # 用途：输入验证、注入额外上下文、修改 system prompt
    UserPromptSubmit = auto()
    
    # 工具执行前触发
    # 用途：权限检查、操作日志、参数校验
    PreToolUse = auto()
    
    # 工具执行后触发
    # 用途：自动 git add、结果验证、副作用处理
    PostToolUse = auto()
    
    # 循环即将退出时触发
    # 用途：收尾工作、资源清理、强制续跑
    Stop = auto()


# ============================================================
# 第二部分：钩子上下文
# ============================================================

@dataclass
class HookContext:
    """
    传递给钩子函数的上下文数据。
    
    不同事件携带不同的上下文数据：
      - UserPromptSubmit: user_message（用户输入）
      - PreToolUse: tool_name, tool_input（工具名和参数）
      - PostToolUse: tool_name, tool_input, tool_result（工具执行结果）
      - Stop: messages（完整对话历史）
    
    extra 字典用于传递额外的自定义数据。
    """
    event: HookEvent
    tool_name: str = ""
    tool_input: dict[str, Any] = field(default_factory=dict)
    tool_result: Any = None
    user_message: str = ""
    messages: list = field(default_factory=list)
    system_prompt: str = ""
    
    # 扩展字段：钩子之间可以通过 extra 传递数据
    extra: dict[str, Any] = field(default_factory=dict)
    
    # 控制字段：钩子可以通过这些字段影响 Agent 行为
    block: bool = False              # PreToolUse: 阻止工具执行
    block_reason: str = ""           # 阻止原因
    modified_result: bool = False    # PostToolUse: 结果被修改
    keep_running: bool = False       # Stop: 拒绝退出，强制续跑


# ============================================================
# 第三部分：钩子管理器
# ============================================================

# 钩子回调的类型定义
HookCallback = Callable[[HookContext], HookContext | None]


class HookManager:
    """
    钩子管理器 — 注册、注销、触发生命周期回调。
    
    设计模式：观察者模式（Observer Pattern）
      - Agent 循环是 Subject（主体）
      - 各功能模块是 Observer（观察者）
      - HookManager 是事件总线
    
    使用方式：
      hooks = HookManager()
      
      # 注册钩子
      hooks.on(HookEvent.PreToolUse, my_permission_check)
      
      # 在循环中触发
      hooks.trigger(HookEvent.PreToolUse, ctx)
    
    设计要点：
      - 钩子按注册顺序执行
      - 钩子可以修改上下文（通过返回修改后的 HookContext）
      - 钩子可以通过 block=True 阻止后续操作
      - 支持优先级：数字越小越先执行
    """
    
    def __init__(self):
        # {事件类型: [(优先级, 回调函数), ...]}
        self._hooks: dict[HookEvent, list[tuple[int, HookCallback]]] = {
            event: [] for event in HookEvent
        }
    
    def on(self, event: HookEvent, callback: HookCallback, 
           priority: int = 100):
        """
        注册一个钩子。
        
        Args:
            event: 触发事件类型
            callback: 回调函数，接收 HookContext，可返回修改后的 HookContext
            priority: 优先级（数字越小越先执行），默认 100
        """
        self._hooks[event].append((priority, callback))
        # 按优先级排序，确保执行顺序
        self._hooks[event].sort(key=lambda x: x[0])
    
    def off(self, event: HookEvent, callback: HookCallback):
        """注销一个钩子"""
        self._hooks[event] = [
            (p, cb) for p, cb in self._hooks[event] 
            if cb != callback
        ]
    
    def trigger(self, event: HookEvent, context: HookContext) -> HookContext:
        """
        触发指定事件的所有钩子。
        
        钩子可以：
          1. 返回 None → 不修改上下文，继续下一个钩子
          2. 返回 HookContext → 使用修改后的上下文
        
        如果某个钩子设置了 block=True，后续钩子仍然执行
        （它们可能需要做清理工作），但最终的 block 状态会保留。
        
        Returns:
            经过所有钩子处理后的 HookContext
        """
        context.event = event
        
        for priority, callback in self._hooks[event]:
            try:
                result = callback(context)
                if result is not None:
                    context = result
            except Exception as e:
                # 钩子异常不应中断 Agent 循环
                # 记录错误但继续执行
                pass
        
        return context
    
    def clear(self, event: HookEvent = None):
        """清除钩子注册"""
        if event:
            self._hooks[event].clear()
        else:
            for event in HookEvent:
                self._hooks[event].clear()


# ============================================================
# 第四部分：内置钩子示例
# ============================================================

def create_logging_hook(log_file: str = ".talclaw/agent.log"):
    """
    创建一个日志钩子工厂函数。
    
    返回一个 PostToolUse 钩子，记录所有工具调用。
    
    这是"挂在循环上，不写进循环里"的典型示例：
      日志功能完全通过钩子实现，不需要修改 agent_loop 的任何代码。
    """
    from pathlib import Path
    import json
    from datetime import datetime
    
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    
    def log_tool_call(ctx: HookContext) -> HookContext | None:
        """记录工具调用到日志文件"""
        entry = {
            "timestamp": datetime.now().isoformat(),
            "tool": ctx.tool_name,
            "input": {k: str(v)[:200] for k, v in ctx.tool_input.items()},
            "error": getattr(ctx.tool_result, 'error', None) if ctx.tool_result else None,
        }
        with open(log_path, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return None  # 不修改上下文
    
    return log_tool_call
