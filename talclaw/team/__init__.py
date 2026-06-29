"""
团队协作系统 — s15-s18

学习路径：
  s15 Agent Teams  — 多 Agent 通信（消息总线 + 收件箱）
  s16 Protocols    — 结构化协作协议（请求-响应 + 审批）
  s17 Autonomous   — 自主 Agent（自己看板、自己认领）
  s18 Worktree     — 文件隔离（Git worktree 防止并发冲突）

设计演进：
  单 Agent → 子 Agent (s06) → 队友 (s15) → 自主队友 (s17)

  s06 子 Agent: 函数调用模型 (spawn → work → return)
  s15 队友:     Actor 模型 (spawn → work → message → ...)
  s17 自主:     Agent 模型 (spawn → poll → claim → work → ...)

核心转变：
  从"调用"到"协作"——前者是同步阻塞的，后者是异步非阻塞的。
  从"管理者分配"到"市场认领"——任务看板是公共资源，队友自主认领。

通信设计：
  JSONL 文件收件箱作为消息总线 (.talclaw/mailboxes/{agent}.jsonl)
  - 不需要消息中间件（RabbitMQ/Kafka）
  - 不需要网络通信
  - 用文件系统实现了 pub/sub

Learn from: s15-s18
"""

import json
import threading
import time
import subprocess
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, Callable
from enum import Enum, auto

from talclaw.config import config


# ============================================================
# s15: 消息总线 + 队友 spawn
# ============================================================

class MessageType(Enum):
    """消息类型枚举"""
    MESSAGE = auto()              # 普通消息
    SHUTDOWN_REQUEST = auto()     # 关机请求 (s16)
    SHUTDOWN_RESPONSE = auto()    # 关机响应 (s16)
    PLAN_REQUEST = auto()         # 计划审批请求 (s16)
    PLAN_RESPONSE = auto()        # 计划审批响应 (s16)
    BROADCAST = auto()            # 广播消息
    PERMISSION_REQUEST = auto()   # 权限冒泡请求


@dataclass
class TeamMessage:
    """
    团队消息。
    
    每条消息序列化为一行 JSON，追加到收件箱文件（JSONL 格式）。
    
    JSONL 的设计选择：
      优点：简单、可追加、人类可读、不需要锁（追加写是原子的）
      缺点：不支持消息优先级、大量消息时性能下降
      
    CC 的真实实现有更复杂的消息类型和并发处理。
    """
    msg_id: str
    msg_type: str            # MessageType 的值
    sender: str              # 发送者 agent ID
    recipient: str           # 接收者 agent ID（或 "all" 表示广播）
    content: str             # 消息内容
    request_id: str = ""     # 关联的请求 ID（协议消息用）
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    
    def to_dict(self) -> dict:
        return {
            "msg_id": self.msg_id,
            "msg_type": self.msg_type,
            "sender": self.sender,
            "recipient": self.recipient,
            "content": self.content,
            "request_id": self.request_id,
            "timestamp": self.timestamp,
        }
    
    @classmethod
    def from_dict(cls, d: dict) -> "TeamMessage":
        return cls(**d)


