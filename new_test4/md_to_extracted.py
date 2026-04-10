# -*- coding: utf-8 -*-
"""
从 new_test3/input 下的所有 MD 文件批量生成 _extracted.json（对象/属性/约束结构化抽取），
每个 xxx.md 对应同目录下的 xxx_extracted.json。

依赖：openai（硅基流动等 OpenAI 兼容 API）。API Key 请设环境变量 GRAPHRAG_API_KEY，
或在本目录/上级目录 .env 中配置。
运行：在 new_test3 目录下执行  python md_to_extracted.py
  会处理 input 目录下全部 .md，输出到同目录。
指定输入目录： python md_to_extracted.py --input "E:/graphrag/.../new_test3/input"
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

# 尝试加载 .env（可选）
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
except ImportError:
    pass

try:
    from openai import OpenAI
except ImportError:
    print("请安装 openai: pip install openai")
    sys.exit(1)

# 默认输入/输出目录：new_test3/input（脚本同目录下的 input 文件夹）
DEFAULT_INPUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "input"))
# API：优先环境变量
API_KEY = os.environ.get("GRAPHRAG_API_KEY") or os.environ.get("OPENAI_API_KEY")
API_BASE = os.environ.get("API_BASE") or os.environ.get("OPENAI_API_BASE") or "https://api.siliconflow.cn/v1"
MODEL = os.environ.get("EXTRACT_MODEL") or "Qwen/Qwen3-32B"

# 单次 API 请求超时（秒），避免某条条文卡住导致脚本一直停住
REQUEST_TIMEOUT = int(os.environ.get("EXTRACT_TIMEOUT", "120"))
# 解析失败时重试次数（不含首次，即 1 表示最多共 2 次请求）
EXTRACT_RETRIES = int(os.environ.get("EXTRACT_RETRIES", "1"))
# 并发请求数（线程数），过大可能触发 API 限流，建议 5～10
EXTRACT_WORKERS = int(os.environ.get("EXTRACT_WORKERS", "5"))

# 每条条文 LLM 抽取的 system prompt（要求返回与 _extracted.json 一致的 JSON，尽量少空条款）
EXTRACT_SYSTEM = """你是一个从中国工程建设规范条文中抽取「对象-属性-约束」的助手。
给定一条条文编号和条文正文，请抽取所有可识别的规定，每条用 JSON 表示：
- object: 规定所针对的对象（设施、构件、主体等），中文。
- attribute: 所规定的属性（如尺寸、高度、间距、设置要求、适用范围、基本原则等），中文。
- constraint: 约束对象，包含：
  - operator: 运算符或动作，如 ">=", "<=", "between", "不应小于", "应", "采取", "符合", "执行" 等。
  - value: 数值或字符串；若为区间则用数组 [min, max]；若为定性则字符串。
  - strictness: "应" 或 "不应" 或 "可"。
  - unit: 可选，单位如 "m", "mm", "s"。
  - condition: 可选，适用条件说明。

