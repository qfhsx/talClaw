"""
子代理系统 — s06 Subagent

核心问题：
  追踪调用链时读了 30 个文件、聊了 60 轮，messages 涨到 120 条。
  中间过程（读文件、grep 搜索）占着上下文位置，Agent 越来越"健忘"。

解决方案：
  新增 task 工具，spawn 一个子 Agent：
    - 独立 messages[]（干净上下文，不污染主 Agent）
    - 只回传结论（不回传完整的 messages 列表）
    - 禁止递归（子 Agent 没有 task 工具，防止无限递归）

设计类比：
  子 Agent 和函数调用的同构：
    函数调用          →  子 Agent
    ─────────────     →  ─────────
    独立栈帧           →  独立 messages[]
    返回值             →  只回传结论
    栈帧销毁           →  上下文丢弃
    文件副作用穿透     →  文件修改保留

  这种类比很有用：就像函数可以让程序员管理复杂度一样，
  subagent 让 Agent 管理注意力。

核心认知跃迁：
  上下文隔离是最被低估的 Agent 能力。
  大多数人关注"怎么让模型更聪明"，
  但忽略了"怎么让模型不被不相关的东西干扰"。
  subagent 的本质是注意力管理。

Learn from: s06_subagent
"""

import threading
from typing import Optional
from anthropic import Anthropic

from talclaw.config import config
from talclaw.tools import BaseTool, ToolResult, registry as tool_registry
from talclaw.agent.permissions import PermissionGate, PermissionDecision


# ============================================================
# 子 Agent 执行器
# ============================================================

class SubAgentRunner:
    """
    子 Agent 执行器。
    
    创建一个独立的 Agent 实例，给它一个干净的消息列表，
    执行指定的任务，然后只返回最终结论。
    
    关键设计：
      1. 全新的 messages[] —— 不共享主 Agent 的消息历史
      2. 有限的工具集 —— 子 Agent 不可以 spawn 更多的子 Agent
      3. 只回传文本结论 —— 不回传完整的对话历史
    """
    
    # 子 Agent 可以使用的工具（不含 task 工具，防止递归）
    SUBAGENT_TOOLS = [
        "bash",          # 执行 shell 命令
        "read_file",     # 读取文件
        "write_file",    # 写入文件
        "edit_file",     # 编辑文件
        "glob",          # 搜索文件
        "git_status",    # Git 状态
        "git_diff",      # Git 差异
    ]
    
    def __init__(self, system_prompt: str = "", 
                 permission_gate: Optional[PermissionGate] = None):
        self.system_prompt = (
            system_prompt or 
            f"You are a sub-agent at {config.workspace_dir}. "
            "Complete the assigned task and return a summary. "
            "Be thorough but concise. Just do the work."
        )
        self.permission_gate = permission_gate
        self.client = Anthropic(
            api_key=config.api_key,
            base_url=config.base_url,
        )
    
    def run(self, task_description: str, max_rounds: int = 10) -> str:
        """
        运行子 Agent 完成指定任务。
        
        Args:
            task_description: 任务描述（从主 Agent 的 task 工具传入）
            max_rounds: 最大对话轮数，防止子 Agent 无限循环
            
        Returns:
            子 Agent 的最终文本回复（只回传结论，不回传对话历史）
            
        设计要点：
          - 子 Agent 的 messages 是全新的，不包含主 Agent 的任何历史
          - 工具集被限制（没有 task、todo_write 等元工具）
          - 最大轮数限制防止失控
        """
        # 子 Agent 的独立对话历史
        messages = [
            {"role": "user", "content": task_description}
        ]
        
        # 获取子 Agent 的工具列表（限制后的）
        subagent_tools = []
        for name in self.SUBAGENT_TOOLS:
            tool = tool_registry.get(name)
            if tool:
                subagent_tools.append(tool.to_anthropic_format())
        
        # 子 Agent 的独立循环
        for round_num in range(max_rounds):
            try:
                response = self.client.messages.create(
                    model=config.model_id,
                    system=self.system_prompt,
                    messages=messages,
                    tools=subagent_tools,
                    max_tokens=4000,  # 子 Agent 不需要太长的输出
                )
                
                messages.append({
                    "role": "assistant",
                    "content": response.content,
                })
                
                # 检查是否有工具调用
                tool_blocks = [
                    b for b in response.content 
                    if getattr(b, 'type', None) == "tool_use"
                ]
                
                if not tool_blocks:
                    # 没有工具调用 → 子 Agent 认为任务完成
                    break
                
                # 执行工具调用（带权限检查）
                results = []
                for block in tool_blocks:
                    tool_input = dict(block.input)
                    
                    # 权限检查：复用主 Agent 的权限管线
                    if self.permission_gate:
                        perm_result = self.permission_gate.check(
                            block.name, tool_input
                        )
                        if perm_result.is_denied:
                            results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": f"权限拒绝: {perm_result.reason}",
                                "is_error": True,
                            })
                            continue
                        # 子 Agent 不支持用户交互审批，需要审批的直接拒绝
                        if perm_result.needs_approval:
                            results.append({
                                "type": "tool_result",
                                "tool_use_id": block.id,
                                "content": f"子 Agent 不支持交互审批: {perm_result.reason}",
                                "is_error": True,
                            })
                            continue
                    
                    result = tool_registry.execute(block.name, **tool_input)
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result.content[:5000],  # 截断，子 Agent 不需要太长
                        "is_error": result.error,
                    })
                
                messages.append({
                    "role": "user",
                    "content": results,
                })
                
            except Exception as e:
                return f"子 Agent 执行出错: {type(e).__name__}: {e}"
        
        # 提取最终结论
        for msg in reversed(messages):
            if msg.get("role") == "assistant":
                content = msg["content"]
                if isinstance(content, list):
                    texts = [
                        (b.text if hasattr(b, 'text') else b.get('text', ''))
                        for b in content
                        if (hasattr(b, 'type') and b.type == 'text') or
                           (isinstance(b, dict) and b.get('type') == 'text')
                    ]
                    return "\n".join(texts)
                return str(content)
        
        return "子 Agent 未返回任何结论"


