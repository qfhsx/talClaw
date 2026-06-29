"""
命令执行工具 — s01 Agent Loop 的唯一工具，也是所有阶段的基础工具

核心理念：
  Bash 是一种"元工具"（Meta-Tool）—— 它让 Agent 可以通过 shell
  使用操作系统中的所有其他工具。这很像 Unix 哲学：
  给你一个强大的通用接口，而非一百个专用按钮。

  代价是：模型需要自己构造命令、解析输出，出错的概率更大。
  
  所以 s02 会添加更原子化的文件工具，让常见操作更可靠。

安全问题（s03 Permission 的前身）：
  当前只做了最基础的命令黑名单。s03 会引入完整的三道闸门权限管线。
"""

import subprocess
import shlex
from pathlib import Path
from talclaw.tools import BaseTool, ToolResult, registry
from talclaw.config import config


# ============================================================
# 危险命令黑名单（s03 权限系统的前身）
# ============================================================
# 
# 这些命令在任何情况下都不应该执行。
# s03 会把这个简单的字符串匹配升级为三道闸门的完整权限管线。

DANGEROUS_PATTERNS = [
    "rm -rf /",        # 删除根目录
    "rm -rf /*",        # 删除根目录所有文件
    "sudo ",            # 提权操作
    "shutdown",         # 关机
    "reboot",           # 重启
    "mkfs.",            # 格式化磁盘
    "dd if=",           # 磁盘直接写入
    ":(){ :|:& };:",    # Fork Bomb
]


def is_dangerous_command(command: str) -> tuple[bool, str]:
    """
    检查命令是否匹配危险模式。
    
    Returns:
        (是否危险, 匹配到的危险模式描述)
    """
    cmd_lower = command.lower().strip()
    for pattern in DANGEROUS_PATTERNS:
        if pattern in cmd_lower:
            return True, f"匹配危险模式: '{pattern}'"
    return False, ""


# ============================================================
# Bash 工具实现
# ============================================================

class BashTool(BaseTool):
    """
    Bash 工具 —— Agent 最基础的能力。
    
    让 Agent 可以执行任意 shell 命令来完成文件操作、代码运行、系统查询等。
    
    安全设计（基础版，s03 将升级）：
      - 黑名单拒绝明显危险的命令
      - 超时保护（防止命令无限挂起）
      - 输出截断（防止命令输出撑爆上下文）
    
    Learn from: s01_agent_loop — 一个循环 + bash，就是完整的 Agent。
    """
    
    @property
    def name(self) -> str:
        return "bash"
    
    @property
    def description(self) -> str:
        return (
            "在 shell 中执行命令。"
            "用于运行脚本、安装依赖、编译代码、操作文件等。"
            "注意：命令在项目工作目录中执行。"
            "输出超过 50000 字符会被截断。超时时间为 120 秒。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "要执行的 shell 命令"
                },
                "timeout": {
                    "type": "integer",
                    "description": "超时秒数，默认 120，最大 300",
                    "default": 120,
                },
                "run_in_background": {
                    "type": "boolean",
                    "description": "是否在后台执行（用于耗时长的命令如 pip install）",
                    "default": False,
                },
            },
            "required": ["command"],
        }
    
    def execute(self, command: str, timeout: int = 120,
                run_in_background: bool = False, **kwargs) -> ToolResult:
        """
        执行 shell 命令。
        
        执行流程：
          1. 危险命令检查 → 命中则拒绝
          2. subprocess.run 在 shell 中执行
          3. 合并 stdout + stderr
          4. 超时保护
          5. 输出截断
        
        注意：当前版本后台执行不会真正异步，s13 会实现真正的后台任务。
        """
        # 安全检查
        is_danger, reason = is_dangerous_command(command)
        if is_danger:
            return ToolResult(
                content=f"拒绝执行危险命令: {reason}",
                error=True,
                metadata={"command": command, "blocked_reason": reason},
            )
        
        # 超时限制（最大 300 秒）
        timeout = min(timeout, 300)
        
        try:
            # 在工作目录中执行
            result = subprocess.run(
                command,
                shell=True,                    # 使用 shell 解释器
                capture_output=True,           # 捕获 stdout 和 stderr
                text=True,                     # 文本模式（非 bytes）
                timeout=timeout,               # 超时限制
                cwd=str(config.workspace_dir), # 工作目录
                env={**__import__('os').environ, "PYTHONUNBUFFERED": "1"},
                # PYTHONUNBUFFERED=1: 确保 Python 子进程输出不被缓冲
            )
            
            # 合并 stdout 和 stderr
            output = result.stdout
            if result.stderr:
                output += f"\n[stderr]\n{result.stderr}"
            
            # 截断过长的输出，防止撑爆上下文窗口（s08 Context Compact 的前身）
            max_output = 50000
            if len(output) > max_output:
                output = output[:max_output] + f"\n...(输出被截断，共 {len(output)} 字符)"
            
            return ToolResult(
                content=output.strip() or f"(命令执行完毕，退出码: {result.returncode})",
                error=result.returncode != 0,
                metadata={
                    "command": command,
                    "exit_code": result.returncode,
                    "truncated": len(output) > max_output,
                },
            )
            
        except subprocess.TimeoutExpired:
            return ToolResult(
                content=f"命令超时（>{timeout}秒）: {command[:100]}...",
                error=True,
                metadata={"command": command, "reason": "timeout"},
            )
        except FileNotFoundError as e:
            return ToolResult(
                content=f"命令未找到: {e}",
                error=True,
            )
        except Exception as e:
            return ToolResult(
                content=f"执行命令时出错: {type(e).__name__}: {e}",
                error=True,
            )
    
    def is_concurrency_safe(self, other_tools: list[str]) -> bool:
        """bash 命令可能有副作用，默认不并发"""
        return False


# ============================================================
# 注册到全局工具注册表
# ============================================================

# 这是 Agent 最核心的工具，任何阶段的 Agent 都需要它
bash_tool = BashTool()
registry.register(bash_tool)
