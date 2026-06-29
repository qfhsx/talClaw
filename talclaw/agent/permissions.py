"""
权限系统 — s03 Permission

核心理念：先划边界，再给自由。

三道闸门权限管线（顺序固定，不可更改）：

  ┌─────────────────────────────────────────────────────┐
  │                                                     │
  │  工具调用 ──→ ① 拒绝列表 ──→ ② 规则匹配 ──→ ③ 用户审批 ──→ 允许  │
  │               │ 硬编码黑名单    │ 上下文规则       │ 终端交互     │
  │               │ 直接拒绝       │ 需要审批→交给③    │ 等用户确认   │
  │               ▼                ▼                  ▼              │
  │              拒绝              需要审批            允许/拒绝      │
  └─────────────────────────────────────────────────────┘

关键设计原则：
  1. 硬拒绝优先（拒绝列表在最前面，没有例外）
  2. 软询问次之（规则匹配不确定的才问用户）
  3. 都没规则就放行（"明确禁止的不能做，其他的可以"）
  
对比："明确允许的可以做，其他的不行"——这种默认拒绝策略对 Agent 
太严格，会导致频繁打断用户体验。

Learn from: s03_permission — 权限和安全是两回事。
  权限控制的是"能不能做"，安全保证的是"做不坏"。
  真正的安全还需要沙箱层（容器/chroot/seccomp）。
"""

import re
from typing import Optional
from dataclasses import dataclass


# ============================================================
# 第一部分：权限决策结果
# ============================================================

class PermissionDecision:
    """权限决策结果的枚举"""
    ALLOW = "allow"           # 允许执行
    DENY = "deny"             # 拒绝执行
    ASK_USER = "ask_user"     # 需要用户确认


@dataclass
class PermissionResult:
    """权限检查的完整结果"""
    decision: str  # allow / deny / ask_user
    reason: str    # 决策原因（用于日志和用户提示）
    
    @property
    def is_allowed(self) -> bool:
        return self.decision == PermissionDecision.ALLOW
    
    @property
    def is_denied(self) -> bool:
        return self.decision == PermissionDecision.DENY
    
    @property
    def needs_approval(self) -> bool:
        return self.decision == PermissionDecision.ASK_USER


# ============================================================
# 第二部分：三道闸门实现
# ============================================================