要求：
1. 尽量每条条文至少抽出一条。适用范围、原则性条款、引用他条等也应概括为至少一条（object 可为"本规范"或相关主体，attribute 为"适用范围"/"基本原则"/"符合条款"等，constraint 描述具体要求）。
2. 仅当条文纯属程序性说明且无任何实质规定（如仅"本条为编制目的"且无其他内容）时才输出 []。
3. 只输出一个 JSON 数组，不要其他解释。"""


def split_md_by_clauses(text: str) -> list[tuple[str, str]]:
    """按条款号（如 1.0.1, 2.5.7）切分 MD 正文，返回 [(clause_id, content), ...]。"""
    # 按行首的 X.Y.Z 空格 切分，保留条款号
    parts = re.split(r'(?m)^(\d+\.\d+\.\d+)\s+', text)
    # parts: [前文, id1, content1, id2, content2, ...]
    if len(parts) < 3:
        return []
    out = []
    for i in range(1, len(parts) - 1, 2):
        cid = parts[i].strip()
        content = parts[i + 1].strip()
        if cid and content:
            out.append((cid, content))
    return out


def _parse_extract_response(raw: str) -> list[dict] | None:
    """从 API 返回的字符串中解析出 JSON 数组，失败返回 None。"""
    if not raw:
        return None
    s = raw.strip()
    # 去掉 markdown 代码块
    if s.startswith("```"):
        s = re.sub(r"^```\w*\n?", "", s)
        s = re.sub(r"\n?```\s*$", "", s).strip()
    if not s:
        return None
    # 直接解析
    try:
        data = json.loads(s)
        if isinstance(data, list):
            return data
        return None
    except json.JSONDecodeError:
        pass
    # 尝试从正文中截取第一个 [...] 作为 JSON
    start = s.find("[")
    if start != -1:
        depth = 0
        for i in range(start, len(s)):
            if s[i] == "[":
                depth += 1
            elif s[i] == "]":
                depth -= 1
                if depth == 0:
                    try:
                        data = json.loads(s[start : i + 1])
                        if isinstance(data, list):
                            return data
                    except json.JSONDecodeError:
                        pass
                    break
    return None


def extract_clause_with_llm(clause_id: str, content: str, client: OpenAI) -> list[dict]:
    """调用 LLM 对单条条文做对象/属性/约束抽取，返回 list of {object, attribute, constraint}。解析失败会重试。"""
    user = f"条款编号：{clause_id}\n条文正文：\n{content[:4000]}"
    last_error = None
    raw_preview = None
    for attempt in range(EXTRACT_RETRIES + 1):
        try:
            resp = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": EXTRACT_SYSTEM},
                    {"role": "user", "content": user},
                ],
                temperature=0.1,
                max_tokens=2048,
            )
            raw = (resp.choices[0].message.content or "").strip()
            raw_preview = f"返回长度 {len(raw)}" if raw else "返回为空"
            if not raw:
                last_error = "返回为空"
                if attempt < EXTRACT_RETRIES:
                    time.sleep(2)
                    continue
                break
            data = _parse_extract_response(raw)
            if data is not None:
                return data
            last_error = "无法解析为 JSON 数组"
            if attempt < EXTRACT_RETRIES:
                time.sleep(2)
                continue
            raw_preview = (raw[:80] + "…") if len(raw) > 80 else raw
            break
        except json.JSONDecodeError as e:
            last_error = str(e)
            raw_preview = raw_preview or ("返回长度 " + str(len(raw)) if raw else "返回为空")
            if attempt < EXTRACT_RETRIES:
                time.sleep(2)
                continue
            break
        except Exception as e:
            last_error = str(e)
            print(f"  [WARN] 条款 {clause_id} 抽取失败（超时或网络）: {e}")
            if attempt < EXTRACT_RETRIES:
                time.sleep(2)
                continue
            return []
    print(f"  [WARN] 条款 {clause_id} JSON 解析失败: {last_error} ({raw_preview})")
    return []


def _extract_one(args: tuple) -> tuple[int, str, list[dict]]:
    """供线程池调用：返回 (序号, 条款号, 抽取列表)。"""
    i, cid, content, client = args
    items = extract_clause_with_llm(cid, content, client)
    return (i, cid, items)


def process_md_file(md_path: str, out_path: str, client: OpenAI, workers: int = 1) -> int:
    """处理单个 MD，写入 _extracted.json。workers>1 时并发请求。返回抽取到的条款数。"""
    with open(md_path, "r", encoding="utf-8") as f:
        text = f.read()
    clauses = split_md_by_clauses(text)
    if not clauses:
        print(f"  未识别到条款号（X.Y.Z），请检查 MD 格式。")
        return 0
    n = len(clauses)
    result = {}
    print_lock = threading.Lock()

    if workers <= 1:
        for i, (cid, content) in enumerate(clauses):
            print(f"  抽取 [{i+1}/{n}] 条款 {cid} ...", end=" ", flush=True)
            items = extract_clause_with_llm(cid, content, client)
            result[cid] = items
            print(f"ok ({len(items)} 条)", flush=True)
    else:
        done = 0
        # 保持条款顺序：按序号收集后再排序写入 result
        collected: list[tuple[int, str, list[dict]]] = []
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(_extract_one, (i, cid, content, client)): (i, cid)
                for i, (cid, content) in enumerate(clauses)
            }
            for future in as_completed(futures):
                i, cid = futures[future]
                try:
                    _, cid_out, items = future.result()
                    collected.append((i, cid_out, items))
                except Exception as e:
                    with print_lock:
                        print(f"  [WARN] 条款 {cid} 线程异常: {e}")
                    items = []
                    collected.append((i, cid, items))
                done += 1
                with print_lock:
                    print(f"  [{done}/{n}] 条款 {cid} ok ({len(items)} 条)", flush=True)
        # 按原顺序写回 result
        collected.sort(key=lambda x: x[0])
        result = {cid: items for _, cid, items in collected}

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"  已写入 {len(result)} 条: {out_path}")
    return len(result)


def main():
    import argparse
    parser = argparse.ArgumentParser(description="从 input 目录下 MD 生成 _extracted.json")
    parser.add_argument("--input", "-i", default=DEFAULT_INPUT_DIR, help="存放 MD 的目录（输出也在此目录）")
    parser.add_argument("--api-key", default=API_KEY, help="API Key（也可用 GRAPHRAG_API_KEY）")
    parser.add_argument("--api-base", default=API_BASE, help="API Base URL")
    parser.add_argument("--workers", "-w", type=int, default=EXTRACT_WORKERS, help=f"并发请求数（默认 {EXTRACT_WORKERS}），设为 1 则串行")
    args = parser.parse_args()
    input_dir = os.path.abspath(args.input)
    if not os.path.isdir(input_dir):
        print(f"目录不存在: {input_dir}")
        sys.exit(1)
    if not args.api_key:
        print("未设置 API Key，请设置环境变量 GRAPHRAG_API_KEY 或在 --api-key 中传入。")
        sys.exit(1)
    client = OpenAI(
        api_key=args.api_key,
        base_url=args.api_base,
        timeout=REQUEST_TIMEOUT,
    )
    md_files = [f for f in os.listdir(input_dir) if f.endswith(".md")]
    if not md_files:
        print(f"在 {input_dir} 下未找到 .md 文件。")
        sys.exit(1)
    total = 0
    for md_name in md_files:
        md_path = os.path.join(input_dir, md_name)
        base = md_name[:-4]  # 去掉 .md
        out_name = base + "_extracted.json"
        out_path = os.path.join(input_dir, out_name)
        print(f"处理: {md_name}（并发数 {args.workers}）")
        n = process_md_file(md_path, out_path, client, workers=args.workers)
        total += n
    print(f"完成，共处理 {len(md_files)} 个 MD，{total} 条条款。")


if __name__ == "__main__":
    main()