class MessageBus:
    """
    消息总线 — 文件收件箱实现。
    
    每个 Agent 有一个收件箱文件：.talclaw/mailboxes/{agent_id}.jsonl
    
    消息以追加模式写入（append），读取时按行解析。
    
    JSONL 格式的优势：
      - 追加写是原子的（不需要文件锁）
      - 每行独立可解析（不需要读取整个文件）
      - 人类可读，易于调试
    
    线程安全：使用锁保护计数器递增和读写操作。
    """
    
    _counter = 0  # 全局消息计数器
    _counter_lock = threading.Lock()  # 保护计数器
    _mailbox_locks: dict[str, threading.Lock] = {}  # 每个邮箱一个锁
    _mailbox_locks_lock = threading.Lock()  # 保护锁字典
    
    def __init__(self):
        self.mailbox_dir = config.mailboxes_dir
        self.mailbox_dir.mkdir(parents=True, exist_ok=True)
    
    def _mailbox_path(self, agent_id: str) -> Path:
        return self.mailbox_dir / f"{agent_id}.jsonl"
    
    def _get_mailbox_lock(self, agent_id: str) -> threading.Lock:
        """获取指定邮箱的锁（线程安全地创建）"""
        with MessageBus._mailbox_locks_lock:
            if agent_id not in MessageBus._mailbox_locks:
                MessageBus._mailbox_locks[agent_id] = threading.Lock()
            return MessageBus._mailbox_locks[agent_id]
    
    def send(self, msg_type: str, sender: str, recipient: str,
             content: str, request_id: str = "") -> TeamMessage:
        """
        发送消息到指定收件人的收件箱。
        
        线程安全：使用锁保护计数器递增，避免 ID 重复。
        """
        with MessageBus._counter_lock:
            MessageBus._counter += 1
            counter_val = MessageBus._counter
        
        msg = TeamMessage(
            msg_id=f"msg_{counter_val}_{datetime.now().strftime('%H%M%S')}",
            msg_type=msg_type,
            sender=sender,
            recipient=recipient,
            content=content,
            request_id=request_id,
        )
        
        mailbox = self._mailbox_path(recipient)
        lock = self._get_mailbox_lock(recipient)
        with lock:
            with open(mailbox, "a") as f:
                f.write(json.dumps(msg.to_dict(), ensure_ascii=False) + "\n")
        
        return msg
    
    def broadcast(self, msg_type: str, sender: str, content: str,
                  recipients: list[str]) -> list[TeamMessage]:
        """广播消息给多个收件人"""
        return [
            self.send(msg_type, sender, r, content)
            for r in recipients
        ]
    
    def receive(self, agent_id: str, mark_read: bool = True) -> list[TeamMessage]:
        """
        读取指定 Agent 的收件箱。
        
        线程安全：使用邮箱锁保护读→删操作，防止并发接收时丢消息。
        
        Args:
            agent_id: 收件人 ID
            mark_read: 读取后是否清空收件箱（默认清空）
        """
        mailbox = self._mailbox_path(agent_id)
        if not mailbox.exists():
            return []
        
        lock = self._get_mailbox_lock(agent_id)
        with lock:
            messages = []
            with open(mailbox, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        messages.append(TeamMessage.from_dict(json.loads(line)))
                    except (json.JSONDecodeError, KeyError, TypeError):
                        continue
            
            if mark_read and messages:
                # 清空收件箱（在锁内完成读＋删，原子化）
                mailbox.unlink()
        
        return messages
    
    def format_for_injection(self, agent_id: str) -> str:
        """
        读取收件箱内容，格式化后注入到对话中。
        
        在 Agent 循环的每一轮结束后调用，
        将队友的消息注入到 messages 中。
        """
        msgs = self.receive(agent_id, mark_read=True)
        if not msgs:
            return ""
        
        lines = ["[收件箱消息]"]
        for msg in msgs:
            lines.append(f"  [{msg.msg_type}] {msg.sender}: {msg.content}")
        
        return "\n".join(lines)


# ============================================================
# s15: 队友管理
# ============================================================

class Teammate:
    """
    队友 — 一个独立的 Agent 实例。
    
    和 s06 子 Agent 的关键区别：
    
                   │ s06 子 Agent    │ s15 队友
    ───────────────┼────────────────┼─────────────────
    生命周期        │ 一次性           │ 多轮（10轮）
    通信方式        │ 只回传结论       │ 异步收件箱，持续通信
    上下文          │ 完全隔离         │ 通过消息共享
    协作模式        │ 函数调用模型     │ Actor 模型
    """
    
    def __init__(self, agent_id: str, role: str, 
                 system_prompt: str, tool_names: list[str] = None):
        """
        Args:
            agent_id: 队友唯一标识（如 "backend", "frontend"）
            role: 职责描述（如 "后端工程师"）
            system_prompt: 队友的系统提示词
            tool_names: 队友可用的工具列表（可选，默认全部）
        """
        self.agent_id = agent_id
        self.role = role
        self.system_prompt = system_prompt
        self.tool_names = tool_names
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._message_callback: Optional[Callable] = None
    
    def start(self, message_bus: MessageBus, 
              on_message: Callable = None):
        """
        启动队友线程。
        
        Args:
            message_bus: 共享的消息总线
            on_message: 收到消息时的回调
        """
        self._running = True
        self._message_callback = on_message
        
        def _run():
            while self._running:
                # 检查收件箱
                messages = message_bus.receive(self.agent_id)
                if messages and self._message_callback:
                    for msg in messages:
                        self._message_callback(msg)
                time.sleep(1)  # 轮询间隔
        
        self._thread = threading.Thread(target=_run, daemon=True)
        self._thread.start()
    
    def stop(self):
        """停止队友线程"""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)


