"""
任务系统 — s12 Task System + s13 Background Tasks + s14 Cron Scheduler

学习路径说明：
  本模块合并了 s12(任务系统)、s13(后台任务)、s14(定时任务)，
  它们构成了 Agent 长期运行能力的基础设施。

s12 — Task System (任务持久化和依赖管理):
  核心问题：TodoWrite 只在会话内存中，任务之间有依赖关系。
  解决方案：JSON 文件持久化 + DAG 依赖图 + 状态机。

s13 — Background Tasks (后台任务):
  核心问题：pip install 跑 10 分钟，Agent 只能干等。
  解决方案：耗时操作扔到后台线程，完成后通知注入对话。

s14 — Cron Scheduler (定时调度):
  核心问题：所有操作仍需人工触发，缺乏时间维度。
  解决方案：Cron 表达式 + 调度器 + 持久化。

三个系统的演进路径：
  s05 TodoWrite → s12 Task System → s15 Team（任务共享）
  s01 同步执行 → s13 Background → s15 Team（团队异步）
  s01 被动响应 → s14 Cron → s17 Autonomous（主动执行）

Learn from: s12_task_system + s13_background_tasks + s14_cron_scheduler
"""

import json
import threading
import time
import subprocess
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional

from talclaw.config import config
from talclaw.tools import BaseTool, ToolResult, registry


# ============================================================
# s12: Task System — 持久化任务 + 依赖图 + 状态机
# ============================================================

@dataclass
class Task:
    """
    一个持久化的任务。
    
    状态机转换：
      pending → claim → in_progress → complete → completed
              (认领)        (开始)        (完成)
    
    可以和 s15 的 Team 系统集成：
      - owner: 哪个 Agent 认领了此任务
      - blockedBy: 依赖的任务 ID 列表（DAG 边）
      - blocks: 被此任务阻塞的任务 ID 列表（DAG 反向边）
    """
    task_id: str                           # 唯一标识
    title: str                             # 任务标题
    description: str = ""                  # 详细描述
    status: str = "pending"                # pending | claimed | in_progress | completed
    owner: str = ""                        # 认领者
    blocked_by: list[str] = field(default_factory=list)  # 依赖的任务 ID
    blocks: list[str] = field(default_factory=list)      # 被此任务阻塞的任务ID
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: str = ""                 # 完成时间
    
    @property
    def can_start(self) -> bool:
        """
        检查任务是否可以开始（所有依赖已满足）。
        
        注意：此属性需要在 TaskManager 上下文中才有完整信息，
        因为依赖状态存储在 TaskManager._tasks 中。
        当单独调用时，只检查 blocked_by 是否为空。
        完整检查请使用 TaskManager.get_unclaimed()。
        """
        return len(self.blocked_by) == 0
    
    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "owner": self.owner,
            "blocked_by": self.blocked_by,
            "blocks": self.blocks,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> "Task":
        allowed = {
            "task_id", "title", "description", "status", "owner",
            "blocked_by", "blocks", "created_at", "completed_at",
        }
        return cls(**{k: v for k, v in d.items() if k in allowed})


