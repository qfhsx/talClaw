"""
配置管理模块

负责：
  1. 从 .env 文件加载环境变量
  2. 提供统一的配置访问接口
  3. 处理第三方 API 兼容性（如 Kimi/GLM 的 Anthropic 兼容端点）

设计原则：
  - 单一数据源：所有配置从环境变量读取，避免多处硬编码
  - 运行时组装：不在代码里写死配置，让 .env 成为配置的单一入口
"""

import os
from pathlib import Path
from dotenv import load_dotenv


# ============================================================
# 第一部分：环境变量加载
# ============================================================

def _find_env_file() -> Path | None:
    """
    查找 .env 文件，从当前目录向上搜索。
    
    优先级：
      1. 当前工作目录下的 .env
      2. talClaw 包所在目录下的 .env
    
    返回找到的 .env 路径，没找到返回 None。
    """
    # 搜索路径列表（按优先级）
    search_paths = [
        Path.cwd() / ".env",                          # 当前工作目录
        Path(__file__).resolve().parent.parent / ".env",  # talClaw 项目根目录
    ]
    for p in search_paths:
        if p.exists():
            return p
    return None


def _init_config():
    """
    初始化配置：加载 .env 并处理兼容性。
    
    这个函数在模块导入时自动执行一次，确保配置在业务代码运行前就绪。
    """
    env_path = _find_env_file()
    if env_path:
        # override=True: .env 中的值会覆盖已有的同名环境变量
        load_dotenv(dotenv_path=env_path, override=True)
    
    # 兼容性处理：当使用第三方 API 时，清除原生 Anthropic 的认证 token
    # 避免 SDK 发送冲突的认证头
    if os.getenv("ANTHROPIC_BASE_URL"):
        os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)


# 模块导入时自动初始化
_init_config()


# ============================================================
# 第二部分：配置访问接口
# ============================================================

class Config:
    """
    统一配置类，提供类型安全的配置访问。
    
    使用方式：
        from talclaw.config import config
        api_key = config.api_key
        model = config.model_id
    """
    
    @property
    def api_key(self) -> str:
        """API 密钥，必须设置"""
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY 未设置。请在 .env 文件或环境变量中配置。"
            )
        return key
    
    @property
    def model_id(self) -> str:
        """模型 ID，默认使用 claude-sonnet-4-6"""
        return os.getenv("MODEL_ID", "claude-sonnet-4-6")
    
    @property
    def base_url(self) -> str | None:
        """
        API Base URL，可选。
        
        使用 Anthropic 原生 API 时不需要设置。
        使用第三方兼容 API（Kimi/GLM/DeepSeek）时需要设置。
        """
        return os.getenv("ANTHROPIC_BASE_URL") or None
    
    @property
    def max_tokens(self) -> int:
        """LLM 单次响应的最大 token 数，默认 8000"""
        return int(os.getenv("MAX_TOKENS", "8000"))
    
    @property
    def workspace_dir(self) -> Path:
        """当前工作目录，Agent 操作的根目录"""
        return Path(os.getenv("WORKSPACE_DIR", str(Path.cwd())))
    
    @property
    def memory_dir(self) -> Path:
        """记忆存储目录"""
        return self.workspace_dir / ".talclaw" / "memory"
    
    @property
    def tasks_dir(self) -> Path:
        """任务存储目录"""
        return self.workspace_dir / ".talclaw" / "tasks"
    
    @property
    def skills_dir(self) -> Path:
        """技能文件目录"""
        return self.workspace_dir / ".talclaw" / "skills"
    
    @property
    def mailboxes_dir(self) -> Path:
        """团队消息收件箱目录"""
        return self.workspace_dir / ".talclaw" / "mailboxes"
    
    @property
    def is_compatible_api(self) -> bool:
        """是否使用第三方兼容 API（非原生 Anthropic）"""
        return self.base_url is not None
    
    def ensure_dirs(self):
        """确保所有数据目录存在"""
        for d in [self.memory_dir, self.tasks_dir, 
                  self.skills_dir, self.mailboxes_dir]:
            d.mkdir(parents=True, exist_ok=True)


# 全局单例，方便各处引用
config = Config()