# ============================================================
# s16: 结构化协议
# ============================================================

class ProtocolManager:
    """
    协议管理器 — s16 Team Protocols
    
    管理结构化协作协议的状态。
    
    两种核心协议：
    
    1. Shutdown 协议（优雅退出）：
       Lead → shutdown_request → 队友
       队友 → shutdown_response(approved) → Lead
       
    2. Plan Approval 协议（高风险计划审批）：
       队友 → plan_approval_request → Lead
       Lead → plan_approval_response(approved/rejected) → 队友
       
    协议 = 共享的通信契约。
    当通信双方理解彼此的意图和期望时，
    不需要反复确认"你收到了吗""我可以开始了吗"。
    协议把这种理解编码为固定的消息格式和状态机。
    """
    
    def __init__(self, message_bus: MessageBus):
        self.bus = message_bus
        self._pending_requests: dict[str, dict] = {}  # {request_id: status_info}
    
    def request_shutdown(self, requester: str, target: str,
                         reason: str = "") -> str:
        """发送关机请求"""
        request_id = f"shutdown_{datetime.now().strftime('%H%M%S')}"
        self.bus.send(
            msg_type="shutdown_request",
            sender=requester,
            recipient=target,
            content=reason or "请优雅地退出",
            request_id=request_id,
        )
        self._pending_requests[request_id] = {
            "type": "shutdown",
            "status": "pending",
        }
        return request_id
    
    def respond_shutdown(self, responder: str, requester: str,
                         approved: bool, request_id: str):
        """响应关机请求"""
        self.bus.send(
            msg_type="shutdown_response",
            sender=responder,
            recipient=requester,
            content="approved" if approved else "rejected",
            request_id=request_id,
        )
        if request_id in self._pending_requests:
            self._pending_requests[request_id]["status"] = (
                "approved" if approved else "rejected"
            )
    
    def request_plan_approval(self, requester: str, approver: str,
                              plan: str) -> str:
        """请求计划审批"""
        request_id = f"plan_{datetime.now().strftime('%H%M%S')}"
        self.bus.send(
            msg_type="plan_request",
            sender=requester,
            recipient=approver,
            content=plan,
            request_id=request_id,
        )
        self._pending_requests[request_id] = {
            "type": "plan",
            "status": "pending",
            "plan": plan,
        }
        return request_id


# ============================================================
# s17: 自主 Agent
# ============================================================

class AutonomousAgent:
    """
    自主 Agent — s17
    
    不再是"等活干的工人"，而是"自己找活干的贡献者"。
    
    生命周期三阶段：
      SPAWN → WORK（主动认领并执行）→ IDLE（轮询看板找活）→ SHUTDOWN
    
    从"管理者分配"到"市场认领"：
      s15 是计划经济模型（Lead 分配一切）
      s17 是市场经济模型（看板上的任务是公共资源，队友自主认领）
      
    市场模型的优点：去中心化、可扩展
    市场模型的缺点：可能导致某些任务被"挑肥拣瘦"
    """
    
    def __init__(self, agent_id: str, task_manager, message_bus: MessageBus):
        self.agent_id = agent_id
        self.task_manager = task_manager
        self.bus = message_bus
        self.state = "idle"  # idle | working | shutting_down
        self._running = False
    
    def scan_and_claim(self):
        """扫描未认领任务并尝试认领（原子操作）"""
        unclaimed = self.task_manager.get_unclaimed()
        if not unclaimed:
            return None
        
        # 认领第一个可用任务
        task = unclaimed[0]
        ok, _ = self.task_manager.claim(task.task_id, self.agent_id)
        if ok:
            self.state = "working"
            return task
        return None
    
    def poll_loop(self, interval: float = 5.0):
        """
        轮询循环：定时检查收件箱和任务看板。
        
        每 interval 秒检查一次：
          1. 收件箱（协议消息优先）
          2. 任务看板（自动认领）
        
        轮询 vs 事件驱动：
          当前使用轮询，CPU 效率不高。
          进阶方案：使用文件系统事件（fs.watch）
          监听任务文件目录，任务变化时立即通知。
        """
        self._running = True
        
        while self._running and self.state != "shutting_down":
            # 1. 检查收件箱
            messages = self.bus.receive(self.agent_id)
            for msg in messages:
                if msg.msg_type == "shutdown_request":
                    self.state = "shutting_down"
                    break
            
            # 2. 如果空闲，扫描任务看板
            if self.state == "idle":
                task = self.scan_and_claim()
                if task:
                    # 通知 Lead
                    self.bus.send(
                        msg_type="message",
                        sender=self.agent_id,
                        recipient="lead",
                        content=f"已自动认领任务: {task.title}",
                    )
            
            time.sleep(interval)
    
    def start(self):
        """启动自主 Agent"""
        self._thread = threading.Thread(target=self.poll_loop, daemon=True)
        self._thread.start()
    
    def stop(self):
        """停止自主 Agent"""
        self._running = False


