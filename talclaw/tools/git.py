"""
Git 工具集 — 辅助 Agent 进行版本控制操作

设计考量：
  Git 操作是 Agent 工作流中重要但危险的部分。
  Agent 应该能够提交、查看状态、创建分支，
  但某些操作（如 force push）需要额外的权限控制。

Learn from: s03 Permission — 先划边界，再给自由。
"""

import subprocess
from talclaw.tools import BaseTool, ToolResult, registry
from talclaw.config import config


class GitStatusTool(BaseTool):
    """查看 Git 仓库状态"""
    
    @property
    def name(self) -> str:
        return "git_status"
    
    @property
    def description(self) -> str:
        return "查看 Git 工作目录状态（git status 的简短输出）"
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {},
            "required": [],
        }
    
    def execute(self, **kwargs) -> ToolResult:
        try:
            result = subprocess.run(
                ["git", "status", "--short"],
                capture_output=True, text=True, timeout=30,
                cwd=str(config.workspace_dir),
            )
            output = result.stdout.strip() or "工作目录干净，没有变更"
            return ToolResult(content=output)
        except Exception as e:
            return ToolResult(content=f"Git 状态查询失败: {e}", error=True)


class GitDiffTool(BaseTool):
    """查看 Git 差异"""
    
    @property
    def name(self) -> str:
        return "git_diff"
    
    @property
    def description(self) -> str:
        return "查看 Git 工作目录中的未暂存变更（git diff）"
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "staged": {
                    "type": "boolean",
                    "description": "是否查看已暂存的变更（--staged），默认查看未暂存变更",
                    "default": False,
                },
            },
            "required": [],
        }
    
    def execute(self, staged: bool = False, **kwargs) -> ToolResult:
        try:
            cmd = ["git", "diff"]
            if staged:
                cmd.append("--staged")
            
            result = subprocess.run(
                cmd,
                capture_output=True, text=True, timeout=30,
                cwd=str(config.workspace_dir),
            )
            output = result.stdout.strip() or "没有差异"
            
            # 截断过长的 diff
            if len(output) > 10000:
                output = output[:10000] + "\n...(diff 被截断)"
            
            return ToolResult(content=output)
        except Exception as e:
            return ToolResult(content=f"Git diff 失败: {e}", error=True)


# 注册 Git 工具
registry.register(GitStatusTool())
registry.register(GitDiffTool())
