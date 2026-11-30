"""提交前检查：确认项目里没有混进密钥或本机绝对路径。

    python3 tools/check_secrets.py

退出码 0 = 干净，1 = 有问题。
不打印命中的片段，只报文件和行号（打印片段本身也会泄露）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "__pycache__", "data", ".venv", "venv", "node_modules"}
SKIP_FILES = {".env"}

TEXT_SUFFIX = {
    ".py", ".js", ".mjs", ".md", ".html", ".css", ".sh", ".txt",
    ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini",
}
# .env.example 这类：无后缀或带前缀点
TEXT_NAMES = {".env.example", ".gitignore", "Dockerfile"}

# 文档里允许出现的占位符
ALLOWED = {"sk-your-key-here"}

PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9_\-]{16,}"), "疑似 API key"),
    # 用字符类拆开，避免正则字面量把自己也匹配了
    (re.compile(r"/User[s]/[^/\s\"']+/"), "本机绝对路径（含用户名）"),
    (re.compile(r"/hom[e]/[^/\s\"']+/"), "本机绝对路径（含用户名）"),
    (re.compile(r"[A-Za-z]:\\\\User[s]\\\\"), "本机绝对路径（含用户名）"),
]


def is_text_target(p: Path) -> bool:
    if p.name in TEXT_NAMES:
        return True
    return p.suffix.lower() in TEXT_SUFFIX


def main() -> int:
    hits: list[str] = []
    scanned = 0

    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if SKIP_DIRS & set(rel.parts):
            continue
        if p.name in SKIP_FILES:
            continue
        if not is_text_target(p):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned += 1
        for lineno, line in enumerate(text.splitlines(), 1):
            for rx, label in PATTERNS:
                m = rx.search(line)
                if not m:
                    continue
                if m.group(0) in ALLOWED:
                    continue
                hits.append(f"{rel}:{lineno}  {label}  [已打码]")

    if hits:
        print("发现可疑内容（片段不打印，自行去对应行确认）：")
        for h in hits:
            print("  " + h)
        print("\n提交前请清理：密钥只放 .env，路径用相对路径或 ~。")
        return 1

    print(f"✓ 干净：扫描 {scanned} 个文本文件，未发现密钥或本机路径")
    return 0


if __name__ == "__main__":
    sys.exit(main())
