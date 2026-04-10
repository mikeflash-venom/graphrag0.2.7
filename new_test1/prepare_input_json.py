# -*- coding: utf-8 -*-
"""
将 input 目录下的 _extracted.json 转为 GraphRAG 可加载的 JSON 格式。
每条条文一节，生成 id / title / text，便于与 _md.json 一起被 file_type: json 加载。
运行：在 new_test1 目录下执行  python prepare_input_json.py
"""

import json
import os

INPUT_DIR = os.path.join(os.path.dirname(__file__), "input")
EXTRACTED_NAME = "GB 55019-2021 建筑与市政工程无障碍通用规范(标准网-www.biaozhun.org)_extracted.json"
OUTPUT_NAME = "GB 55019-2021 建筑与市政工程无障碍通用规范(标准网-www.biaozhun.org)_extracted_flat.json"


def format_constraint(c):
    """将单条约束格式化为可读字符串。"""
    if not c or not isinstance(c, dict):
        return ""
    op = c.get("operator", "")
    val = c.get("value")
    strict = c.get("strictness", "")
    unit = c.get("unit", "")
    cond = c.get("condition", "")
    if isinstance(val, list):
        val_str = "～".join(str(v) for v in val)
    else:
        val_str = str(val) if val is not None else ""
    if unit:
        val_str = f"{val_str} {unit}"
    part = f"{strict} {op} {val_str}".strip()
    if cond:
        part = f"{part}（{cond}）"
    return part


def item_to_line(obj):
    """将一条 object/attribute/constraint 转为一行文字。"""
    o = obj.get("object", "")
    a = obj.get("attribute", "")
    c = obj.get("constraint", {})
    c_str = format_constraint(c) if isinstance(c, dict) else str(c)
    return f"对象：{o}；属性：{a}；约束：{c_str}"


def main():
    path = os.path.join(INPUT_DIR, EXTRACTED_NAME)
    if not os.path.isfile(path):
        print(f"未找到文件: {path}")
        return
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    out_list = []
    for section_id, items in data.items():
        if not isinstance(items, list):
            continue
        lines = [item_to_line(x) for x in items if isinstance(x, dict)]
        text = f"# 条款 {section_id}\n\n" + "\n".join(lines)
        out_list.append({
            "id": f"extracted_{section_id}",
            "title": f"GB55019 条款 {section_id}",
            "text": text,
        })
    out_path = os.path.join(INPUT_DIR, OUTPUT_NAME)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_list, f, ensure_ascii=False, indent=2)
    print(f"已生成 {len(out_list)} 条文档: {out_path}")


if __name__ == "__main__":
    main()
