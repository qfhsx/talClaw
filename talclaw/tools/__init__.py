"""
工具系统基础模块 — s02 Tool Use 核心设计

设计哲学（Dispatch Map 模式）：
  添加新工具不需要修改任何分支逻辑，只做两件事：
    1. 在工具描述列表里加一条定义（告诉 LLM 有什么工具）
    2. 在处理器字典里加一个映射（告诉系统怎么执行）
  
  类比：操作系统的 VFS 层、HTTP 框架的路由注册 —— 
  优秀的扩展机制都是"注册，而非修改"。

Learn from: s02_tool_use — 从单工具到多工具，只改一行。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable


# ============================================================
# 第一部分：工具定义
# ============================================================

@dataclass
class ToolResult:
    """
    工具执行结果的标准化数据结构。
    
    设计要点：
      - content: 工具返回给 LLM 的内容（文本描述）
      - error: 执行是否有错误（用于后续错误恢复判断）
      - metadata: 可选的额外信息（如文件路径、行数等）
    """
    content: str
    error: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    """
    工具基类 —— 所有工具的抽象父类。
    
    每个工具需要实现：
      1. name: 工具名称（LLM 调用的标识符）
      2. description: 告诉 LLM 这个工具是干什么的（提示词的一部分）
      3. parameters: JSON Schema 格式的参数定义
      4. execute(): 真正的执行逻辑
    
    关键认知：
      工具的 description 和 parameters 是给 LLM 看的"使用说明书"。
      写得越清晰，LLM 调用越准确。
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称，也作为 LLM 调用的标识符"""
        ...
    
    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述，出现在 system prompt 中，告诉 LLM 何时/如何使用"""
        ...
    
    @property
    @abstractmethod
    def parameters(self) -> dict:
        """
        JSON Schema 格式的参数定义。
        
        示例：
          {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "要执行的 shell 命令"}
            },
            "required": ["command"]
          }
        """
        ...
    
    def to_anthropic_format(self) -> dict:
        """
        将工具转换为 Anthropic Messages API 的标准格式。
        
        Anthropic API 要求的格式：
          {
            "name": "tool_name",
            "description": "...",
            "input_schema": { ... }
          }
        
        这个方法是工具系统和 LLM API 之间的适配层。
        """
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.parameters,
        }
    
    @abstractmethod
    def execute(self, **kwargs) -> ToolResult:
        """
        执行工具逻辑。
        
        Args:
            **kwargs: 从 LLM 的 tool_use 块中解析出的参数
            
        Returns:
            ToolResult: 标准化的执行结果
            
        设计要点：
          所有工具的执行结果都通过 ToolResult 返回，
          保证了工具调度层可以统一处理。
        """
        ...
    
    def is_concurrency_safe(self, other_tools: list[str]) -> bool:
        """
        判断是否可以与其他工具并发执行。
        
        默认：只读工具可以并发，写入工具不行。
        子类可以重写以实现更精细的控制。
        
        Learn from: CC 的 isConcurrencySafe() 设计
        """
        return True  # 默认安全，子类按需覆盖


# ============================================================
# 第二部分：工具注册表（Dispatch Map）
# ============================================================

class ToolRegistry:
    """
    工具注册表 —— 所有工具的统一管理和调度中心。
    
    核心设计模式：Dispatch Map
      - 注册表是一个 {name: tool} 的字典
      - 添加新工具只需 register()，不需要修改调度逻辑
      - LLM 返回的 tool_use block 通过 name 查找对应的 tool 执行
    
    类比：
      像 Flask 的 route 装饰器、Express 的 app.use()
      —— "注册，而非修改" 是优秀框架的通用模式。
    """
    
    def __init__(self):
        self._tools: dict[str, BaseTool] = {}
    
    def register(self, tool: BaseTool):
        """
        注册一个工具。
        
        如果工具名已存在，会覆盖旧的。
        这允许在运行时动态替换工具实现（例如 MCP 工具覆盖内置工具）。
        """
        self._tools[tool.name] = tool
    
    def register_many(self, tools: list[BaseTool]):
        """批量注册工具"""
        for tool in tools:
            self.register(tool)
    
    def get(self, name: str) -> BaseTool | None:
        """按名称获取工具"""
        return self._tools.get(name)
    
    def has(self, name: str) -> bool:
        """检查工具是否存在"""
        return name in self._tools
    
    @property
    def names(self) -> list[str]:
        """获取所有已注册工具的名称列表"""
        return list(self._tools.keys())
    
    def to_anthropic_format(self) -> list[dict]:
        """
        将所有已注册的工具转换为 Anthropic API 格式。
        
        这个列表在每次 LLM 调用时作为 tools 参数传入，
        告诉 LLM "当前有哪些工具可用"。
        
        设计要点：
          工具的注册和转换是分离的 —— 工具内部可以任意复杂，
          但对 LLM 只暴露标准化的接口描述。
        """
        return [tool.to_anthropic_format() for tool in self._tools.values()]
    
    def execute(self, tool_name: str, **kwargs) -> ToolResult:
        """
        按名称调度工具执行。
        
        这是 agent_loop 中工具调用的核心调度点：
          for block in response.content:
              if block.type == "tool_use":
                  result = registry.execute(block.name, **block.input)
        
        错误处理策略：
          工具不存在 → 返回错误信息（不抛异常，让 LLM 知道问题）
          工具执行出错 → 返回错误信息（同样让 LLM 知道并尝试修复）
          
        Learn from: s11 Error Recovery — 错误不是结束，是重试的开始。
        """
        tool = self._tools.get(tool_name)
        if tool is None:
            return ToolResult(
                content=f"错误：未找到工具 '{tool_name}'。可用工具: {', '.join(self.names)}",
                error=True,
            )
        try:
            return tool.execute(**kwargs)
        except Exception as e:
            # 捕获所有异常，不中断 agent_loop
            # 让 LLM 看到错误信息后自行决定如何处理
            return ToolResult(
                content=f"工具 '{tool_name}' 执行出错: {type(e).__name__}: {e}",
                error=True,
            )


# ============================================================
# 第三部分：全局注册表单例
# ============================================================

# 全局工具注册表，整个 Agent 生命周期中共享
# 各模块通过 import 此实例来注册自己的工具
registry = ToolRegistry()

# ============================================================
# 按阶段导入工具
# 
# 基础工具不再自动导入，而是由 create_agent_by_stage() 按阶段导入。
# 这样 --stage 1 只有 bash，--stage 2 才加上文件工具。
# 
# 如果需要"全量模式"（旧行为），调用：
#   from talclaw.tools import command, file, git
# ============================================================
#
# 阶段对应：
#   s01 (stage 1):  from talclaw.tools import command     # bash
#   s02 (stage 2):  from talclaw.tools import file         # + 文件工具
#   s02+:           from talclaw.tools import git           # + git 工具
# ============================================================
