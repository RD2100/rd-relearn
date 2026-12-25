"""Resolve explicitly indexed phrases in this installation's Agent notebook."""
import argparse
from contextlib import closing
from datetime import date
import json
import sqlite3
import sys

import bridge

INDEX = bridge.ROOT / "scene-index.json"
EXAMPLE = {
    "南桥店订单演示": ["南桥店订单展示", "给南桥过一遍下单流程"],
    "北岸店订单演示": ["北岸店订单展示", "给北岸过一遍下单流程"],
}


def init_example(path):
    with path.open("x", encoding="utf-8") as file:
        json.dump(EXAMPLE, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return {"status": "created", "file": path.name}


def unique_object(pairs):
    mapping = dict(pairs)
    if len(mapping) != len(pairs):
        raise ValueError("场景重复")
    return mapping


def phrase(value):
    if not isinstance(value, str) or not value.replace("\u3000", " ").isprintable():
        raise ValueError("请填写单行名称")
    value = value.strip()
    if not 1 <= len(value) <= 200:
        raise ValueError("请填写 1 至 200 个字符")
    return value


def routes(path):
    with path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file, object_pairs_hook=unique_object)
    if not isinstance(data, dict):
        raise ValueError("索引须为对象")
    result = {}
    for name, aliases in data.items():
        scene = phrase(name)
        if not isinstance(aliases, list):
            raise ValueError("别名须为列表")
        for label in [scene, *aliases]:
            key = phrase(label)
            if key in result:
                raise ValueError("索引中有重复名称")
            result[key] = scene
    return result


def lookup(name, path=INDEX):
    key = phrase(name)
    target = routes(path).get(key)
    if target is None:
        return {"status": "unmapped"}
    db_path = bridge.notebook(create=False)
    try:
        db_path.stat()
    except FileNotFoundError:
        return {"status": "none", "scene": target}
    # A client may be allowed to read the notebook but not update it.
    # Keep both checks in the same snapshot, without writing expiry changes.
    with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        if key != target and db.execute(
            "SELECT 1 FROM rules WHERE project=? AND scene=? LIMIT 1",
            (bridge.PROJECT, key),
        ).fetchone():
            return {"status": "conflict"}
        row = db.execute(
            "SELECT id,action,until_day FROM rules "
            "WHERE project=? AND scene=? AND state='active' "
            "AND (until_day='' OR until_day>?)",
            (bridge.PROJECT, target, date.today().isoformat()),
        ).fetchone()
        if not row:
            return {"status": "none", "scene": target}
        return {"status": "active", "scene": target, "id": row["id"],
                "action": row["action"], "until": row["until_day"]}


def main():
    parser = argparse.ArgumentParser(description="用本地索引查已确认的 Agent 规则")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--init-example", action="store_true", help="首次写入虚构示例，已有文件不覆盖")
    mode.add_argument("--query", metavar="说法", help="查询索引中登记的一句话或场景名")
    args = parser.parse_args()
    if args.init_example:
        try:
            return init_example(INDEX)
        except FileExistsError:
            sys.exit("已有 scene-index.json，未覆盖。请核对当前副本。")
    try:
        return lookup(args.query)
    except FileNotFoundError:
        sys.exit("本副本缺少 scene-index.json，请先检查目录和索引文件。")
    except (ValueError, RecursionError):
        sys.exit("查询或索引格式有误。请检查名称、重复项、列表和 UTF-8 编码。")


if __name__ == "__main__":
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except (sqlite3.Error, OSError, KeyError, RuntimeError):
        sys.exit("读取失败。请检查目录、权限和本地环境，勿删除原有记录。")
