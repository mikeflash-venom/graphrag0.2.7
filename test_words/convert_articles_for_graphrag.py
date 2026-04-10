"""
将预处理后的 articles.json 文件转换为 GraphRAG 可以直接使用的格式

GraphRAG 需要的 JSON 格式：
- 对象数组
- 每个对象必须有 "text" 字段（或通过 text_column 配置指定）
- 可选 "title" 和 "id" 字段
"""

import json
import shutil
from pathlib import Path


def convert_articles_to_graphrag_format(
    articles_file: str,
    output_dir: str = "input",
    use_full_context: bool = True
):
    """
    将 articles.json 转换为 GraphRAG 格式
    
    Args:
        articles_file: articles.json 文件路径
        output_dir: 输出目录（GraphRAG 的 input 目录）
        use_full_context: 是否使用 full_context（包含父级上下文）作为文本内容
    """
    articles_path = Path(articles_file)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    # 读取 articles.json
    print(f"读取文件: {articles_path}")
    with open(articles_path, 'r', encoding='utf-8') as f:
        articles = json.load(f)
    
    # 转换为 GraphRAG 格式
    graphrag_docs = []
    for article in articles:
        doc = {
            "text": article.get("full_context" if use_full_context else "content", ""),
            "title": f"条款 {article.get('article_id', '')}",
            "id": article.get("article_id", ""),
        }
        
        # 添加元数据
        if "parent_hierarchy" in article:
            doc["parent_hierarchy"] = article["parent_hierarchy"]
        if "metadata" in article:
            doc["metadata"] = article["metadata"]
        
        graphrag_docs.append(doc)
    
    # 生成输出文件名（保持原文件名，但改为 .json）
    output_filename = articles_path.stem.replace("_articles", "") + ".json"
    output_file = output_path / output_filename
    
    # 保存转换后的文件
    print(f"保存到: {output_file}")
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(graphrag_docs, f, ensure_ascii=False, indent=2)
    
    print(f"[OK] 转换完成！共 {len(graphrag_docs)} 个文档")
    return output_file


if __name__ == "__main__":
    import sys
    
    # 默认处理 processed 目录下的所有 articles.json 文件
    processed_dir = Path("processed")
    input_dir = Path("input")
    
    if not processed_dir.exists():
        print(f"错误: 找不到 {processed_dir} 目录")
        sys.exit(1)
    
    # 查找所有 articles.json 文件
    articles_files = list(processed_dir.glob("*_articles.json"))
    
    if not articles_files:
        print(f"错误: 在 {processed_dir} 目录下找不到 *_articles.json 文件")
        print("请先运行 preprocess_markdown.py 生成 articles.json 文件")
        sys.exit(1)
    
    print(f"找到 {len(articles_files)} 个 articles.json 文件\n")
    
    # 转换每个文件
    converted_files = []
    for articles_file in articles_files:
        print(f"处理: {articles_file.name}")
        try:
            output_file = convert_articles_to_graphrag_format(
                str(articles_file),
                str(input_dir),
                use_full_context=True  # 使用包含父级上下文的完整文本
            )
            converted_files.append(output_file)
            print()
        except Exception as e:
            print(f"[ERROR] 转换失败: {e}\n")
    
    print(f"\n[OK] 全部完成！共转换 {len(converted_files)} 个文件")
    print(f"文件已保存到: {input_dir}")
    print("\n下一步：")
    print("1. 修改 settings.yaml，将 file_type 改为 'json'")
    print("2. 修改 file_pattern 为 '.*\\.json$'")
    print("3. 可选：配置 text_column 为 'text'（默认值）")
    print("4. 运行: uv run graphrag index --root .")

