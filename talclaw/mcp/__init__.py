"""
MCP（Model Context Protocol）客户端 — s19

核心问题：
  Jira API、部署系统、Notion 知识库……外部服务想接入 Agent，
  但不想为每个服务重写工具代码。
  需要一种标准化的外接方式。

解决方案：
  MCP 统一了外部工具的发现和调用：
    Agent 端 MCPClient → 连接 server → 发现工具 (tools/list)
    → 调用工具 (tools/call) → 结果返回

命名空间设计：
  mcp__{server}__{tool}
  
  三段式命名避免了工具名冲突（两个 server 都提供 "search" 工具），
  还能让 Agent 和用户识别工具的来源。
  
  这和编程语言里的 package.module.function 是一样的设计。

MCP 的边界和局限：
  MCP 统一了工具接入，但没有解决权限问题。
  MCP 工具和内置工具共用同一个工具池，
  但 MCP 工具的权限模型完全由外部 server 决定。
  这产生了一个信任问题：Agent 可以调用任何已注册的 MCP 工具，
  而 Harness 层无法在调用前验证操作是否安全。

Learn from: s19_mcp_plugin
"""

import json
import subprocess
import threading
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from talclaw.tools import BaseTool, ToolResult, registry as tool_registry
from talclaw.config import config


# ============================================================
# 第一部分：MCP Server 连接
# ============================================================

@dataclass
class MCPServer:
    """
    MCP Server 连接信息。
    
    支持两种连接方式：
      1. HTTP: 远程服务（url 指定）
      2. stdio: 本地进程（command + args 指定）
    """
    name: str                                   # Server 名称
    url: str = ""                               # HTTP 端点
    command: str = ""                           # stdio 模式：可执行文件路径
    args: list[str] = field(default_factory=list)  # stdio 模式：参数
    connected: bool = False
    tools: list[dict] = field(default_factory=list)  # 已发现的工具列表


