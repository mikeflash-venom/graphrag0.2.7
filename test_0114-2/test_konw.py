"""
GraphRAG 知识图谱连接性分析工具
用于评估优化前后的知识图谱质量
"""

import pandas as pd
import networkx as nx
from pathlib import Path
from collections import Counter
import json


def analyze_graph_connectivity(output_dir="output"):
    """
    分析知识图谱的连接性指标

    参数:
        output_dir: GraphRAG 输出目录路径

    返回:
        包含所有分析指标的字典
    """
    output_path = Path(output_dir)

    # 加载数据
    entities = pd.read_parquet(output_path / "entities.parquet")
    relationships = pd.read_parquet(output_path / "relationships.parquet")
    communities = pd.read_parquet(output_path / "communities.parquet")
    community_reports = pd.read_parquet(output_path / "community_reports.parquet")

    # 构建网络图
    G = nx.Graph()

    # 添加节点
    for _, entity in entities.iterrows():
        G.add_node(entity['title'], **entity.to_dict())

    # 添加边
    for _, rel in relationships.iterrows():
        if rel['source'] in G.nodes and rel['target'] in G.nodes:
            G.add_edge(
                rel['source'],
                rel['target'],
                weight=rel.get('weight', 1.0),
                description=rel.get('description', '')
            )

    # 计算关键指标
    metrics = {
        'basic_stats': {
            '实体总数': len(entities),
            '关系总数': len(relationships),
            '社区总数': len(communities),
            '社区报告数': len(community_reports),
        },
        'connectivity': {},
        'entity_analysis': {},
        'relationship_analysis': {},
        'community_analysis': {},
        'quality_metrics': {}
    }

    # === 连接性指标 ===
    num_nodes = G.number_of_nodes()
    num_edges = G.number_of_edges()

    # 平均度（每个实体平均连接数）
    if num_nodes > 0:
        avg_degree = (2 * num_edges) / num_nodes
        metrics['connectivity']['平均度'] = avg_degree
    else:
        metrics['connectivity']['平均度'] = 0

    # 关系密度（实际边数 / 最大可能边数）
    max_possible_edges = num_nodes * (num_nodes - 1) / 2 if num_nodes > 1 else 0
    edge_density = num_edges / max_possible_edges if max_possible_edges > 0 else 0
    metrics['connectivity']['关系密度'] = edge_density

    # 孤立节点（没有连接的实体）
    isolated_nodes = list(nx.isolates(G))
    metrics['connectivity']['孤立节点数'] = len(isolated_nodes)
    metrics['connectivity']['孤立节点比例'] = len(isolated_nodes) / num_nodes if num_nodes > 0 else 0

    # 连通组件分析
    connected_components = list(nx.connected_components(G))
    metrics['connectivity']['连通组件数'] = len(connected_components)

    # 最大连通组件
    if connected_components:
        largest_cc = max(connected_components, key=len)
        metrics['connectivity']['最大连通组件大小'] = len(largest_cc)
        metrics['connectivity']['最大连通组件比例'] = len(largest_cc) / num_nodes if num_nodes > 0 else 0
    else:
        metrics['connectivity']['最大连通组件大小'] = 0
        metrics['connectivity']['最大连通组件比例'] = 0

    # === 实体分析 ===
    # 度数分布
    degrees = dict(G.degree())
    degree_values = list(degrees.values())

    if degree_values:
        metrics['entity_analysis']['平均度数'] = sum(degree_values) / len(degree_values)
        metrics['entity_analysis']['最大度数'] = max(degree_values)
        metrics['entity_analysis']['最小度数'] = min(degree_values)

        # 高度连接的实体（hub nodes）
        hub_threshold = sorted(degree_values, reverse=True)[min(10, len(degree_values)) - 1] if degree_values else 0
        hub_nodes = [node for node, degree in degrees.items() if degree >= hub_threshold]
        metrics['entity_analysis']['高度连接实体数（Top 10%）'] = len(hub_nodes)

        # 关键实体连接度检查
        key_terms = ["监理", "安全", "质量", "项目", "工程"]
        key_entity_connectivity = {}
        for term in key_terms:
            matching_entities = [e for e in entities['title'] if term in str(e)]
            if matching_entities:
                avg_conn = sum(degrees.get(e, 0) for e in matching_entities) / len(matching_entities)
                key_entity_connectivity[f"包含'{term}'的实体平均连接度"] = avg_conn
        metrics['entity_analysis']['关键实体连接度'] = key_entity_connectivity

    # === 关系分析 ===
    if len(relationships) > 0:
        # 关系强度分析
        weights = relationships['weight'].tolist()
        metrics['relationship_analysis']['平均关系强度'] = sum(weights) / len(weights) if weights else 0
        metrics['relationship_analysis']['最大关系强度'] = max(weights) if weights else 0
        metrics['relationship_analysis']['最小关系强度'] = min(weights) if weights else 0

        # 关系描述质量（描述长度）
        descriptions = relationships['description'].astype(str)
        desc_lengths = descriptions.str.len()
        metrics['relationship_analysis']['平均关系描述长度'] = desc_lengths.mean()
        metrics['relationship_analysis']['关系描述完整性'] = (descriptions.str.len() > 10).sum() / len(relationships)

    # === 社区分析 ===
    if len(communities) > 0:
        # 社区大小分布
        community_sizes = communities.groupby('community').size()
        metrics['community_analysis']['平均社区大小'] = community_sizes.mean()
        metrics['community_analysis']['最大社区大小'] = community_sizes.max()
        metrics['community_analysis']['最小社区大小'] = community_sizes.min()

        # 社区层次结构
        levels = communities['level'].unique()
        metrics['community_analysis']['社区层次数'] = len(levels)

    # === 质量评估指标 ===
    # 连接性质量评分（0-1）
    connectivity_score = 0

    # 1. 关系密度（权重 30%）
    # 理想密度：0.05-0.3（太低说明连接不足，太高可能是噪声）
    if 0.05 <= edge_density <= 0.3:
        connectivity_score += 0.3
    elif edge_density > 0.01:
        connectivity_score += 0.15

    # 2. 孤立节点比例（权重 20%）
    # 理想：< 10%
    isolated_ratio = metrics['connectivity']['孤立节点比例']
    if isolated_ratio < 0.1:
        connectivity_score += 0.2
    elif isolated_ratio < 0.3:
        connectivity_score += 0.1

    # 3. 最大连通组件比例（权重 30%）
    # 理想：> 70%（大部分实体应该在一个大的连通组件中）
    lcc_ratio = metrics['connectivity']['最大连通组件比例']
    if lcc_ratio > 0.7:
        connectivity_score += 0.3
    elif lcc_ratio > 0.5:
        connectivity_score += 0.15

    # 4. 平均度数（权重 20%）
    # 理想：2-10（每个实体平均有2-10个连接）
    if metrics['entity_analysis'].get('平均度数', 0) >= 2:
        if metrics['entity_analysis'].get('平均度数', 0) <= 10:
            connectivity_score += 0.2
        else:
            connectivity_score += 0.1

    metrics['quality_metrics']['连接性质量评分'] = connectivity_score
    metrics['quality_metrics']['连接性等级'] = get_quality_level(connectivity_score)

    return metrics, G


