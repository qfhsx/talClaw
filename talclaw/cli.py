"""
CLI 入口 — s20 Comprehensive Agent

这是整个工程的"全部归一"——所有 19 章的机制合成为一个可用的 Agent。

核心理念（全书最重要的结论）：
  "机制很多，循环一个"
  
  从 s01 到 s20，agent_loop 的核心逻辑始终没有变过。
  变的永远是循环周围的东西——更多工具、更智能的压缩、
  更持久的记忆、更灵活的 prompt、更可靠的错误恢复、
  更强大的团队协作。

各组件在循环中的挂载位置：

  用户输入前后   → UserPromptSubmit hooks
  LLM 调用前     → cron注入、background通知、compaction、
                   memory/skills组装system prompt
  LLM 调用中     → error recovery（重试、降级、续写）
  工具执行前     → PreToolUse hooks + permission检查
  工具分发       → assemble_tool_pool（内置 + MCP）
  工具执行中     → background dispatch（慢命令后台线程）
  工具执行后     → PostToolUse hooks
  循环停止时     → Stop hooks

使用方式：
  python -m talclaw                     # 交互模式（默认 s20 全部）
  python -m talclaw "你好"              # 单次模式
  python -m talclaw --stage 1           # s01 简化模式（只有 bash）
  python -m talclaw --stage 5           # s01-s05（bash + 文件 + 权限 + 钩子 + 计划）
  python -m talclaw --stage 10          # s01-s10（认知系统完整）
  python -m talclaw --list-stages       # 列出所有阶段

Learn from: s20_comprehensive — 全部归到一个循环
"""

import sys
import os
import argparse
from pathlib import Path

# 启用行编辑支持（Backspace/Delete/Ctrl-A/Ctrl-E 等）
# macOS 上 Python 默认用 libedit，需要显式加载 readline 兼容层
try:
    import readline
except ImportError:
    try:
        import gnureadline as readline
    except ImportError:
        pass

from talclaw.config import config
from talclaw.tools import registry as tool_registry
from talclaw.agent.loop import AgentLoop
from talclaw.agent.hooks import HookManager, HookEvent, HookContext, create_logging_hook
from talclaw.agent.permissions import PermissionGate
# 注意：以下模块在 create_comprehensive_agent() 中按需导入，
# 因为导入它们会触发工具注册（副作用）。简化模式不需要这些工具。


# ============================================================
# 第一部分：Agent 组装工厂（按阶段渐进）
# ============================================================

# 阶段描述表：每个阶段的名称、新增能力和描述
STAGE_INFO = {
    1:  ("s01", "Agent 循环 + bash 工具", "最简 Agent，只有一个 LLM→工具→回传的循环"),
    2:  ("s02", "+ 文件工具", "read_file, write_file, edit_file, glob — Agent 能操作文件了"),
    3:  ("s03", "+ 权限闸门", "三道闸门（拒绝→规则→审批），Agent 不会越权操作"),
    4:  ("s04", "+ 钩子系统", "生命周期钩子：PreToolUse/PostToolUse/Stop，日志和监控"),
    5:  ("s05", "+ 计划系统", "TodoWrite 元工具 + Nag Reminder，Agent 能规划任务"),
    6:  ("s06", "+ 子代理", "task 工具，启动独立子代理执行搜索/分析任务"),
    7:  ("s07", "+ 技能加载", "load_skill 工具，按需加载领域知识"),
    8:  ("s08", "+ 上下文压缩", "compact 工具 + L1-L4 分层压缩，解决窗口溢出"),
    9:  ("s09", "+ 记忆系统", "对话记忆提取/检索/整理，跨会话持久化"),
    10: ("s10", "+ 动态提示词", "Section 组装 System Prompt，memory/技能/计划动态注入"),
    11: ("s11", "+ 错误恢复", "指数退避重试 + 续写 + 模型降级，Agent 更稳健"),
    12: ("s12", "+ 任务系统", "异步任务管理器，支持后台执行和状态追踪"),
    13: ("s13", "+ 后台任务", "长时间命令自动切后台，Agent 不阻塞"),
    14: ("s14", "+ 定时任务", "cron 调度器，定时触发任务"),
    15: ("s15", "+ 团队协作", "消息总线 + 多 Agent 通信"),
    16: ("s16", "+ 团队协议", "结构化团队通信协议"),
    17: ("s17", "+ 自主 Agent", "Agent 自主决策和长期运行"),
    18: ("s18", "+ Worktree 隔离", "Git worktree 隔离，并行任务不冲突"),
    19: ("s19", "+ MCP 协议", "外部工具标准化，connect_mcp 注册远端工具"),
    20: ("s20", "全部归一", "所有机制合体，机制很多循环一个"),
}


