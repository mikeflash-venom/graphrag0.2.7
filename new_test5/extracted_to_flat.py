# -*- coding: utf-8 -*-
"""
将 new_test3/input 目录下的所有 xxx_extracted.json 批量转为 xxx_extracted_flat.json（GraphRAG 可加载格式）。
每个 xxx_extracted.json 对应同目录下的 xxx_extracted_flat.json；保证 flat 与 extracted 来自同一份数据。
只输出有抽取内容的条款（空条款不写入，避免大量空 "text"）；可加 --include-empty 包含空条款。
运行：在 new_test3 目录下执行  python extracted_to_flat.py
"""
import json
import os
import re

# 默认输入/输出目录：new_test3/input
INPUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "input"))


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
    import argparse
    parser = argparse.ArgumentParser(description="将 xxx_extracted.json 转为 xxx_extracted_flat.json")
    parser.add_argument("--include-empty", action="store_true", help="包含空条款（与 new_test1 条数一致，但会有大量空 text）")
    args = parser.parse_args()
    include_empty = args.include_empty

    if not os.path.isdir(INPUT_DIR):
        print(f"目录不存在: {INPUT_DIR}")
        return
    # 只处理 *_extracted.json，且不要 *_extracted_flat.json
    pattern = re.compile(r"^(.+)_extracted\.json$")
    count = 0
    for name in os.listdir(INPUT_DIR):
        m = pattern.match(name)
        if not m:
            continue
        base = m.group(1)
        in_path = os.path.join(INPUT_DIR, name)
        if not os.path.isfile(in_path):
            continue
        with open(in_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            print(f"  跳过（非按条款的 dict）: {name}")
            continue
        out_list = []
        for section_id, items in data.items():
            if not isinstance(items, list):
                continue
            lines = [item_to_line(x) for x in items if isinstance(x, dict)]
            # 默认只保留有抽取内容的条款；--include-empty 时与 new_test1 一致，每条都输出
            if not lines and not include_empty:
                continue
            text = f"# 条款 {section_id}\n\n" + "\n".join(lines)
            out_list.append({
                "id": f"extracted_{section_id}",
                "title": f"条款 {section_id}",
                "text": text,
            })
        out_name = base + "_extracted_flat.json"
        out_path = os.path.join(INPUT_DIR, out_name)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(out_list, f, ensure_ascii=False, indent=2)
        total_clauses = sum(1 for v in data.values() if isinstance(v, list))
        skipped = total_clauses - len(out_list)
        print(f"  已生成 {len(out_list)} 条（跳过 {skipped} 条空条款）: {out_name}")
        count += 1
    if count == 0:
        print(f"在 {INPUT_DIR} 下未找到 *_extracted.json 文件。")
    else:
        print(f"完成，共处理 {count} 个 extracted 文件。")


if __name__ == "__main__":
    main()