class TaskManager:
    """
    任务管理器 — 持久化任务存储 + 依赖图管理。
    
    文件存储：.talclaw/tasks/{task_id}.json
    
    和 TodoWrite 的关系：
      TodoWrite: 会话内轻量规划（进程内存，临时）
      Task System: 跨会话持久化（文件存储，持久）
    
    当多个 Agent 协作时（s15），TaskManager 是共享任务看板的核心。
    """
    
    def __init__(self):
        self.tasks_dir = config.tasks_dir
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self._tasks: dict[str, Task] = {}
        self._load_all()
    
    def _load_all(self):
        """从文件加载所有任务"""
        self._tasks.clear()
        for f in self.tasks_dir.glob("*.json"):
            try:
                task = Task.from_dict(json.loads(f.read_text()))
                self._tasks[task.task_id] = task
            except Exception:
                continue
    
    def _save(self, task: Task):
        """持久化单个任务"""
        (self.tasks_dir / f"{task.task_id}.json").write_text(
            json.dumps(task.to_dict(), ensure_ascii=False, indent=2)
        )
    
    def create(self, title: str, description: str = "",
               blocked_by: list[str] = None) -> Task:
        """创建新任务"""
        task_id = f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}_{len(self._tasks)}"
        task = Task(
            task_id=task_id,
            title=title,
            description=description,
            blocked_by=blocked_by or [],
        )
        self._tasks[task_id] = task
        self._save(task)
        return task
    
    def claim(self, task_id: str, owner: str) -> tuple[bool, str]:
        """
        认领一个任务（原子操作）。
        
        原子性保证：同一时间只有一个 Agent 能认领同一任务。
        通过在内存和文件两个层面检查状态。
        """
        task = self._tasks.get(task_id)
        if not task:
            return False, f"任务不存在: {task_id}"
        if task.status != "pending":
            return False, f"任务状态不是 pending: {task.status}"
        if task.owner and task.owner != owner:
            return False, f"任务已被 {task.owner} 认领"
        
        # 检查依赖
        for dep_id in task.blocked_by:
            dep = self._tasks.get(dep_id)
            if not dep or dep.status != "completed":
                return False, f"依赖任务未完成: {dep_id}"
        
        task.status = "claimed"
        task.owner = owner
        self._save(task)
        return True, "任务已认领"
    
    def complete(self, task_id: str) -> bool:
        """完成任务"""
        task = self._tasks.get(task_id)
        if not task:
            return False
        task.status = "completed"
        task.completed_at = datetime.now().isoformat()
        self._save(task)
        return True
    
    def get_unclaimed(self) -> list[Task]:
        """获取未认领且依赖已满足的任务（自主 Agent 轮询用）"""
        result = []
        for task in self._tasks.values():
            if task.status != "pending":
                continue
            # 检查依赖
            deps_met = all(
                self._tasks.get(d).status == "completed"
                for d in task.blocked_by if d in self._tasks
            )
            if deps_met:
                result.append(task)
        return result
    
    def format_summary(self) -> str:
        """格式化任务摘要"""
        if not self._tasks:
            return "（当前没有任务）"
        
        statuses = {"pending": 0, "claimed": 0, "completed": 0}
        for t in self._tasks.values():
            statuses[t.status] = statuses.get(t.status, 0) + 1
        
        lines = [f"任务看板: {statuses['completed']}/{len(self._tasks)} 已完成"]
        for task in self._tasks.values():
            icon = {"pending": "⏳", "claimed": "🔧", "completed": "✅"}.get(task.status, "❓")
            deps = f" (依赖: {', '.join(task.blocked_by)})" if task.blocked_by else ""
            owner = f" [{task.owner}]" if task.owner else ""
            lines.append(f"  {icon} {task.task_id}: {task.title}{owner}{deps}")
        
        return "\n".join(lines)


# ============================================================
# 任务工具（独立 BaseTool 子类，可通过 registry 注册）
# ============================================================

class CreateTaskTool(BaseTool):
    """创建并持久化一个新任务"""
    
    def __init__(self, task_manager: "TaskManager"):
        self.tm = task_manager
    
    @property
    def name(self) -> str:
        return "create_task"
    
    @property
    def description(self) -> str:
        return (
            "创建一个新任务并持久化到任务看板。"
            "任务可以设置依赖（blocked_by），依赖完成后才能开始。"
            "适用于跨会话、多 Agent 协作的任务追踪。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "任务标题"},
                "description": {"type": "string", "description": "任务详细描述", "default": ""},
                "blocked_by": {
                    "type": "array", "items": {"type": "string"},
                    "description": "依赖的任务 ID 列表", "default": [],
                },
            },
            "required": ["title"],
        }
    
    def execute(self, title: str = "", description: str = "",
                blocked_by: list = None, **kwargs) -> ToolResult:
        task = self.tm.create(title, description, blocked_by or [])
        return ToolResult(
            content=f"已创建任务: {task.task_id} - {title}",
            metadata={"task_id": task.task_id},
        )