class MCPClient:
    """
    MCP 客户端 — 管理到多个 MCP Server 的连接。
    
    核心流程：
      1. 连接 server → 调用 tools/list 发现工具
      2. 将工具注册到全局 ToolRegistry（加 mcp__ 前缀）
      3. Agent 调用工具时 → MCPClient 转发到 server 的 tools/call
    
    设计要点：
      - 每个 MCP Server 的工具自动加上命名空间
      - 支持热连接（运行时添加/断开 server）
      - 工具调用失败时给出清晰的错误信息
    """
    
    def __init__(self):
        self.servers: dict[str, MCPServer] = {}
    
    def connect_http(self, name: str, url: str) -> bool:
        """
        通过 HTTP 连接远程 MCP Server。
        
        HTTP 模式适用于远程服务（如公司的 Jira Server MCP 适配器）。
        
        注意：当前实现是简化的存根（stub），
        真实的 MCP 协议使用 JSON-RPC over HTTP/SSE。
        进阶方案：使用官方 mcp SDK。
        """
        server = MCPServer(name=name, url=url, connected=True)
        
        # 模拟 tools/list 调用
        # 真实实现应该：HTTP POST {url}/tools/list → 解析返回的工具列表
        server.tools = self._discover_tools_http(server)
        
        self.servers[name] = server
        self._register_mcp_tools(server)
        return True
    
    def connect_stdio(self, name: str, command: str, args: list[str] = None) -> bool:
        """
        通过 stdio 连接本地 MCP Server。
        
        stdio 模式适用于本地工具（如文件系统浏览器、数据库客户端）。
        MCP Server 作为子进程运行，通过 stdin/stdout 通信。
        """
        server = MCPServer(
            name=name, command=command,
            args=args or [], connected=True,
        )
        self.servers[name] = server
        return True
    
    def _discover_tools_http(self, server: MCPServer) -> list[dict]:
        """
        从 HTTP MCP Server 发现工具列表。
        
        存根实现：返回空列表。
        真实实现：HTTP POST {url}/tools/list → 解析 JSON → 返回工具列表。
        """
        # 存根：返回一个示例工具
        # 实际应按 MCP 协议调用 tools/list
        return []
    
    def _register_mcp_tools(self, server: MCPServer):
        """
        将 MCP Server 的工具注册到全局 ToolRegistry。
        
        命名规则：mcp__{server_name}__{tool_name}
        
        例如：
          Jira Server 的 create_issue 工具 → mcp__jira__create_issue
          
        这个命名空间设计确保：
          - 不同 server 的同名工具不会冲突
          - Agent 可以识别工具来源
          - 便于权限管理（mcp__jira__delete 需要审批）
        """
        for tool_def in server.tools:
            tool_name = f"mcp__{server.name}__{tool_def.get('name', 'unknown')}"
            
            # 创建代理工具
            proxy_tool = self._create_proxy_tool(
                tool_name=tool_name,
                server_name=server.name,
                original_name=tool_def.get('name', ''),
                description=tool_def.get('description', f'MCP tool from {server.name}'),
                parameters=tool_def.get('input_schema', tool_def.get('parameters', {})),
            )
            tool_registry.register(proxy_tool)
    
    def _create_proxy_tool(self, tool_name: str, server_name: str,
                           original_name: str, description: str,
                           parameters: dict) -> BaseTool:
        """
        创建 MCP 工具的代理工具。
        
        代理工具不实现真正的逻辑，而是将调用转发给 MCP Server。
        这让 MCP 工具对 Agent 来说和内建工具没有区别。
        """
        client = self
        
        class MCPProxyTool(BaseTool):
            @property
            def name(self) -> str:
                return tool_name
            
            @property
            def description(self) -> str:
                return f"[MCP:{server_name}] {description}"
            
            @property
            def parameters(self) -> dict:
                return parameters
            
            def execute(self, **kwargs) -> ToolResult:
                try:
                    result = client._call_tool(server_name, original_name, kwargs)
                    return ToolResult(content=result)
                except Exception as e:
                    return ToolResult(
                        content=f"MCP工具 {server_name}/{original_name} 调用失败: {e}",
                        error=True,
                    )
        
        return MCPProxyTool()
    
    def _call_tool(self, server_name: str, tool_name: str, 
                   arguments: dict) -> str:
        """
        调用 MCP Server 的工具。
        
        HTTP 模式：POST {url}/tools/call {name, arguments}
        stdio 模式：通过 stdin 发送请求，stdout 读取响应
        
        存根实现：返回模拟结果。
        真实实现：通过 MCP 协议 JSON-RPC 调用 tools/call。
        """
        server = self.servers.get(server_name)
        if not server:
            return f"错误: MCP Server '{server_name}' 未连接"
        
        if not server.connected:
            return f"错误: MCP Server '{server_name}' 已断开"
        
        # 存根：返回模拟结果
        return (
            f"[MCP:{server_name}] {tool_name} 调用成功 (存根响应)\n"
            f"参数: {json.dumps(arguments, ensure_ascii=False)[:200]}"
        )
    
    def list_servers(self) -> list[str]:
        """列出已连接的 MCP Server"""
        return list(self.servers.keys())
    
    def list_tools(self) -> dict[str, list[str]]:
        """列出所有 MCP Server 提供的工具"""
        result = {}
        for name, server in self.servers.items():
            tool_names = [t.get('name', '') for t in server.tools]
            result[name] = tool_names
        return result


# ============================================================
# 第二部分：connect_mcp 工具（Agent 用来连接 MCP Server）
# ============================================================

class ConnectMCPTool(BaseTool):
    """
    MCP 连接工具 — Agent 用来连接外部 MCP Server。
    
    这个工具让 Agent 可以动态发现和接入外部服务，
    而无需重启或修改代码。
    
    使用方式：
      connect_mcp("jira", url="https://jira-mcp.example.com")
      → Agent 之后可以使用 mcp__jira__create_issue 等工具
    """
    
    def __init__(self, mcp_client: MCPClient):
        self._client = mcp_client
    
    @property
    def name(self) -> str:
        return "connect_mcp"
    
    @property
    def description(self) -> str:
        return (
            "连接到 MCP Server 以获取额外的工具。"
            "MCP Server 可以提供对外部服务的访问（如 Jira、数据库等）。"
            "连接后，对应的工具会以 mcp__server__tool 的格式可用。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "MCP Server 的名称标识"
                },
                "url": {
                    "type": "string",
                    "description": "MCP Server 的 HTTP 端点 URL"
                },
            },
            "required": ["name", "url"],
        }
    
    def execute(self, name: str = "", url: str = "", **kwargs) -> ToolResult:
        if not name or not url:
            return ToolResult(content="需要提供 name 和 url 参数", error=True)
        
        ok = self._client.connect_http(name, url)
        if ok:
            return ToolResult(
                content=f"已连接到 MCP Server: {name} ({url})",
                metadata={"server": name},
            )
        return ToolResult(content=f"连接 MCP Server 失败: {name}", error=True)


# ============================================================
# 全局 MCP 客户端
# ============================================================

mcp_client = MCPClient()

# 注册 connect_mcp 工具
tool_registry.register(ConnectMCPTool(mcp_client))
