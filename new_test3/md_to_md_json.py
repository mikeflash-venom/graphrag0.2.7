# -*- coding: utf-8 -*-
"""
将 new_test3/input 目录下的所有 .md 文件批量转为 xxx_md.json（与 new_test1 的 _md.json 格式一致）。
每个 xxx.md 对应同目录下的 xxx_md.json，结构为：[{"text": "全文内容", "title": "标题", "id": "id", "metadata": {...}}]。

运行：在 new_test3 目录下执行  python md_to_md_json.py
指定目录： python md_to_md_json.py --input "E:/path/to/input"
"""
from __future__ import annotations

import json
import os
import sys

# 默认输入/输出目录：new_test3/input
DEFAULT_INPUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "input"))


def process_md_file(md_path: str, out_path: str) -> bool:
    """将单个 MD 转为 _md.json 格式，写入 out_path。返回是否成功。"""
    try:
        with open(md_path, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception as e:
        print(f"  [WARN] 读取失败 {md_path}: {e}")
        return False
    base = os.path.splitext(os.path.basename(md_path))[0]
    doc = {
        "text": text,
        "title": base,
        "id": base,
        "metadata": {
            "source_file": os.path.basename(md_path),
            "file_type": "markdown",
        },
    }
    try:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump([doc], f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"  [WARN] 写入失败 {out_path}: {e}")
        return False
    return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="将目录下所有 .md 转为 xxx_md.json")
    parser.add_argument("--input", "-i", default=DEFAULT_INPUT_DIR, help="存放 .md 的目录（输出也在此目录）")
    args = parser.parse_args()
    input_dir = os.path.abspath(args.input)
    if not os.path.isdir(input_dir):
        print(f"目录不存在: {input_dir}")
        sys.exit(1)
    md_files = [f for f in os.listdir(input_dir) if f.endswith(".md")]
    if not md_files:
        print(f"在 {input_dir} 下未找到 .md 文件。")
        sys.exit(1)
    ok = 0
    for md_name in sorted(md_files):
        md_path = os.path.join(input_dir, md_name)
        base = md_name[:-4]
        out_name = base + "_md.json"
        out_path = os.path.join(input_dir, out_name)
        if process_md_file(md_path, out_path):
            print(f"  已生成: {out_name}")
            ok += 1
    print(f"完成，共处理 {ok}/{len(md_files)} 个 MD 文件。")


if __name__ == "__main__":
    main()