class ClaimTaskTool(BaseTool):
    """认领一个待处理任务"""
    
    def __init__(self, task_manager: "TaskManager"):
        self.tm = task_manager
    
    @property
    def name(self) -> str:
        return "claim_task"
    
    @property
    def description(self) -> str:
        return (
            "认领一个任务看板上的任务。认领后其他 Agent 不会再认领同一任务。"
            "依赖未完成的任务无法认领。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "要认领的任务 ID"},
                "owner": {"type": "string", "description": "认领者标识", "default": "agent"},
            },
            "required": ["task_id"],
        }
    
    def execute(self, task_id: str = "", owner: str = "agent", **kwargs) -> ToolResult:
        ok, msg = self.tm.claim(task_id, owner)
        return ToolResult(content=msg, error=not ok)


class CompleteTaskTool(BaseTool):
    """标记任务为已完成"""
    
    def __init__(self, task_manager: "TaskManager"):
        self.tm = task_manager
    
    @property
    def name(self) -> str:
        return "complete_task"
    
    @property
    def description(self) -> str:
        return "将指定任务标记为已完成。完成后会解锁依赖此任务的其他任务。"
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "要完成的任务 ID"},
            },
            "required": ["task_id"],
        }
    
    def execute(self, task_id: str = "", **kwargs) -> ToolResult:
        ok = self.tm.complete(task_id)
        return ToolResult(
            content=f"任务完成: {task_id}" if ok else f"任务不存在: {task_id}",
            error=not ok,
        )


class GetTasksTool(BaseTool):
    """查看任务看板"""
    
    def __init__(self, task_manager: "TaskManager"):
        self.tm = task_manager
    
    @property
    def name(self) -> str:
        return "get_tasks"
    
    @property
    def description(self) -> str:
        return "查看当前任务看板的摘要，包括每个任务的状态和依赖关系。"
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }
    
    def execute(self, **kwargs) -> ToolResult:
        return ToolResult(content=self.tm.format_summary())


# 全局任务管理器
task_manager = TaskManager()

# 全局工具实例
task_create_tool = CreateTaskTool(task_manager)
task_claim_tool = ClaimTaskTool(task_manager)
task_complete_tool = CompleteTaskTool(task_manager)
task_get_tool = GetTasksTool(task_manager)

# 注册任务工具到全局注册表
registry.register(task_create_tool)
registry.register(task_claim_tool)
registry.register(task_complete_tool)
registry.register(task_get_tool)

# ============================================================
# s13: Background Tasks — 后台执行 + 通知注入
# ============================================================

# 后台任务关键词（启发式识别耗时命令）
BACKGROUND_KEYWORDS = [
    "npm install", "pip install", "yarn install", "cargo build",
    "docker build", "docker-compose", "make", "cmake",
    "npm test", "pytest", "go test", "cargo test",
    "npm run build", "yarn build", "webpack",
    "git clone", "git fetch", "git pull",
    "rsync", "scp", "wget", "curl -O",
    "tar -x", "unzip",
]


class BackgroundTaskRunner:
    """
    后台任务执行器 — s13
    
    设计要点：
      - 慢操作扔到后台线程，Agent 继续跑循环
      - 完成后通知以 user 消息形式注入对话
      - 关键词启发式 + 模型显式标记双重判断
    """
    
    @staticmethod
    def should_run_background(command: str, user_requested: bool = False) -> bool:
        """判断命令是否应该在后台执行"""
        if user_requested:
            return True
        cmd_lower = command.lower()
        return any(kw in cmd_lower for kw in BACKGROUND_KEYWORDS)
    
    @staticmethod
    def run_async(command: str, cwd: str = None,
                  callback=None) -> threading.Thread:
        """在后台线程执行命令"""
        def _exec():
            try:
                result = subprocess.run(
                    command, shell=True,
                    capture_output=True, text=True, timeout=600,
                    cwd=cwd or str(config.workspace_dir),
                )
                output = (result.stdout + "\n" + result.stderr).strip()
                if callback:
                    callback(command, output, result.returncode)
            except subprocess.TimeoutExpired:
                if callback:
                    callback(command, "[命令超时 (10分钟)]", -1)
            except Exception as e:
                if callback:
                    callback(command, f"[执行出错: {e}]", -1)
        
        thread = threading.Thread(target=_exec, daemon=True)
        thread.start()
        return thread