class PermissionGate:
    """
    权限管线 — 串联三道闸门，按顺序检查。
    
    使用方式：
      gate = PermissionGate(workspace_dir)
      result = gate.check("bash", {"command": "ls -la"})
      if result.needs_approval:
          approved = ask_user(...)
    """
    
    def __init__(self, workspace_dir: str):
        self.workspace_dir = workspace_dir
        
        # ============================================================
        # 闸门 ①：拒绝列表（Deny List）
        # 
        # 硬编码的绝对禁止操作。这些操作在任何情况下都不允许。
        # 放在第一道闸门，确保它们没有任何绕过机会。
        # ============================================================
        self._bash_deny_patterns = [
            (r"rm\s+-rf\s+/", "禁止递归删除根目录"),
            (r"rm\s+-rf\s+/\*", "禁止删除根目录下所有文件"),
            (r"\bsudo\b", "禁止提权操作"),
            (r"\bshutdown\b", "禁止关机"),
            (r"\breboot\b", "禁止重启"),
            (r"\bmkfs\.", "禁止格式化磁盘"),
            (r"\bdd\s+if=", "禁止磁盘直接写入"),
            (r":\(\)\s*\{\s*:\|:&\s*\}\s*;:", "禁止 Fork Bomb"),
            (r"\bchmod\s+777\s+/", "禁止修改根目录权限"),
            (r">\s*/dev/sd[a-z]", "禁止直接写入磁盘设备"),
        ]
        
        # 文件操作拒绝模式
        self._file_deny_patterns = [
            (r"^/etc/", "禁止操作系统配置文件"),
            (r"^~?/\.ssh/", "禁止操作 SSH 密钥"),
            (r"^~?/\.aws/", "禁止操作 AWS 凭证"),
            (r"\.env$", "禁止操作环境变量文件"),
        ]
    
    # ----------------------------------------------------------
    # 闸门 ①：拒绝列表检查
    # ----------------------------------------------------------
    
    def _check_deny_list(self, tool_name: str, 
                         tool_input: dict) -> Optional[PermissionResult]:
        """
        第一道闸门：拒绝列表。
        
        对明显危险的操作直接拒绝，不给任何绕过机会。
        返回 None 表示不在拒绝列表中，继续后续检查。
        """
        # Bash 命令黑名单检查
        if tool_name == "bash":
            command = tool_input.get("command", "")
            for pattern, reason in self._bash_deny_patterns:
                if re.search(pattern, command, re.IGNORECASE):
                    return PermissionResult(
                        decision=PermissionDecision.DENY,
                        reason=f"拒绝列表命中: {reason}"
                    )
        
        # 文件操作路径黑名单检查
        if tool_name in ("read_file", "write_file", "edit_file"):
            filepath = tool_input.get("filepath", "")
            for pattern, reason in self._file_deny_patterns:
                if re.match(pattern, filepath):
                    return PermissionResult(
                        decision=PermissionDecision.DENY,
                        reason=f"拒绝列表命中: {reason}"
                    )
        
        return None  # 不在拒绝列表中，继续检查
    
    # ----------------------------------------------------------
    # 闸门 ②：规则匹配
    # ----------------------------------------------------------
    
    def _check_rules(self, tool_name: str, 
                     tool_input: dict) -> Optional[PermissionResult]:
        """
        第二道闸门：规则匹配。
        
        基于上下文的规则判断。这里执行的是"可能需要审批"的规则：
          - 在工作目录外写文件
          - 删除文件操作
          - 网络请求操作
        
        返回 ASK_USER 表示需要用户确认。
        返回 None 表示规则不匹配，直接放行。
        """
        # 文件写入规则
        if tool_name in ("write_file", "edit_file"):
            filepath = tool_input.get("filepath", "")
            from pathlib import Path
            
            try:
                resolved = (Path(self.workspace_dir) / filepath).resolve()
                ws = Path(self.workspace_dir).resolve()
                if not str(resolved).startswith(str(ws)):
                    return PermissionResult(
                        decision=PermissionDecision.ASK_USER,
                        reason=f"文件 '{filepath}' 在工作目录外部，需要确认"
                    )
            except (ValueError, OSError):
                return PermissionResult(
                    decision=PermissionDecision.ASK_USER,
                    reason=f"无效的文件路径 '{filepath}'，需要确认"
                )
        
        # Bash 命令中可能的危险操作
        if tool_name == "bash":
            command = tool_input.get("command", "").lower()
            
            # 删除文件操作
            if re.search(r"\brm\b", command):
                return PermissionResult(
                    decision=PermissionDecision.ASK_USER,
                    reason="命令包含 rm（删除）操作，需要确认"
                )
            
            # 网络下载并执行
            if re.search(r"curl.*\|.*sh", command) or \
               re.search(r"wget.*-O-.*\|", command):
                return PermissionResult(
                    decision=PermissionDecision.DENY,
                    reason="禁止从网络下载并直接执行脚本（安全风险）"
                )
        
        return None  # 规则不匹配，放行
    
    # ----------------------------------------------------------
    # 闸门 ③：用户审批（外部调用）
    # ----------------------------------------------------------
    
    # 这个闸门不在代码中实现，而是由调用方（CLI）处理。
    # check() 返回 ASK_USER 时，CLI 负责向用户展示并获取确认。
    
    # ----------------------------------------------------------
    # 管线入口
    # ----------------------------------------------------------
    
    def check(self, tool_name: str, tool_input: dict) -> PermissionResult:
        """
        权限检查管线入口。
        
        依次经过三道闸门，任意一道返回非 None 就停止。
        
        Args:
            tool_name: 工具名称（如 "bash", "write_file"）
            tool_input: 工具参数（如 {"command": "ls -la"}）
        
        Returns:
            PermissionResult: 包含决策和原因
        """
        # 闸门 ①：拒绝列表（绝对禁止）
        result = self._check_deny_list(tool_name, tool_input)
        if result:
            return result
        
        # 闸门 ②：规则匹配（可能需要审批）
        result = self._check_rules(tool_name, tool_input)
        if result:
            return result
        
        # 闸门 ③：隐式放行（没命中任何规则）
        return PermissionResult(
            decision=PermissionDecision.ALLOW,
            reason="通过所有权限检查"
        )


# ============================================================
# 第三部分：用户审批交互
# ============================================================

def ask_user_approval(tool_name: str, tool_input: dict, 
                      reason: str) -> bool:
    """
    向用户请求操作确认。
    
    在 CLI 模式下，这是一个阻塞式交互：
      显示操作详情 → 等待用户输入 yes/no → 返回结果
    
    方式：
      - y/yes/回车 → 允许
      - n/no → 拒绝
      - d/detail → 显示完整参数
    """
    # 摘要显示（截断过长参数）
    summary = {k: (str(v)[:80] + "..." if len(str(v)) > 80 else str(v)) 
               for k, v in tool_input.items()}
    
    print(f"\n  ⚠️  需要确认: {reason}")
    print(f"  工具: {tool_name}")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    
    while True:
        choice = input("  允许执行? [y(是)/n(否)/d(详情)] ").strip().lower()
        if choice in ("y", "yes", ""):
            return True
        elif choice in ("n", "no"):
            return False
        elif choice in ("d", "detail"):
            # 显示完整参数
            for k, v in tool_input.items():
                print(f"  {k} (完整): {v}")
        else:
            print("  请输入 y(是) 或 n(否)")