def create_agent_by_stage(stage: int = 20) -> AgentLoop:
    """
    按阶段渐进式创建 Agent。
    
    每个阶段在上一阶段的基础上添加新的机制。
    从 s01（只有 bash）到 s20（全部机制），逐层叠加。
    
    设计原则：
      - 每个阶段都是自洽的、可运行的
      - 导入都是延迟的，只在需要时才触发副作用（工具注册）
      - 非常适合学习：从阶段 N 开始，感受 N+1 增加了什么
    """
    if stage < 1 or stage > 20:
        raise ValueError(f"阶段必须在 1-20 之间，收到: {stage}")
    
    config.ensure_dirs()
    
    # ---- 阶段变量（逐步填充）----
    permission_gate = None
    hooks = HookManager()
    system_prompt = ""
    todo_manager = None
    
    # ============================================================
    # 基础工具：按阶段导入（这是阶段隔离的关键）
    # 每个 import 触发模块级 registry.register() 调用
    # ============================================================
    
    # s01 (stage >= 1): bash — 最基础的工具，所有阶段都有
    from talclaw.tools import command  # noqa: F401 — 注册 bash
    
    # s02 (stage >= 2): 文件工具 + Git 工具
    #   有了文件工具，Agent 才能读取和修改代码文件
    if stage >= 2:
        from talclaw.tools import file  # noqa: F401 — read_file, write_file, edit_file, glob
        from talclaw.tools import git   # noqa: F401 — git_status, git_diff
    
    # ============================================================
    # s10: 动态 System Prompt（阶段 >= 10 时使用）
    # ============================================================
    if stage >= 10:
        from talclaw.core.prompt import prompt_builder
    
    # ============================================================
    # s09: 记忆系统
    # ============================================================
    if stage >= 9:
        from talclaw.core.memory import memory_manager
    
    # ============================================================
    # s07: 技能加载
    # ============================================================
    if stage >= 7:
        from talclaw.skills import skill_loader  # noqa: F401
        # 导入 skills 模块时，模块级代码会自动注册 LoadSkillTool
        # 无需手动调用 register()
    
    # ============================================================
    # s06: 子代理
    # ============================================================
    if stage >= 6:
        from talclaw.subagent import subagent_runner
        # 导入时会自动注册 task 工具
    
    # ============================================================
    # s05: 计划系统（TodoWrite）
    # ============================================================
    if stage >= 5:
        from talclaw.agent.todo import TodoManager, create_todo_write_tool
        todo_manager = TodoManager()
        todo_tool = create_todo_write_tool(todo_manager)
        tool_registry.register(todo_tool)
    
    # ============================================================
    # s08: 上下文压缩
    # ============================================================
    if stage >= 8:
        from talclaw.core.context import compactor
        # 导入时会自动注册 compact 工具
    
    # ============================================================
    # s12-s14: 任务系统（后台 + cron）
    # ============================================================
    if stage >= 12:
        from talclaw.tasks import task_manager
    
    # ============================================================
    # s15-s18: 团队协作
    # ============================================================
    if stage >= 15:
        from talclaw.team import message_bus, protocol_manager, worktree_manager  # noqa: F401
    
    # ============================================================
    # s19: MCP 协议
    # ============================================================
    if stage >= 19:
        from talclaw.mcp import mcp_client
        # 导入时会自动注册 connect_mcp 工具
    
    # ============================================================
    # s03: 权限闸门
    # ============================================================
    if stage >= 3:
        permission_gate = PermissionGate(str(config.workspace_dir))
        # 将权限管线注入子 Agent（如果已导入）
        if stage >= 6:
            from talclaw.subagent import subagent_runner
            subagent_runner.permission_gate = permission_gate
    
    # ============================================================
    # s04: 钩子系统配置
    # ============================================================
    if stage >= 4:
        # 注册日志钩子（PostToolUse）
        hooks.on(HookEvent.PostToolUse, create_logging_hook(), priority=200)
    
    # s09: Stop 钩子（提取记忆）
    if stage >= 9:
        def on_stop(ctx: HookContext) -> HookContext | None:
            """循环停止时提取记忆"""
            if ctx.messages:
                print("  🧠 提取记忆...", end="", flush=True)
                extracted = memory_manager.extract_from_conversation(ctx.messages)
                if extracted:
                    print(f" 保存 {len(extracted)} 条", flush=True)
                else:
                    print(" 无新信息", flush=True)
            return None
        hooks.on(HookEvent.Stop, on_stop, priority=100)
    
    # ============================================================
    # s10: 组装 System Prompt
    # ============================================================
    if stage >= 10:
        builder = prompt_builder
        if stage >= 9:
            builder = builder.with_memory(memory_manager)
        if stage >= 7:
            builder = builder.with_skills(skill_loader)
        if stage >= 5:
            builder = builder.with_todo(todo_manager)
        system_prompt = builder.build()
    elif stage >= 1:
        # s01-s09: 简单 prompt
        workspace = str(config.workspace_dir)
        tool_list = ", ".join(sorted(tool_registry.names))
        system_prompt = (
            f"You are a coding agent working in: {workspace}\n"
            f"Available tools: {tool_list}\n"
            f"Use tools to solve tasks. Act, don't explain unless asked."
        )
    
    # ============================================================
    # 组装 Agent
    # ============================================================
    agent = AgentLoop(
        system_prompt=system_prompt,
        hook_manager=hooks if stage >= 4 else None,
        permission_gate=permission_gate,
        todo_manager=todo_manager,
    )
    
    # s09: 注入 LLM 客户端到记忆管理器，启用智能记忆提取
    if stage >= 9:
        from talclaw.core.memory import memory_manager
        memory_manager.set_client(agent.client)
    
    return agent


