import json
import sys
from pathlib import Path

MARKER = "===== 原始指标(JSON) ====="

def load_metrics_from_file(path: Path) -> dict:
    """从 output_analyze*.txt 中提取 JSON 指标部分并解析为字典。"""
    text = path.read_text(encoding="utf-8")
    idx = text.find(MARKER)
    if idx == -1:
        raise ValueError(f"文件 {path} 中找不到标记行: {MARKER}")
    json_str = text[idx + len(MARKER):].strip()
    return json.loads(json_str)

def to_float(v, default=None):
    """安全地把值转成 float（兼容字符串、int64 等），失败则返回 default。"""
    try:
        return float(v)
    except Exception:
        return default

def summarize_metrics(metrics: dict) -> dict:
    """从原始 metrics 里抽取我们关心的几个关键数字。"""
    q = metrics.get("quality_metrics", {})
    c = metrics.get("connectivity", {})
    e = metrics.get("entity_analysis", {})

    return {
        "score": to_float(q.get("连接性质量评分", 0.0)),
        "score_level": q.get("连接性等级", ""),
        "avg_degree": to_float(c.get("平均度", 0.0)),
        "edge_density": to_float(c.get("关系密度", 0.0)),
        "isolated_ratio": to_float(c.get("孤立节点比例", 0.0)),
        "lcc_ratio": to_float(c.get("最大连通组件比例", 0.0)),
        "entity_avg_degree": to_float(e.get("平均度数", 0.0)),
    }

def format_percent(x):
    if x is None:
        return "N/A"
    return f"{x*100:.2f}%"

def compare(a: dict, b: dict, label_a: str, label_b: str):
    print("============================================================")
    print(f"对比文件: {label_a}  VS  {label_b}")
    print("============================================================\n")

    print("【连接性质量评分】(越高越好)")
    print(f"  {label_a}: {a['score']:.3f}（{a['score_level']}）")
    print(f"  {label_b}: {b['score']:.3f}（{b['score_level']}）")
    print()

    print("【平均度 / 关系密度】")
    print(f"  平均度:      {label_a}: {a['avg_degree']:.3f}    | {label_b}: {b['avg_degree']:.3f}")
    print(f"  关系密度:    {label_a}: {format_percent(a['edge_density'])} | {label_b}: {format_percent(b['edge_density'])}")
    print()

    print("【孤立节点比例 / 最大连通组件比例】(孤立越少越好, 连通组件越大越好)")
    print(f"  孤立节点比例: {label_a}: {format_percent(a['isolated_ratio'])} | {label_b}: {format_percent(b['isolated_ratio'])}")
    print(f"  最大连通组件: {label_a}: {format_percent(a['lcc_ratio'])}      | {label_b}: {format_percent(b['lcc_ratio'])}")
    print()

    print("【实体平均连接度】(越高越好)")
    print(f"  {label_a}: {a['entity_avg_degree']:.3f}")
    print(f"  {label_b}: {b['entity_avg_degree']:.3f}")
    print()

    # 简单给出综合判断
    score_a = a["score"] or 0.0
    score_b = b["score"] or 0.0
    print("【综合判断】")
    if score_a > score_b:
        print(f"  综合来看：{label_a} 的知识图谱连接性更好（评分更高）。")
    elif score_b > score_a:
        print(f"  综合来看：{label_b} 的知识图谱连接性更好（评分更高）。")
    else:
        # 如果分数一样，再看孤立节点比例和最大连通组件比例
        iso_a = a["isolated_ratio"] or 0.0
        iso_b = b["isolated_ratio"] or 0.0
        lcc_a = a["lcc_ratio"] or 0.0
        lcc_b = b["lcc_ratio"] or 0.0

        if (iso_a < iso_b and lcc_a >= lcc_b) or (iso_a <= iso_b and lcc_a > lcc_b):
            print(f"  评分相同，但 {label_a} 的孤立节点更少 / 主连通组件更大，整体略优。")
        elif (iso_b < iso_a and lcc_b >= lcc_a) or (iso_b <= iso_a and lcc_b > lcc_a):
            print(f"  评分相同，但 {label_b} 的孤立节点更少 / 主连通组件更大，整体略优。")
        else:
            print("  两者整体连接性相近，可以结合具体业务情况和查询效果再做判断。")

if __name__ == "__main__":
    # 命令行用法：
    # python compare_analyze.py output_analyze.txt output_analyze1.txt
    if len(sys.argv) < 3:
        print("用法: python compare_analyze.py <文件A> <文件B>")
        print("例如: python compare_analyze.py output_analyze.txt output_analyze1.txt")
        sys.exit(1)

    file_a = Path(sys.argv[1])
    file_b = Path(sys.argv[2])

    if not file_a.exists():
        print(f"找不到文件: {file_a}")
        sys.exit(1)
    if not file_b.exists():
        print(f"找不到文件: {file_b}")
        sys.exit(1)

    metrics_a = load_metrics_from_file(file_a)
    metrics_b = load_metrics_from_file(file_b)

    summary_a = summarize_metrics(metrics_a)
    summary_b = summarize_metrics(metrics_b)

    compare(summary_a, summary_b, file_a.name, file_b.name)