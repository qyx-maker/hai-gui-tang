"""运行时配置。

密钥只有两个来源，且都在本机：

1. 环境变量 `HAIGUITANG_API_KEY`（容器 / CI / 临时覆盖用）
2. 项目根目录的 `.env`（日常用，已在 .gitignore 里）

不读取项目之外的任何文件。密钥不进代码、不进日志、不进接口返回、不进任何文档。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = Path(os.environ.get("HAIGUITANG_ENV_FILE") or (ROOT / ".env"))

_cached: dict[str, str] | None = None
_cached_mtime: float | None = None


def _read_env_file() -> dict[str, str]:
    """极简 .env 解析：KEY=VALUE，支持 # 注释和引号。不执行、不展开、不外传。

    按 mtime 失效缓存，改了 .env 不用重启进程。
    """
    global _cached, _cached_mtime
    try:
        mtime = ENV_PATH.stat().st_mtime
    except OSError:
        mtime = None

    if _cached is not None and mtime == _cached_mtime:
        return _cached

    data: dict[str, str] = {}
    if mtime is not None:
        try:
            for raw in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[len("export "):]
                k, _, v = line.partition("=")
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k:
                    data[k] = v
        except OSError:
            pass
    _cached = data
    _cached_mtime = mtime
    return data


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name) or _read_env_file().get(name) or default


def get_api_key() -> str | None:
    """按优先级取 key。返回 None 表示没配置。"""
    for name in ("HAIGUITANG_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        if os.environ.get(name):
            return os.environ[name]
    env = _read_env_file()
    for name in ("HAIGUITANG_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        if env.get(name):
            return env[name]
    return None


def key_source() -> str:
    """只说来源，不暴露路径和值（路径里带用户名也算泄露）。"""
    for name in ("HAIGUITANG_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        if os.environ.get(name):
            return f"env:{name}"
    env = _read_env_file()
    for name in ("HAIGUITANG_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY"):
        if env.get(name):
            return f"dotenv:{name}"
    return "missing"


BASE_URL = _get("HAIGUITANG_BASE_URL", "https://api.deepseek.com")
MODEL = _get("HAIGUITANG_MODEL", "deepseek-chat")
TEMPERATURE = float(_get("HAIGUITANG_TEMPERATURE", "0.35"))
TIMEOUT = float(_get("HAIGUITANG_TIMEOUT", "60"))

# 初始管理员：账号可配；密码留空则首次启动自动生成（打印到日志 + 写入 data/，不上网页）
ADMIN_USER = _get("HAIGUITANG_ADMIN_USER", "admin").strip() or "admin"
ADMIN_PASSWORD = _get("HAIGUITANG_ADMIN_PASSWORD", "").strip()
# 关掉自助注册（账号只能由管理员开）时设成 0
ALLOW_REGISTER = _get("HAIGUITANG_ALLOW_REGISTER", "1").lower() not in ("0", "false", "no", "off")

# 数据库连接串：留空 = sqlite:///data/app.db
DATABASE_URL = _get("HAIGUITANG_DATABASE_URL", "").strip()

# 主持人返回格式错误时的最大重试次数
MAX_RETRY = 2


def status() -> dict:
    return {
        "llm_ready": bool(get_api_key()),
        "model": MODEL,
        "base_url": BASE_URL,
        "key_source": key_source(),
        "register_open": ALLOW_REGISTER,
        "admin_configured": bool(ADMIN_USER),
    }
