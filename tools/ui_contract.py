#!/usr/bin/env python3
"""前后端协议漂移检查。

这个脚本只做静态比对：
  - 前端发出的 WS 消息，后端是否都认识
  - 后端接受的动作，前端有没有入口
  - 服务端广播的事件，前端有没有处理
  - 前端调的 /api/*，后端有没有对应路由

它不是协议定义，只负责把「代码已经不一致」这件事变可见。
退出码 1 仅表示前端发了后端不认识的消息（真错）；其余都是提示。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TS = ROOT / "frontend" / "src"
KIND_LITERAL = re.compile(r"""type:\s*['"]([a-z][a-z0-9_]*)['"]""")
# 明确不接的动作：不算漂移，但日志里要看得见。
EXPECTED_UNUSED = {
    "remove_guest": "不做移除访客，访客自行离开或到期",
    "resync": "重连走 enter",
    "reveal": "give_up 的兼容别名",
}


def backend_kinds(module="app.py") -> set[str]:
    tree = ast.parse((ROOT / "server" / module).read_text(encoding="utf-8"))
    kinds: set[str] = set()
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "kind"):
            continue
        for op, comp in zip(node.ops, node.comparators):
            if isinstance(op, ast.Eq) and isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                kinds.add(comp.value)
            elif isinstance(op, ast.In) and isinstance(comp, (ast.Tuple, ast.List, ast.Set)):
                kinds.update(
                    elt.value for elt in comp.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                )
    return kinds


def frontend_sources() -> dict[Path, str]:
    return {
        path: path.read_text(encoding="utf-8")
        for path in TS.rglob("*")
        if path.suffix in {".ts", ".vue"}
    }


def frontend_kinds(sources: dict[Path, str]) -> tuple[set[str], set[str]]:
    texts = list(sources.values())
    joined = "\n".join(texts)
    found: set[str] = set()
    for text in texts:
        found.update(KIND_LITERAL.findall(text))
    dynamic: set[str] = set()
    mech = joined
    for path, text in sources.items():
        if path.name == "MechanismRoom.vue":
            mech = text
    if re.search(r"""["']mechanism_["']\s*\+""", mech):
        names = set(re.findall(r"""\b(?:action|submit)\(\s*["']([a-z][a-z0-9_]*)["']""", mech))
        dynamic.update(f"mechanism_{name}" for name in names)
    if re.search(r"""["']guided_["']\s*\+""", joined):
        names = set(re.findall(r"""guided\(\s*["']([a-z][a-z0-9_]*)["']""", joined))
        names.update(re.findall(r"""emit\(\s*["']guided["']\s*,\s*["']([a-z][a-z0-9_]*)["']""", joined))
        dynamic.update(f"guided_{name}" for name in names)
    found -= {"mechanism_", "guided_"}
    return found, dynamic


def server_events() -> set[str]:
    text = (ROOT / "server" / "app.py").read_text(encoding="utf-8")
    return set(re.findall(r'"type":\s*"([a-z][a-z0-9_]*)"', text))


def frontend_events(sources: dict[Path, str]) -> set[str]:
    store = (TS / "store.ts").read_text(encoding="utf-8")
    events = set(re.findall(r"""case\s+["']([a-z][a-z0-9_]*)["']\s*:""", store))
    if "msg?.type === 'pong'" in (TS / "lib/ws.ts").read_text(encoding="utf-8"):
        events.add("pong")
    return events


def backend_routes() -> set[str]:
    text = (ROOT / "server" / "app.py").read_text(encoding="utf-8")
    return set(re.findall(r'@app\.(?:get|post|put|patch|delete)\("([^"]+)"', text))


def frontend_paths(sources: dict[Path, str]) -> set[str]:
    paths: set[str] = set()
    for text in sources.values():
        for raw in re.findall(r"""\bapi\(\s*['"]([a-z][\w/-]*)['"]""", text):
            paths.add("/api/" + raw + ("*" if raw.endswith("/") else ""))
        for raw in re.findall(r"""["'`](/api/[^"'`]*)["'`]""", text):
            if raw.endswith("/") or raw.endswith("${"):
                raw += "*"
            paths.add(raw)
    return paths


def main() -> int:
    sources = frontend_sources()
    b_kinds = backend_kinds()
    night = {path: text for path, text in sources.items() if path.parent == TS / "night"}
    f_kinds, f_dynamic = frontend_kinds({p: text for p, text in sources.items() if p not in night})
    hospital, _ = frontend_kinds(night)
    missing_night = hospital - backend_kinds("night.py")
    print(f"== 医院独立 WS == 已识别 {len(hospital)} 种静态动作")
    if missing_night:
        print("  [FAIL] 医院端未识别：", ", ".join(sorted(missing_night)))
    sent = f_kinds | f_dynamic
    unknown = sorted(sent - b_kinds)
    skipped = sorted((b_kinds - sent) & EXPECTED_UNUSED.keys())
    unused = sorted(b_kinds - sent - set(EXPECTED_UNUSED))

    print(f"== WS 客户端动作 ==\n后端 {len(b_kinds)} 种，前端发送 {len(sent)} 种")
    if unknown:
        print("  [FAIL] 前端发了后端不认识的：", ", ".join(unknown))
    if skipped:
        print("  [SKIP] 明确不接：", ", ".join(f"{kind}（{EXPECTED_UNUSED[kind]}）" for kind in skipped))
    if unused:
        print("  [INFO] 前端没有入口的：", ", ".join(unused))
    if f_dynamic:
        print("  [INFO] 动态拼接：", ", ".join(sorted(f_dynamic)))

    b_events = server_events()
    f_events = frontend_events(sources)
    missing_events = sorted(b_events - f_events)
    print(f"\n== WS 服务端事件 ==\n后端 {len(b_events)} 种，前端处理 {len(f_events)} 种")
    if missing_events:
        print("  [INFO] 前端未处理：", ", ".join(missing_events))
    if f_events - b_events:
        print("  [INFO] 前端处理了后端没发过的：", ", ".join(sorted(f_events - b_events)))

    routes = backend_routes()
    called = frontend_paths(sources)
    unmatched = sorted(
        path for path in called
        if not any(route.startswith(re.sub(r"\$\{[^}]*\}", "*", path).split("*")[0]) for route in routes)
    )
    print(f"\n== REST ==\n后端 {len(routes)} 条路由，前端调用了 {len(called)} 个路径")
    if unmatched:
        print("  [INFO] 前端调用了未匹配的路径：", ", ".join(unmatched))

    return 1 if unknown or missing_night else 0


if __name__ == "__main__":
    sys.exit(main())
