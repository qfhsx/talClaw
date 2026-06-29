# talClaw

> 学习 Claude Code 架构：从零构建 AI Coding Agent 的 Harness（载具）
>
> 基于 [learn-claude-code](https://github.com/shareAI-lab/learn-claude-code) 的实践工程

---

## 核心理念

**Agency（智能）来自模型训练，而非代码编排。Agent 产品 = 模型 + Harness。**

本项目不教你如何训练模型，而是教你如何为模型构建运行环境——
给模型双手（工具）、眼睛（感知）、记忆（上下文管理）和边界（权限）。

## 学习路径

| 阶段 | 章节 | 主题 | 核心问题 |
|---|---|---|---|
| 1 | s01-s05 | 让 Agent 能动 | 循环、工具、权限、钩子、计划 |
| 2 | s06-s10 | 认知管理系统 | 子代理、技能、压缩、记忆、prompt |
| 3 | s11-s14 | 长期运行 | 错误恢复、任务、后台、cron |
| 4 | s15-s18 | 团队协作 | 消息总线、协议、自主、worktree |
| 5 | s19-s20 | 扩展与归一 | MCP、全部归到一个循环 |

## 工程结构

```
talClaw/
├── talclaw/
│   ├── __init__.py          # 包初始化
│   ├── cli.py               # CLI 入口（s20 综合）
│   ├── config.py            # 配置管理
│   ├── agent/               # Agent 核心
│   │   ├── loop.py          # s01 主循环 + s11 错误恢复
│   │   ├── permissions.py   # s03 权限管线
│   │   ├── hooks.py         # s04 钩子系统
│   │   └── todo.py          # s05 任务计划
│   ├── tools/               # 工具系统
│   │   ├── __init__.py      # s02 工具基类 + 注册表
│   │   ├── command.py       # s01 bash 工具
│   │   ├── file.py          # s02 文件工具
│   │   └── git.py           # Git 工具
│   ├── core/                # 认知系统
│   │   ├── prompt.py        # s10 提示词组装
│   │   ├── memory.py        # s09 记忆系统
│   │   └── context.py       # s08 上下文压缩
│   ├── subagent/            # s06 子代理
│   ├── skills/              # s07 技能加载
│   ├── tasks/               # s12-s14 任务/后台/cron
│   ├── team/                # s15-s18 团队协作
│   └── mcp/                 # s19 MCP 协议
├── tests/                   # 测试
├── pyproject.toml           # 项目配置
└── README.md
```

## 快速开始

### 1. 安装依赖

```bash
cd talClaw
pip install -e .
```

### 2. 配置 API Key

在项目根目录创建 `.env` 文件（或使用 learn-claude-code 的 .env）：

```bash
cp ../.env.example .env   # 如果父目录是 learn-claude-code
```

`.env` 文件内容：

```env
ANTHROPIC_API_KEY=你的API密钥
MODEL_ID=kimi-k2.6
ANTHROPIC_BASE_URL=https://api.moonshot.cn/anthropic
```

### 3. 运行

```bash
# 方式1：--stage N，选择具体阶段
python -m talclaw --stage 1      # s01: 只有 bash（1个工具）
python -m talclaw --stage 5      # s01-s05: + 文件工具、权限、钩子、计划（8个工具）
python -m talclaw --stage 10     # s01-s10: 认知系统完整（11个工具）
python -m talclaw                # 默认 = --stage 20（12个工具全量）

# 方式2：--simple，等同于 --stage 1（向后兼容）
python -m talclaw --simple

# 查看所有阶段
python -m talclaw --list-stages

# 单次模式
python -m talclaw "列出当前目录的文件"

# 显示统计信息
python -m talclaw --stats
```

## 核心设计原则

1. **一个循环走天下**：所有复杂性都在 agent_loop 之外，循环永远不变
2. **层层叠加，不是推倒重来**：每个机制都是独立的一层，叠加而非重写
3. **便宜的先跑，贵的后跑**：压缩、错误恢复都从零成本策略开始
4. **持久化是协作的基础**：Task、Memory、Cron 都依赖文件持久化
5. **隔离是并发的前提**：Subagent 隔离上下文，Worktree 隔离文件
6. **标准协议 > 自定义集成**：MCP 让你不需要为每个外部服务写集成代码

## 许可

MIT