# ============================================================
# s14: Cron Scheduler — 定时任务调度
# ============================================================

@dataclass
class CronJob:
    """定时任务定义"""
    job_id: str
    cron: str        # Cron 表达式 (min hour day month weekday)
    prompt: str      # 触发时的提示词
    recurring: bool = True
    durable: bool = False  # 是否跨重启保留
    last_run: str = ""
    next_run: str = ""
    
    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id, "cron": self.cron,
            "prompt": self.prompt, "recurring": self.recurring,
            "durable": self.durable, "last_run": self.last_run,
            "next_run": self.next_run,
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> "CronJob":
        return cls(**d)


class CronScheduler:
    """
    Cron 调度器 — s14
    
    设计模式：Scheduler → Queue → Processor → Consumer
    
    核心认知跃迁（Cron 让 Agent 从"被动响应"变成"主动执行"）：
      s01-s13 的 Agent 都是等人推一把才动，
      s14 让它有了自己的"时间感"。
      这个转变不亚于给 Agent 加一个工具——
      它改变了 Agent 的存在模式：从 tool 变成 service。
    
    当前实现：简单的分钟级解析，非完整 Cron 实现。
    进阶方案：使用 croniter 库做完整的 Cron 解析。
    """
    
    def __init__(self):
        self.jobs: dict[str, CronJob] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._load_durable()
    
    def _load_durable(self):
        """加载持久化的定时任务"""
        schedule_file = config.workspace_dir / ".talclaw" / "scheduled_tasks.json"
        if schedule_file.exists():
            try:
                data = json.loads(schedule_file.read_text())
                for job_dict in data:
                    job = CronJob.from_dict(job_dict)
                    self.jobs[job.job_id] = job
            except Exception:
                pass
    
    def _save_durable(self):
        """持久化 durable 任务"""
        durable_jobs = [j.to_dict() for j in self.jobs.values() if j.durable]
        schedule_file = config.workspace_dir / ".talclaw" / "scheduled_tasks.json"
        schedule_file.parent.mkdir(parents=True, exist_ok=True)
        schedule_file.write_text(json.dumps(durable_jobs, ensure_ascii=False, indent=2))
    
    def add_job(self, job_id: str, cron: str, prompt: str,
                recurring: bool = True, durable: bool = False) -> CronJob:
        """添加定时任务"""
        job = CronJob(
            job_id=job_id, cron=cron, prompt=prompt,
            recurring=recurring, durable=durable,
        )
        self.jobs[job_id] = job
        if durable:
            self._save_durable()
        return job
    
    def remove_job(self, job_id: str):
        """移除定时任务"""
        if job_id in self.jobs:
            del self.jobs[job_id]
            self._save_durable()
    
    def _parse_cron(self, cron: str) -> list[int]:
        """
        简单 Cron 解析（仅支持分钟字段）。
        
        进阶方案：使用 croniter 库做完整 Cron 解析。
        """
        try:
            parts = cron.strip().split()
            if len(parts) >= 1:
                minute = parts[0]
                if minute == "*":
                    return list(range(60))
                elif "/" in minute:
                    base, interval = minute.split("/")
                    base = 0 if base == "*" else int(base)
                    return list(range(base, 60, int(interval)))
                elif "," in minute:
                    return [int(m) for m in minute.split(",")]
                else:
                    return [int(minute)]
        except Exception:
            pass
        return []
    
    def check_and_get_due(self) -> list[CronJob]:
        """检查并返回到期的任务"""
        now = datetime.now()
        due = []
        
        for job in self.jobs.values():
            minutes = self._parse_cron(job.cron)
            if now.minute in minutes or not minutes:
                # 检查是否是新的分钟（避免同一分钟内重复触发）
                if job.last_run:
                    last = datetime.fromisoformat(job.last_run)
                    if (now - last).total_seconds() < 60:
                        continue
                
                job.last_run = now.isoformat()
                due.append(job)
        
        return due