def create_comprehensive_agent() -> AgentLoop:
    """创建完整 Agent（s20），等同于 create_agent_by_stage(20)。"""
    return create_agent_by_stage(20)


def create_simple_agent() -> AgentLoop:
    """创建最简 Agent（s01），等同于 create_agent_by_stage(1)。"""
    return create_agent_by_stage(1)


# ============================================================
# 第二部分：交互式 REPL
# ============================================================

def interactive_mode(agent: AgentLoop, show_stats: bool = False, stage: int = 20):
    """
    交互式 Agent 对话模式。
    
    功能：
      - 持续等待用户输入
      - 每次输入后运行 Agent 循环
      - 支持特殊命令：q(退出)、stats(统计)、reset(重置)
      - 支持多行输入（以 \ 结尾续行）
    
    终端体验：
      - 蓝色提示符 talClaw >>
      - 实时显示 Agent 的工具调用过程（通过钩子）
      - 每轮结束后显示统计信息（可选）
    """
    stage_label, stage_name, stage_desc = STAGE_INFO.get(stage, ("?", "?", "?"))
    print("=" * 60)
    print(f"  talClaw — {stage_label} {stage_name}")
    print(f"  {stage_desc}")
    print(f"  模型: {config.model_id}")
    print(f"  工作目录: {config.workspace_dir}")
    print(f"  可用工具: {len(tool_registry.names)} 个 ({', '.join(sorted(tool_registry.names))})")
    print("=" * 60)
    print("  输入问题，回车发送。特殊命令：")
    print("    q, exit   — 退出")
    print("    stats     — 显示运行统计")
    print("    reset     — 重置会话")
    print("    tools     — 列出可用工具")
    print("=" * 60)
    
    while True:
        try:
            # 读取用户输入
            query = input("\ntalClaw >> ").strip()
            
            # 处理特殊命令
            if query.lower() in ("q", "exit", ""):
                print("再见！")
                break
            
            if query.lower() == "stats":
                stats = agent.get_stats()
                print(f"\n运行统计:")
                print(f"  LLM 调用: {stats['llm_calls']} 次")
                print(f"  工具调用: {stats['tool_calls']} 次")
                print(f"  Token 消耗: ~{stats['tokens_used']}")
                print(f"  对话轮数: {stats['rounds']}")
                print(f"  错误恢复: {stats['errors_recovered']} 次")
                print(f"  权限询问: {stats['permissions_asked']} 次")
                print(f"  权限拒绝: {stats['permissions_denied']} 次")
                continue
            
            if query.lower() == "reset":
                agent.reset()
                print("会话已重置。")
                continue
            
            if query.lower() == "tools":
                print(f"\n可用工具 ({len(tool_registry.names)}):")
                for name in sorted(tool_registry.names):
                    tool = tool_registry.get(name)
                    desc = (tool.description[:80] + "...") if tool and len(tool.description) > 80 else (tool.description if tool else "")
                    print(f"  {name}: {desc}")
                continue
            
            # 运行 Agent
            print()  # 空行分隔
            response = agent.run(query)
            
            if response:
                print(f"\n{response}")
            
            if show_stats:
                stats = agent.get_stats()
                print(f"\n[LLM调用: {stats['llm_calls']}, 工具: {stats['tool_calls']}, 轮数: {stats['rounds']}]")
                
        except KeyboardInterrupt:
            print("\n\n再见！")
            break
        except Exception as e:
            print(f"\n[错误] {type(e).__name__}: {e}")
            # 不打印完整 traceback，避免泄露 API 密钥等敏感信息
            # 如需调试，设置环境变量 TALCLAW_DEBUG=1
            if os.getenv("TALCLAW_DEBUG"):
                import traceback
                traceback.print_exc()