def get_quality_level(score):
    """根据评分返回质量等级"""
    if score >= 0.8:
        return "优秀"
    elif score >= 0.6:
        return "良好"
    elif score >= 0.4:
        return "中等"
    else:
        return "需要改进"


def compare_graphs(before_dir, after_dir):
    """
    对比优化前后的知识图谱

    参数:
        before_dir: 优化前的输出目录
        after_dir: 优化后的输出目录
    """
    metrics_before, G_before = analyze_graph_connectivity(before_dir)
    metrics_after, G_after = analyze_graph_connectivity(after_dir)

    print("=" * 60)
    print("知识图谱优化对比分析")
    print("=" * 60)

    print("\n【连接性对比】")
    print(f"平均度: {metrics_before['connectivity']['平均度']:.2f} -> {metrics_after['connectivity']['平均度']:.2f}")
    print(
        f"关系密度: {metrics_before['connectivity']['关系密度']:.4f} -> {metrics_after['connectivity']['关系密度']:.4f}")
    print(
        f"孤立节点比例: {metrics_before['connectivity']['孤立节点比例']:.2%} -> {metrics_after['connectivity']['孤立节点比例']:.2%}")
    print(
        f"最大连通组件比例: {metrics_before['connectivity']['最大连通组件比例']:.2%} -> {metrics_after['connectivity']['最大连通组件比例']:.2%}")

    print("\n【质量评分对比】")
    print(
        f"优化前: {metrics_before['quality_metrics']['连接性质量评分']:.2f} ({metrics_before['quality_metrics']['连接性等级']})")
    print(
        f"优化后: {metrics_after['quality_metrics']['连接性质量评分']:.2f} ({metrics_after['quality_metrics']['连接性等级']})")

    improvement = metrics_after['quality_metrics']['连接性质量评分'] - metrics_before['quality_metrics'][
        '连接性质量评分']
    print(f"改进: {improvement:+.2f} ({improvement / metrics_before['quality_metrics']['连接性质量评分'] * 100:+.1f}%)")

    return metrics_before, metrics_after


