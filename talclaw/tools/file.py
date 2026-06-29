"""
文件操作工具集 — s02 Tool Use 新增的工具

设计哲学：工具原子化
  read_file / write_file / edit_file / glob 四个工具看似功能重叠，
  但实际上给模型提供了不同粒度的操作能力：
  
    - read_file: 大量读取，理解代码（只读，默认安全）
    - write_file: 全量替换，创建或重写文件（破坏性写）
    - edit_file: 精确修改，最小变更（精准写，最常用）
    - glob: 文件搜索，发现文件（只读，辅助探索）
  
  这种原子化设计让模型可以精确表达意图，
  而不必用笨拙的 sed 命令修改文件（引号转义噩梦）。

Learn from: s02_tool_use — Dispatch Map 模式，加工具只加一行。
"""

from pathlib import Path
from talclaw.tools import BaseTool, ToolResult, registry
from talclaw.config import config


# ============================================================
# 路径安全校验
# ============================================================

def safe_path(filepath: str) -> tuple[bool, Path | str]:
    """
    验证文件路径在工作目录范围内。
    
    安全设计：
      - 解析绝对路径后检查是否以 workspace_dir 开头
      - 拒绝路径遍历攻击（如 ../../../etc/passwd）
      - 拒绝符号链接指向的外部路径
    
    Returns:
        (是否安全, 解析后的 Path 对象或错误信息)
    """
    try:
        resolved = (config.workspace_dir / filepath).resolve()
        if not str(resolved).startswith(str(config.workspace_dir.resolve())):
            return False, f"路径越界: '{filepath}' 指向工作目录外部"
        return True, resolved
    except (ValueError, OSError) as e:
        return False, f"无效路径 '{filepath}': {e}"


# ============================================================
# 读文件工具
# ============================================================

class ReadFileTool(BaseTool):
    """
    读取文件内容。
    
    支持参数：
      - filepath: 文件路径（相对于工作目录）
      - offset: 起始行号（可选，用于读取大文件的部分内容）
      - limit: 读取行数（可选）
    
    设计要点：
      支持 offset/limit 让模型可以分段读取大文件，
      避免一次性读入过长内容撑爆上下文。
      
      CC 的实际实现还有行号显示、语法高亮标记等高级特性。
    """
    
    @property
    def name(self) -> str:
        return "read_file"
    
    @property
    def description(self) -> str:
        return (
            "读取文件内容。用于检查现有代码、理解项目结构。"
            "可以指定 offset/limit 来分段读取大文件。"
            "路径相对于工作目录。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "要读取的文件路径（相对路径）"
                },
                "offset": {
                    "type": "integer",
                    "description": "起始行号（从 1 开始），默认从文件开头"
                },
                "limit": {
                    "type": "integer",
                    "description": "最多读取的行数，默认读取全部"
                },
            },
            "required": ["filepath"],
        }
    
    def execute(self, filepath: str, offset: int = None, 
                limit: int = None, **kwargs) -> ToolResult:
        # 路径安全检查
        is_safe, resolved = safe_path(filepath)
        if not is_safe:
            return ToolResult(content=str(resolved), error=True)
        
        if not resolved.exists():
            return ToolResult(
                content=f"文件不存在: {filepath}",
                error=True,
            )
        if not resolved.is_file():
            return ToolResult(
                content=f"不是文件: {filepath}",
                error=True,
            )
        
        try:
            with open(resolved, "r", encoding="utf-8") as f:
                lines = f.readlines()
            
            total_lines = len(lines)
            
            # 处理 offset 和 limit
            start = (offset - 1) if offset else 0
            start = max(0, min(start, total_lines))
            
            if limit:
                selected = lines[start:start + limit]
            else:
                selected = lines[start:]
            
            # 格式化输出：带行号，方便模型引用具体行
            output_lines = []
            for i, line in enumerate(selected, start=start + 1):
                output_lines.append(f"{i:6d}:{line.rstrip()}")
            
            output = "\n".join(output_lines)
            
            # 添加文件信息头部
            header = f"文件: {filepath} (共 {total_lines} 行"
            if offset or limit:
                header += f", 显示第 {start+1}-{start+len(selected)} 行"
            header += ")"
            
            return ToolResult(
                content=f"{header}\n{'-'*50}\n{output}",
                metadata={
                    "filepath": str(resolved),
                    "total_lines": total_lines,
                    "shown_lines": len(selected),
                },
            )
            
        except UnicodeDecodeError:
            return ToolResult(
                content=f"无法以文本方式读取文件（可能是二进制文件）: {filepath}",
                error=True,
            )
        except Exception as e:
            return ToolResult(
                content=f"读取文件时出错: {type(e).__name__}: {e}",
                error=True,
            )