def single_shot_mode(agent: AgentLoop, query: str):
    """
    单次问答模式。
    
    用法：python -m talclaw "你的问题"
    
    适合：
      - 脚本集成
      - 批量处理
      - CI/CD pipeline
    """
    print(f"talClaw > {query}")
    response = agent.run(query)
    if response:
        print(response)


# ============================================================
# 第三部分：命令行参数解析
# ============================================================

def main():
    """
    主入口点。
    
    支持三种模式：
      1. 交互模式（默认）：python -m talclaw
      2. 单次模式：python -m talclaw "你好"
      3. 按阶段运行：python -m talclaw --stage N
    """
    parser = argparse.ArgumentParser(
        description="talClaw — AI Coding Agent (基于 learn-claude-code 实践)",
    )
    parser.add_argument(
        "query", nargs="?",
        help="要处理的问题（不提供则进入交互模式）",
    )
    parser.add_argument(
        "--stage", type=int, default=20, metavar="N",
        help="选择阶段 1-20（默认 20 = 全部）。例: --stage 1 只带 bash, --stage 5 加上计划系统",
    )
    parser.add_argument(
        "--simple", action="store_true",
        help="简化模式：等同于 --stage 1（只用 bash 工具）",
    )
    parser.add_argument(
        "--list-stages", action="store_true",
        help="列出所有阶段及其能力",
    )
    parser.add_argument(
        "--stats", action="store_true",
        help="在交互模式中显示统计信息",
    )
    parser.add_argument(
        "--no-permissions", action="store_true",
        help="禁用权限检查（不推荐）",
    )
    
    args = parser.parse_args()
    
    # --list-stages：打印阶段表并退出
    if args.list_stages:
        print("=" * 60)
        print("  talClaw 阶段表（s01 → s20 渐进叠加）")
        print("=" * 60)
        for s in range(1, 21):
            label, name, desc = STAGE_INFO[s]
            print(f"  --stage {s:2d}  |  {label} {name}")
            print(f"           |  {desc}")
            print()
        print("用法示例:")
        print("  python -m talclaw --stage 1      # 最简 Agent")
        print("  python -m talclaw --stage 5      # + 计划系统")
        print("  python -m talclaw --stage 10     # 认知系统完整")
        print("  python -m talclaw                # = --stage 20（全部）")
        return
    
    # 确定阶段：--simple 等同于 --stage 1
    stage = 1 if args.simple else args.stage
    if stage < 1 or stage > 20:
        print(f"错误: 阶段必须在 1-20 之间，收到: {stage}")
        sys.exit(1)
    
    # 创建 Agent
    agent = create_agent_by_stage(stage)
    
    if args.no_permissions:
        agent.permissions = None
    
    # 运行
    if args.query:
        single_shot_mode(agent, args.query)
    else:
        interactive_mode(agent, show_stats=args.stats, stage=stage)


if __name__ == "__main__":
    main()