def print_detailed_report(metrics, output_dir="output"):
    """打印详细的分析报告"""
    print("=" * 60)
    print("知识图谱连接性分析报告")
    print("=" * 60)

    print("\n【基础统计】")
    for key, value in metrics['basic_stats'].items():
        print(f"  {key}: {value}")

    print("\n【连接性指标】")
    for key, value in metrics['connectivity'].items():
        if isinstance(value, float):
            if '比例' in key or '密度' in key:
                print(f"  {key}: {value:.2%}")
            else:
                print(f"  {key}: {value:.2f}")
        else:
            print(f"  {key}: {value}")

    print("\n【实体分析】")
    for key, value in metrics['entity_analysis'].items():
        if isinstance(value, dict):
            print(f"  {key}:")
            for k, v in value.items():
                print(f"    {k}: {v:.2f}")
        elif isinstance(value, float):
            print(f"  {key}: {value:.2f}")
        else:
            print(f"  {key}: {value}")

    print("\n【关系分析】")
    for key, value in metrics['relationship_analysis'].items():
        if isinstance(value, float):
            if '比例' in key or '完整性' in key:
                print(f"  {key}: {value:.2%}")
            else:
                print(f"  {key}: {value:.2f}")
        else:
            print(f"  {key}: {value}")

    print("\n【质量评估】")
    print(f"  连接性质量评分: {metrics['quality_metrics']['连接性质量评分']:.2f}")
    print(f"  质量等级: {metrics['quality_metrics']['连接性等级']}")

    # 改进建议
    print("\n【优化建议】")
    if metrics['connectivity']['孤立节点比例'] > 0.2:
        print("  ⚠️  孤立节点比例过高，建议优化实体提取，确保关键实体之间建立连接")

    if metrics['connectivity']['关系密度'] < 0.01:
        print("  ⚠️  关系密度过低，建议优化关系提取 prompt，提取更多有意义的关系")

    if metrics['connectivity']['最大连通组件比例'] < 0.5:
        print("  ⚠️  图过于碎片化，建议检查实体名称规范化，确保相同实体被正确合并")

    if metrics['entity_analysis'].get('平均度数', 0) < 2:
        print("  ⚠️  平均连接度过低，建议增强关系提取策略")


# if __name__ == "__main__":
#     # 使用示例
#     import sys
#
#     if len(sys.argv) > 1:
#         output_dir = sys.argv[1]
#     else:
#         output_dir = "output"
#
#     # 分析当前知识图谱
#     metrics, G = analyze_graph_connectivity(output_dir)
#     print_detailed_report(metrics, output_dir)
#
#     # 如果需要对比，取消下面的注释
#     # compare_graphs("output_before", "output_after")

if __name__ == "__main__":
    import sys
    import json
    import io
    import contextlib

    if len(sys.argv) > 1:
        output_dir = sys.argv[1]
    else:
        output_dir = "output"

    # 分析当前知识图谱
    metrics, G = analyze_graph_connectivity(output_dir)

    # 捕获 print_detailed_report 的输出
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        print_detailed_report(metrics, output_dir)

    report_text = buffer.getvalue()

    # 打印到控制台
    print(report_text)

    # 写入 txt 文件
    out_file = "output_analyze1.txt"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(report_text)
        f.write("\n\n===== 原始指标(JSON) =====\n")
        # 这里加 default=str，解决 int64 / numpy 类型无法序列化的问题
        f.write(json.dumps(metrics, ensure_ascii=False, indent=2, default=str))

    print(f"\n分析结果已保存到 {out_file}")