# ============================================================
# s18: Worktree 隔离
# ============================================================

class WorktreeManager:
    """
    Git Worktree 管理器 — s18
    
    核心问题：
      多个 Agent 队友在同一个目录下工作，
      Alice 改 auth.py 的同时 Bob 也在改，互相覆盖。
    
    解决方案：
      每个任务创建独立的 Git worktree + 分支。
      
      /project (main)
        ├── .worktrees/task-1 (branch worktree/task-1) → Alice
        ├── .worktrees/task-2 (branch worktree/task-2) → Bob
        └── .worktrees/task-3 (branch worktree/task-3) → Carol
      
    设计优势：
      - 与 Git 原生集成（回滚、合并、diff 都是标准 Git 操作）
      - 文件隔离彻底（不同 worktree 有独立的文件系统视图）
      - 任务失败时 worktree 是完整的问题现场快照
    
    隔离的局限性：
      Worktree 隔离了文件，但没有隔离其他资源——
      数据库连接、端口号、内存还是共享的。
      全面的隔离需要容器（Docker）。
    """
    
    def __init__(self, repo_path: Path = None):
        self.repo_path = repo_path or config.workspace_dir
        self.worktrees_dir = self.repo_path / ".worktrees"
    
    def create(self, task_id: str, base_branch: str = "main") -> tuple[bool, str]:
        """
        为任务创建独立的 worktree。
        
        执行：
          1. git worktree add .worktrees/{task_id} -b worktree/{task_id}
          2. 返回 worktree 路径
        """
        worktree_path = self.worktrees_dir / task_id
        branch_name = f"worktree/{task_id}"
        
        try:
            result = subprocess.run(
                ["git", "worktree", "add", str(worktree_path),
                 "-b", branch_name, base_branch],
                capture_output=True, text=True, timeout=30,
                cwd=str(self.repo_path),
            )
            if result.returncode == 0:
                return True, str(worktree_path)
            else:
                return False, result.stderr.strip()
        except Exception as e:
            return False, f"创建 worktree 失败: {e}"
    
    def remove(self, task_id: str, force: bool = False) -> bool:
        """移除 worktree"""
        worktree_path = self.worktrees_dir / task_id
        if not worktree_path.exists():
            return True
        
        try:
            cmd = ["git", "worktree", "remove"]
            if force:
                cmd.append("--force")
            cmd.append(str(worktree_path))
            
            subprocess.run(cmd, capture_output=True,
                          timeout=30, cwd=str(self.repo_path))
            return True
        except Exception:
            return False
    
    def list_worktrees(self) -> list[str]:
        """列出所有 worktree"""
        try:
            result = subprocess.run(
                ["git", "worktree", "list", "--porcelain"],
                capture_output=True, text=True, timeout=10,
                cwd=str(self.repo_path),
            )
            lines = result.stdout.strip().split("\n")
            return [l.replace("worktree ", "") for l in lines if l.startswith("worktree ")]
        except Exception:
            return []


# 全局单例
message_bus = MessageBus()
protocol_manager = ProtocolManager(message_bus)
worktree_manager = WorktreeManager()