# ============================================================
# 写文件工具（全量替换）
# ============================================================

class WriteFileTool(BaseTool):
    """
    创建或全量替换文件。
    
    和 edit_file 的区别：
      - write_file: 全量替换，适合创建新文件或完全重写
      - edit_file: 精确替换，适合修改文件的部分内容
    """
    
    @property
    def name(self) -> str:
        return "write_file"
    
    @property
    def description(self) -> str:
        return (
            "创建新文件或全量替换已有文件的内容。"
            "用于创建新代码文件或完全重写。"
            "如果只需修改部分内容，请使用 edit_file。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "文件路径（相对路径）"
                },
                "content": {
                    "type": "string",
                    "description": "要写入的完整内容"
                },
            },
            "required": ["filepath", "content"],
        }
    
    def execute(self, filepath: str, content: str, **kwargs) -> ToolResult:
        is_safe, resolved = safe_path(filepath)
        if not is_safe:
            return ToolResult(content=str(resolved), error=True)
        
        try:
            # 确保父目录存在
            resolved.parent.mkdir(parents=True, exist_ok=True)
            
            was_existing = resolved.exists()
            
            with open(resolved, "w", encoding="utf-8") as f:
                f.write(content)
            
            action = "更新" if was_existing else "创建"
            lines = content.count("\n") + 1
            
            return ToolResult(
                content=f"已{action}文件: {filepath} ({lines} 行, {len(content)} 字符)",
                metadata={
                    "filepath": str(resolved),
                    "action": "updated" if was_existing else "created",
                    "lines": lines,
                    "size": len(content),
                },
            )
            
        except Exception as e:
            return ToolResult(
                content=f"写入文件时出错: {type(e).__name__}: {e}",
                error=True,
            )


# ============================================================
# 编辑文件工具（精确修改）
# ============================================================

class EditFileTool(BaseTool):
    """
    精确替换文件中的内容。
    
    使用 old_str → new_str 的替换模式：
      - 找到文件中的 old_str（必须唯一匹配）
      - 替换为 new_str
      - 如果 old_str 匹配多处→报错，要求更精确
      - 如果 old_str 不匹配→报错
    
    这是 Agent 最常用的代码修改工具。
    相较于 write_file（全量替换），edit_file 更安全：
      - 只改需要改的部分
      - 匹配失败会报错（而非静默写坏文件）
    
    CC 的实际实现还有 diff 预览、替换确认等高级特性。
    """
    
    @property
    def name(self) -> str:
        return "edit_file"
    
    @property
    def description(self) -> str:
        return (
            "精确替换文件中的指定内容。"
            "old_str 必须在文件中唯一匹配一次。"
            "必须保留原内容的精确缩进和格式。"
            "这是一次替换操作——只替换文件中第一次出现的 old_str。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": "要编辑的文件路径（相对路径）"
                },
                "old_str": {
                    "type": "string",
                    "description": "要替换的原内容（必须在文件中唯一匹配）"
                },
                "new_str": {
                    "type": "string",
                    "description": "替换后的新内容"
                },
            },
            "required": ["filepath", "old_str", "new_str"],
        }
    
    def execute(self, filepath: str, old_str: str, 
                new_str: str, **kwargs) -> ToolResult:
        is_safe, resolved = safe_path(filepath)
        if not is_safe:
            return ToolResult(content=str(resolved), error=True)
        
        if not resolved.exists():
            return ToolResult(
                content=f"文件不存在: {filepath}",
                error=True,
            )
        
        try:
            with open(resolved, "r", encoding="utf-8") as f:
                original = f.read()
            
            # 关键安全检查：old_str 必须唯一匹配
            count = original.count(old_str)
            if count == 0:
                return ToolResult(
                    content=f"未找到匹配内容。文件可能已被修改。请用 read_file 确认当前内容后重试。",
                    error=True,
                )
            if count > 1:
                return ToolResult(
                    content=f"匹配到 {count} 处相同内容。old_str 必须唯一，请提供更多上下文使其唯一。",
                    error=True,
                )
            
            # 执行替换
            new_content = original.replace(old_str, new_str, 1)
            
            with open(resolved, "w", encoding="utf-8") as f:
                f.write(new_content)
            
            # 计算变更量
            added = new_content.count("\n") - original.count("\n")
            
            return ToolResult(
                content=f"已编辑文件: {filepath} (行数变化: {added:+d})",
                metadata={
                    "filepath": str(resolved),
                    "lines_changed": added,
                },
            )
            
        except Exception as e:
            return ToolResult(
                content=f"编辑文件时出错: {type(e).__name__}: {e}",
                error=True,
            )


