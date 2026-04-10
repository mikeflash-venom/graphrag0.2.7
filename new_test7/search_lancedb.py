#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
在 new_test6/output/lancedb 中按关键词搜索实体描述与社区报告内容，
用于确认知识图谱中是否包含某条规范（如「单间式/单元式办公室净高 2.5m」）。

用法（在仓库根目录或 new_test6 下）：
  uv run python new_test6/search_lancedb.py --root new_test6
  uv run python new_test6/search_lancedb.py --root new_test6 --keywords "单间式 单元式 净高 2.5"
  uv run python new_test6/search_lancedb.py --root new_test6 --keywords "4.1.11 办公建筑"

依赖：lancedb、pyarrow（与 graphrag 一致，uv run 即可）。
"""

import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(
        description="在 output/lancedb 中按关键词搜索实体描述与社区内容"
    )
    parser.add_argument(
        "--root",
        default=".",
        help="GraphRAG 项目根目录（含 output/lancedb），默认当前目录",
    )
    parser.add_argument(
        "--keywords",
        default="单间式 单元式 办公室 净高 2.5 4.1.11 吊顶 集中空调",
        help="空格分隔的搜索关键词，任一匹配即输出",
    )
    parser.add_argument(
        "--max",
        type=int,
        default=50,
        help="每个表最多输出的匹配条数，默认 50",
    )
    args = parser.parse_args()

    root = os.path.abspath(args.root)
    db_path = os.path.join(root, "output", "lancedb")
    if not os.path.isdir(db_path):
        print(f"错误：未找到目录 {db_path}，请指定正确的 --root。")
        sys.exit(1)

    keywords = [k.strip() for k in args.keywords.split() if k.strip()]
    if not keywords:
        print("错误：请提供至少一个关键词（--keywords）。")
        sys.exit(1)

    try:
        import lancedb
    except ImportError:
        print("错误：需要安装 lancedb。在项目根目录执行: uv sync")
        sys.exit(1)

    db = lancedb.connect(db_path)
    table_names = db.table_names()
    # 兼容：若返回带 .lance 后缀的名称，lancedb 通常仍能 open_table(name)
    if not table_names:
        print(f"未在 {db_path} 中发现任何表。")
        return

    # 默认 schema：id, text, vector, attributes
    id_field = "id"
    text_field = "text"
    attrs_field = "attributes"

    total = 0
    for name in sorted(table_names):
        try:
            table = db.open_table(name)
        except Exception as e:
            print(f"[跳过表 {name}] {e}")
            continue

        try:
            # 全表扫到内存再过滤（避免依赖 SQL 方言）
            df = table.to_pandas()
        except Exception as e:
            print(f"[表 {name} 读取失败] {e}")
            continue

        if df.empty:
            continue

        # 确定文本列：优先 text，否则找包含长字符串的列
        text_col = None
        if text_field in df.columns:
            text_col = text_field
        else:
            for c in df.columns:
                if c in ("vector", "vec") or (df[c].dtype.name == "object" and df[c].astype(str).str.len().max() > 50):
                    if "vector" not in c.lower():
                        text_col = c
                        break
        if text_col is None:
            text_col = df.columns[0]

        # 对文本列做关键词匹配
        text_series = df[text_col].fillna("").astype(str)
        mask = None
        for kw in keywords:
            m = text_series.str.contains(kw, regex=False, na=False)
            mask = m if mask is None else mask | m

        if mask is None or not mask.any():
            continue

        matched = df.loc[mask]
        n = min(len(matched), args.max)
        if n == 0:
            continue

        print(f"\n{'='*60}")
        print(f"表: {name}（共 {mask.sum()} 条匹配，显示前 {n} 条）")
        print("=" * 60)

        for idx, row in matched.head(args.max).iterrows():
            eid = row.get(id_field, idx)
            text = row.get(text_col, "")
            if len(text) > 800:
                text = text[:800] + "..."
            print(f"\n--- id: {eid} ---")
            print(text)
            if attrs_field in df.columns and isinstance(row.get(attrs_field), str) and row.get(attrs_field):
                print(f"[attributes 摘要] {str(row[attrs_field])[:200]}...")
            total += 1

    if total == 0:
        print("未在任何表中找到包含所给关键词的文本。")
    else:
        print(f"\n合计显示 {total} 条匹配。")


if __name__ == "__main__":
    main()
