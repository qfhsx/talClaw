"""
任务计划工具 — s05 TodoWrite

核心问题：
  Agent 做复杂任务时，做着做着就忘了最初目标。
  对话越长越严重——工具结果不断填满上下文，系统提示的影响力被稀释。

解决方案：
  todo_write 是一个"元工具"（Meta-Tool）—— 
  不操作文件系统，不运行命令，只维护一个带状态的步骤列表。
  它不给 Agent 增加任何执行能力，它增加的是规划能力。

设计哲学：
  Harness 工程师的价值不仅仅是"给模型更多工具"，
  更是"给模型更好的思考结构"。
  规划是一种元认知能力，todo_write 把这种能力外化成了工具。

Learn from: s05_todo_write — Nag Reminder 让 Agent 自己选择是否用计划，
但防止它忘了用。

与 s12 Task System 的关系：
  TodoWrite 是会话内的轻量规划（进程内存）
  Task System 是持久化、支持依赖和协作的重型任务管理
"""

import json
from dataclasses import dataclass, field
from typing import Optional


# ============================================================
# 第一部分：待办事项数据结构
# ============================================================

@dataclass
class TodoItem:
    """
    单个待办事项。
    
    状态流转：pending → in_progress → completed → cancelled
    
    设计要点：
      - 同时只有一个 in_progress 的任务（和人类工作习惯一致）
      - content 是自然语言描述，模型可以自由发挥
    """
    content: str       # 任务描述（自然语言）
    status: str = "pending"  # pending | in_progress | completed | cancelled
    
    def to_dict(self) -> dict:
        return {"content": self.content, "status": self.status}
    
    @classmethod
    def from_dict(cls, d: dict) -> "TodoItem":
        return cls(content=d["content"], status=d.get("status", "pending"))


# ============================================================
# 第二部分：Todo 管理器
# ============================================================

class TodoManager:
    """
    待办事项管理器。
    
    核心职责：
      1. 维护待办列表
      2. 支持 merge 操作（增量更新，而非全量替换）
      3. Nag Reminder（连续多轮未使用提醒）
    
    merge 操作的设计：
      不是简单的替换整个列表，而是按 content 字段匹配合并：
        - content 相同 → 更新 status
        - 新 content → 新增
        - 旧的 content 不在新列表中 → 保留（可能是遗漏）
      
      这种设计让模型可以用增量方式更新计划，
      而不需要每次重写整个列表。
    """
    
    def __init__(self):
        self.todos: list[TodoItem] = []
        self._rounds_without_update: int = 0  # 连续未更新轮数
    
    @property
    def nag_threshold(self) -> int:
        """Nag Reminder 触发阈值：连续 N 轮未使用 todo_write 就提醒"""
        return 3
    
    @property
    def needs_nag(self) -> bool:
        """是否需要提醒模型使用 todo_write"""
        return self._rounds_without_update >= self.nag_threshold
    
    def mark_round_passed(self):
        """
        每轮对话结束时调用，追踪未使用 todo_write 的连续轮数。
        
        Nag Reminder 的设计精妙之处：
          为什么不直接强制每轮都写？因为有些简单的单步操作
          （"ls 一下"）不需要计划。Nag Reminder 的设计前提是：
          需要计划的任务自然会多轮对话，不需要计划的任务一轮就结束。
        """
        self._rounds_without_update += 1
    
    def merge(self, new_todos: list[dict]) -> str:
        """
        合并新的待办列表。
        
        合并策略：
          1. 遍历新列表中的每一项
          2. 如果 content 匹配已有项 → 更新 status
          3. 如果 content 不匹配 → 新增
          
        注意：旧列表中有但新列表中没有的项会被保留。
        这是有意为之——防止模型在更新时遗漏任务。
        
        Returns:
            合并后的人类可读摘要
        """
        # 构建 content → TodoItem 的映射（保留旧项）
        content_map: dict[str, TodoItem] = {
            t.content: t for t in self.todos
        }
        
        changes = []
        
        for item_dict in new_todos:
            content = item_dict["content"]
            new_status = item_dict.get("status", "pending")
            
            if content in content_map:
                # 已存在的项 → 更新状态
                existing = content_map[content]
                if existing.status != new_status:
                    old_status = existing.status
                    existing.status = new_status
                    changes.append(f"  [{content[:40]}]: {old_status} → {new_status}")
            else:
                # 新项 → 添加到映射
                new_item = TodoItem(content=content, status=new_status)
                content_map[content] = new_item
                changes.append(f"  + [{content[:40]}]: {new_status}")
        
        self.todos = list(content_map.values())
        self._rounds_without_update = 0  # 重置计数器
        
        if changes:
            return "计划已更新:\n" + "\n".join(changes)
        return "计划无变化"
    
    def format_for_prompt(self) -> str:
        """
        格式化待办列表，用于注入到 system prompt 或用户消息中。
        
        格式化的列表让 LLM 能清楚地看到当前进度：
          - completed: ✅ 已完成（会给 LLM 成就感）
          - in_progress: 🔄 进行中（当前焦点）
          - pending: ⏳ 待处理
          - cancelled: ❌ 已取消
        
        这个常驻在上下文中的列表起到"锚点"作用——
        无论对话多长，Agent 始终知道当前任务是哪个。
        """
        if not self.todos:
            return "（暂无计划）"
        
        status_icons = {
            "completed": "✅",
            "in_progress": "🔄",
            "pending": "⏳",
            "cancelled": "❌",
        }
        
        lines = ["当前计划:"]
        for i, todo in enumerate(self.todos, 1):
            icon = status_icons.get(todo.status, "❓")
            lines.append(f"  {i}. {icon} {todo.content}")
        
        stats = {
            s: sum(1 for t in self.todos if t.status == s)
            for s in ("completed", "in_progress", "pending", "cancelled")
        }
        done = stats["completed"]
        total = done + stats["in_progress"] + stats["pending"]
        
        if total > 0:
            lines.append(f"\n进度: {done}/{total} 已完成"
                        f"{' (完成!)' if done == total else ''}")
        
        return "\n".join(lines)
    
    def get_nag_message(self) -> str:
        """
        生成提醒消息，提示模型使用 todo_write。
        
        设计考量：
          不强制要求使用 todo_write，只给一个温和的提醒。
          让模型自己判断是否需要计划。
        """
        return (
            "💡 提示: 你已经连续多轮没有更新任务计划。"
            "如果当前任务比较复杂，建议使用 todo_write 来规划和追踪进度。"
            "简单的单步操作可以忽略此提醒。"
        )
    
    def to_dict(self) -> list[dict]:
        """序列化为字典列表，用于持久化存储"""
        return [t.to_dict() for t in self.todos]