# ============================================================
# 文件搜索工具
# ============================================================

class GlobTool(BaseTool):
    """
    文件搜索工具。
    
    支持通配符模式匹配文件名：
      - "*.py" → 所有 Python 文件
      - "**/*.py" → 递归搜索所有 Python 文件
      - "src/**/*.tsx" → src 目录下所有 TSX 文件
    
    用途：帮助 Agent 理解项目结构，发现相关文件。
    """
    
    @property
    def name(self) -> str:
        return "glob"
    
    @property
    def description(self) -> str:
        return (
            "搜索匹配指定模式的文件。"
            "支持通配符: * 匹配任意字符，** 递归搜索子目录。"
            "例如: '*.py' 搜索 Python 文件，'**/*.py' 递归搜索。"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "pattern": {
                    "type": "string",
                    "description": "文件匹配模式，如 '**/*.py' 或 'src/**/*.tsx'"
                },
                "path": {
                    "type": "string",
                    "description": "搜索起始路径（相对路径），默认为工作目录根"
                },
            },
            "required": ["pattern"],
        }
    
    def execute(self, pattern: str, path: str = ".", **kwargs) -> ToolResult:
        is_safe, resolved = safe_path(path)
        if not is_safe:
            return ToolResult(content=str(resolved), error=True)
        
        if not resolved.exists():
            return ToolResult(
                content=f"目录不存在: {path}",
                error=True,
            )
        
        try:
            matches = list(resolved.glob(pattern))
            
            # 只返回文件，过滤目录
            files = [m for m in matches if m.is_file()]
            
            # 转为相对路径
            rel_files = [str(f.relative_to(config.workspace_dir)) for f in files]
            rel_files.sort()
            
            if not rel_files:
                return ToolResult(
                    content=f"未找到匹配 '{pattern}' 的文件 (搜索路径: {path})",
                )
            
            # 限制返回数量，防止返回过多结果
            max_results = 200
            shown = rel_files[:max_results]
            output = f"找到 {len(rel_files)} 个匹配 '{pattern}' 的文件:\n"
            output += "\n".join(f"  {f}" for f in shown)
            
            if len(rel_files) > max_results:
                output += f"\n...(结果被截断，共 {len(rel_files)} 个匹配)"
            
            return ToolResult(
                content=output,
                metadata={
                    "pattern": pattern,
                    "total_matches": len(rel_files),
                    "shown": len(shown),
                },
            )
            
        except Exception as e:
            return ToolResult(
                content=f"搜索文件时出错: {type(e).__name__}: {e}",
                error=True,
            )


# ============================================================
# 注册所有文件工具
# ============================================================

registry.register(ReadFileTool())
registry.register(WriteFileTool())
registry.register(EditFileTool())
registry.register(GlobTool())