# ============================================================
# task 工具（主 Agent 用来调用子 Agent）
# ============================================================

class TaskTool(BaseTool):
    """
    任务委派工具 — 主 Agent 用它来 spawn 子 Agent。
    
    使用场景：
      - 搜索代码库（"找出所有使用旧 API 的文件"）
      - 独立分析（"分析 auth.py 的安全漏洞"）
      - 复杂子任务（"重构 database.py 的连接池"）
    
    设计要点：
      - 子 Agent 不共享主 Agent 的上下文
      - 子 Agent 修改的文件会保留（文件副作用穿透）
      - 只回传结论，不回传对话历史
      - 可以选 timeout 防止子 Agent 跑太久
    """
    
    def __init__(self, subagent_runner: SubAgentRunner):
        self.runner = subagent_runner
    
    @property
    def name(self) -> str:
        return "task"
    
    @property
    def description(self) -> str:
        return (
            "启动一个子 Agent 来完成独立任务。"
            "子 Agent 有独立的上下文，不共享主对话历史。"
            "适用于需要大量搜索、分析但不需要持续交互的任务。"
            "子 Agent 返回简洁的结论摘要。"
            "文件修改会被保留，但对话上下文会被丢弃。"
            "不要用 task 来做简单操作（如 ls、cat 单个文件）。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "description": {
                    "type": "string",
                    "description": "简短的任务描述（3-5 个词），用于标识"
                },
                "prompt": {
                    "type": "string",
                    "description": "给子 Agent 的完整任务指令"
                },
                "max_rounds": {
                    "type": "integer",
                    "description": "子 Agent 最大对话轮数，默认 10",
                    "default": 10,
                },
            },
            "required": ["description", "prompt"],
        }
    
    def execute(self, description: str = "", prompt: str = "", 
                max_rounds: int = 10, **kwargs) -> ToolResult:
        """
        执行子 Agent 任务。
        
        使用线程执行以避免阻塞主 Agent 循环。
        （进阶：s13 的后台任务系统可以在子 Agent 长时间运行时
         让主 Agent 继续做其他事，结果通过通知注入。）
        """
        # 在线程中运行子 Agent
        result_container = []
        error_container = []
        
        def _run():
            try:
                result_container.append(
                    self.runner.run(prompt, max_rounds=max_rounds)
                )
            except Exception as e:
                error_container.append(str(e))
        
        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        thread.join(timeout=300)  # 最多等 5 分钟
        
        if thread.is_alive():
            return ToolResult(
                content=f"子 Agent 超时（5分钟），已终止。最后已知状态: {description}",
                error=True,
            )
        
        if error_container:
            return ToolResult(
                content=f"子 Agent 执行失败: {error_container[0]}",
                error=True,
            )
        
        result = result_container[0] if result_container else "子 Agent 未返回结果"
        
        return ToolResult(
            content=f"子 Agent [{description}] 完成:\n{result}",
            metadata={
                "subagent_task": description,
                "result_length": len(result),
            },
        )


# ============================================================
# 注册 subagent 工具
# ============================================================

# 创建一个全局的 SubAgentRunner 实例
subagent_runner = SubAgentRunner()

# 注册 task 工具到全局注册表
tool_registry.register(TaskTool(subagent_runner))