# ============================================================
# 第三部分：todo_write 工具定义
# ============================================================

def create_todo_write_tool(todo_manager: TodoManager):
    """
    创建 todo_write 工具处理器。
    
    这是一个"元工具"——不操作文件系统，不运行命令，
    只维护一个带状态的步骤列表。
    
    返回的函数可以直接注册到 ToolRegistry 中。
    """
    from talclaw.tools import BaseTool, ToolResult
    
    class TodoWriteTool(BaseTool):
        """
        任务计划管理工具。
        
        用法：传入待办列表来创建或更新计划。
        只传需要变更的项，不需要重复已有项。
        """
        
        @property
        def name(self) -> str:
            return "todo_write"
        
        @property
        def description(self) -> str:
            return (
                "创建和管理结构化的任务计划。"
                "用于追踪多步骤任务的进度。"
                "将新计划与旧计划合并（相同内容的项会更新状态）。"
                "格式: [{\"content\": \"任务描述\", \"status\": \"状态\"}, ...]"
                "状态: pending(待处理), in_progress(进行中), completed(已完成), cancelled(已取消)"
                "规则: 同时只能有一个 in_progress 任务。"
            )
        
        @property
        def parameters(self) -> dict:
            return {
                "type": "object",
                "properties": {
                    "todos": {
                        "type": "array",
                        "description": "待办列表（JSON 数组）",
                        "items": {
                            "type": "object",
                            "properties": {
                                "content": {
                                    "type": "string",
                                    "description": "任务描述"
                                },
                                "status": {
                                    "type": "string",
                                    "enum": ["pending", "in_progress", "completed", "cancelled"],
                                    "description": "任务状态"
                                },
                            },
                            "required": ["content", "status"],
                        },
                    },
                },
                "required": ["todos"],
            }
        
        def execute(self, todos: list = None, **kwargs) -> ToolResult:
            if not todos:
                return ToolResult(content="计划为空，未做修改")
            
            # 验证只有一个 in_progress
            in_progress_count = sum(
                1 for t in todos if t.get("status") == "in_progress"
            )
            if in_progress_count > 1:
                return ToolResult(
                    content="错误：同时只能有一个 in_progress 任务。请先完成或暂停当前任务。",
                    error=True,
                )
            
            summary = todo_manager.merge(todos)
            plan_view = todo_manager.format_for_prompt()
            
            return ToolResult(
                content=f"{summary}\n\n{plan_view}",
                metadata={"todo_count": len(todo_manager.todos)},
            )
    
    return TodoWriteTool()
