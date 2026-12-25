"""Agent-facing commands. One independent, opt-in notebook per installation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from contextlib import closing
from datetime import date, timedelta

from memory import Memory

PROJECT = "Agent"
ROOT = Path(__file__).resolve().parent


def notebook(*, create=True):
    # Deliberately do not open the personal notebook, even for migration.
    parent = Path(os.environ["LOCALAPPDATA"]) if os.name == "nt" else Path.home() / ".local/share"
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(ROOT)))).hexdigest()
    folder = parent / "rd-relearn" / "agent" / key
    if create:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder / "shared.sqlite3"


def suggest(path, scene, action, until=""):
    scene, action = scene.strip(), action.strip()
    if not scene or not action or any(not s.isprintable() for s in (scene, action, until)):
        raise ValueError("请用单行短句，场景和做法不能为空")
    if "时，" in scene or "时," in scene:
        raise ValueError("场景不要包含句式分隔符")
    book = Memory(path)
    with closing(book.db):
        book.draft(PROJECT, f"当{scene}时，{action}", until)
    return {"status": "pending", "next": "在 Agent 审核窗口确认后才生效"}


def recall(path, scene):
    if not scene.strip() or len(scene) > 200:
        raise ValueError("请指定一个完整场景")
    book = Memory(path)
    with closing(book.db):
        for row in book.rows(PROJECT):
            if row["scene"] == scene.strip():
                return {"status": "active", "id": row["id"], "action": row["action"],
                        "until": row["until_day"]}
    return {"status": "none"}


def check():
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    root.destroy()
    demo = Memory(":memory:")
    with closing(demo.db):
        scene = "给客户演示"
        first = demo.draft(PROJECT, "当给客户演示时，只用样例")
        if demo.rows(PROJECT):
            raise RuntimeError
        demo.change(PROJECT, first, "approve")
        second = demo.draft(PROJECT, "当给客户演示时，只用截图",
                            (date.today() + timedelta(days=1)).isoformat())
        demo.change(PROJECT, second, "approve", first)
        if [(r["scene"], r["action"]) for r in demo.rows(PROJECT)] != [(scene, "只用截图")]:
            raise RuntimeError
        demo.change(PROJECT, second, "stop")
        if demo.rows(PROJECT):
            raise RuntimeError
    return {"status": "ok", "checks": ["Tk", "SQLite", "pending", "replace", "stop"],
            "client": "not-tested"}


def main():
    parser = argparse.ArgumentParser(description="rd-relearn")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "review", "config", "serve"):
        commands.add_parser(name)
    commands.add_parser("recall").add_argument("scene")
    add = commands.add_parser("suggest")
    add.add_argument("scene")
    add.add_argument("action")
    add.add_argument("--until", default="")
    args = parser.parse_args()
    if args.command == "check":
        return check()
    if args.command == "config":
        return {"mcpServers": {"rd-relearn": {"command": sys.executable, "args": [
            "-E", "-s", "-B", "-X", "utf8", str(ROOT / "bridge.py"), "serve"]}}}
    if args.command == "serve":
        from server import run
        run(notebook())
        return None
    if args.command == "review":
        from app import launch
        launch(notebook(), shared=True)
        return None
    if args.command == "suggest":
        return suggest(notebook(), args.scene, args.action, args.until)
    return recall(notebook(), args.scene)


if __name__ == "__main__":
    try:
        result = main()
        if result is not None:
            print(json.dumps(result, ensure_ascii=False))
    except ValueError as exc:
        sys.exit(str(exc))
    except ImportError:
        sys.exit("缺少组件，请检查 Python 的 Tk 或按接入说明安装 MCP SDK。")
    except (sqlite3.Error, OSError, RuntimeError, KeyError):
        sys.exit("操作失败。请检查本机环境和目录权限，勿删除原有数据。")
