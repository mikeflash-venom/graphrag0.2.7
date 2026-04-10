# test_0114-2/preprocess_markdown.py
"""
Markdown 文件深度结构化解析和信息抽取工具

功能：
1. 条款切分与元数据挂载（保留父级上下文）
2. 表格的语义解构（转换为决策树/条件列表）
3. 信息抽取（使用 LLM 提取实体、属性、约束规则）
"""

import re
import json
import os
import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
import pandas as pd
from bs4 import BeautifulSoup
import openai
from openai import AsyncOpenAI
import asyncio
from tqdm import tqdm


@dataclass
class ArticleBlock:
    """条款块数据结构"""
    article_id: str  # 如 "4.2.3"
    content: str  # 条款内容
    parent_hierarchy: List[str]  # 父级标题层级，如 ["4 建筑设计", "4.2 办公用房"]
    full_context: str  # 完整上下文（包含所有父级信息）
    metadata: Dict[str, Any]  # 其他元数据


@dataclass
class TableRule:
    """表格规则数据结构"""
    table_id: str  # 表格编号，如 "表4.1.9"
    conditions: List[Dict[str, Any]]  # 条件列表，如 [{"走道长度": "<=40", "布房方式": "单面", "净宽": ">=1.30"}]
    logic_tree: str  # 决策树或逻辑表达式


@dataclass
class ExtractedInfo:
    """提取的信息结构"""
    object: str  # 建筑对象
    attribute: str  # 属性
    constraint: Dict[str, Any]  # 约束规则


class MarkdownParser:
    """Markdown 文件解析器"""

    def __init__(self, file_path: str):
        self.file_path = file_path
        self.content = self._read_file()
        self.article_blocks: List[ArticleBlock] = []

    def _read_file(self) -> str:
        """读取文件内容"""
        with open(self.file_path, 'r', encoding='utf-8') as f:
            return f.read()

    def _extract_hierarchy(self, line: str) -> Optional[Dict[str, str]]:
        """
        提取标题层级信息
        返回: {"level": "4.2", "title": "办公用房"} 或 None
        """
        # 匹配章节标题，如 "4 建筑设计" 或 "4.2 办公用房"
        patterns = [
            r'^#\s*(\d+)\s+(.+)$',  # # 4 建筑设计
            r'^#\s*(\d+\.\d+)\s+(.+)$',  # # 4.2 办公用房
            r'^(\d+)\s+(.+)$',  # 4 建筑设计（无#号）
            r'^(\d+\.\d+)\s+(.+)$',  # 4.2 办公用房（无#号）
        ]

        for pattern in patterns:
            match = re.match(pattern, line.strip())
            if match:
                level = match.group(1)
                title = match.group(2).strip()
                return {"level": level, "title": title}
        return None

    def split_articles(self) -> List[ArticleBlock]:
        """
        切分条款并保留父级上下文
        使用正则表达式 ^(\d+\.\d+\.\d+) 作为锚点
        """
        lines = self.content.split('\n')
        article_blocks = []
        current_hierarchy = []  # 当前标题层级栈

        i = 0
        while i < len(lines):
            line = lines[i]

            # 检查是否是章节标题
            hierarchy_info = self._extract_hierarchy(line)
            if hierarchy_info:
                level = hierarchy_info["level"]
                title = hierarchy_info["title"]

                # 更新层级栈：移除同级或下级标题
                level_depth = len(level.split('.'))
                current_hierarchy = [
                    h for h in current_hierarchy
                    if len(h["level"].split('.')) < level_depth
                ]
                current_hierarchy.append({"level": level, "title": title})
                i += 1
                continue

            # 检查是否是条款编号（如 4.2.3）
            article_match = re.match(r'^(\d+\.\d+\.\d+)\s*(.+)$', line.strip())
            if article_match:
                article_id = article_match.group(1)
                article_start_content = article_match.group(2)

                # 收集条款内容（直到下一个条款或章节）
                article_content = [article_start_content]
                i += 1

                while i < len(lines):
                    next_line = lines[i].strip()

                    # 如果遇到下一个条款或章节，停止收集
                    if (re.match(r'^(\d+\.\d+\.\d+)', next_line) or
                            re.match(r'^#\s*\d+', next_line) or
                            self._extract_hierarchy(next_line)):
                        break

                    if next_line:  # 跳过空行
                        article_content.append(next_line)
                    i += 1

                # 构建父级层级信息
                parent_hierarchy = [
                    f'{h["level"]} {h["title"]}'
                    for h in current_hierarchy
                ]

                # 构建完整上下文
                full_context = '\n'.join(parent_hierarchy) + '\n' + '\n'.join(article_content)

                article_block = ArticleBlock(
                    article_id=article_id,
                    content='\n'.join(article_content),
                    parent_hierarchy=parent_hierarchy,
                    full_context=full_context,
                    metadata={"file_path": self.file_path}
                )
                article_blocks.append(article_block)
                continue

            i += 1

        self.article_blocks = article_blocks
        return article_blocks

    def extract_tables(self) -> List[TableRule]:
        """
        提取表格并转换为条件列表
        支持 HTML 表格和 Markdown 表格
        """
        table_rules = []

        # 查找 HTML 表格
        soup = BeautifulSoup(self.content, 'html.parser')
        html_tables = soup.find_all('table')

        for table in html_tables:
            # 查找表格编号（通常在表格前或标题中）
            table_id = self._find_table_id(table)

            # 解析表格
            conditions = self._parse_table_to_conditions(table)

            # 生成逻辑树
            logic_tree = self._generate_logic_tree(conditions)

            table_rule = TableRule(
                table_id=table_id,
                conditions=conditions,
                logic_tree=logic_tree
            )
            table_rules.append(table_rule)

        # 查找 Markdown 表格（文本格式）
        markdown_tables = self._extract_markdown_tables()
        for table_data in markdown_tables:
            table_id = table_data.get("id", "未知表格")
            conditions = self._parse_markdown_table_to_conditions(table_data)
            logic_tree = self._generate_logic_tree(conditions)

            table_rule = TableRule(
                table_id=table_id,
                conditions=conditions,
                logic_tree=logic_tree
            )
            table_rules.append(table_rule)

        return table_rules

    def _find_table_id(self, table_element) -> str:
        """查找表格编号"""
        # 在表格前查找"表X.X.X"格式
        prev_text = table_element.find_previous(string=True)
        if prev_text:
            match = re.search(r'表(\d+\.\d+\.\d+)', str(prev_text))
            if match:
                return f"表{match.group(1)}"
        return "未知表格"

    def _parse_table_to_conditions(self, table_element) -> List[Dict[str, Any]]:
        """将 HTML 表格解析为条件列表"""
        conditions = []
        rows = table_element.find_all('tr')

        if len(rows) < 2:
            return conditions

        # 第一行是表头
        headers = [th.get_text(strip=True) for th in rows[0].find_all(['th', 'td'])]

        # 后续行是数据
        for row in rows[1:]:
            cells = [td.get_text(strip=True) for td in row.find_all(['td', 'th'])]
            if len(cells) == len(headers):
                condition = dict(zip(headers, cells))
                conditions.append(condition)

        return conditions

    def _extract_markdown_tables(self) -> List[Dict[str, Any]]:
        """提取 Markdown 格式的表格"""
        tables = []
        lines = self.content.split('\n')

        i = 0
        while i < len(lines):
            line = lines[i].strip()

            # 查找表格编号
            table_id_match = re.search(r'表(\d+\.\d+\.\d+)', line)
            if table_id_match:
                table_id = f"表{table_id_match.group(1)}"

                # 查找表格内容（通常以 | 开头）
                table_lines = []
                j = i + 1
                while j < len(lines) and (lines[j].strip().startswith('|') or not lines[j].strip()):
                    if lines[j].strip():
                        table_lines.append(lines[j])
                    j += 1

                if table_lines:
                    tables.append({
                        "id": table_id,
                        "lines": table_lines
                    })
                i = j
            else:
                i += 1

        return tables

    def _parse_markdown_table_to_conditions(self, table_data: Dict) -> List[Dict[str, Any]]:
        """解析 Markdown 表格为条件列表"""
        conditions = []
        lines = table_data["lines"]

        if len(lines) < 2:
            return conditions

        # 解析表头
        headers = [h.strip() for h in lines[0].split('|')[1:-1]]

        # 解析数据行
        for line in lines[2:]:  # 跳过分隔行
            cells = [c.strip() for c in line.split('|')[1:-1]]
            if len(cells) == len(headers):
                condition = dict(zip(headers, cells))
                conditions.append(condition)

        return conditions

    def _generate_logic_tree(self, conditions: List[Dict[str, Any]]) -> str:
        """生成决策树或逻辑表达式"""
        logic_rules = []

        for condition in conditions:
            # 识别条件变量和目标属性
            # 假设最后一个键是目标属性，其他是条件变量
            keys = list(condition.keys())
            if len(keys) >= 2:
                target_attr = keys[-1]
                condition_vars = keys[:-1]

                # 构建 IF-THEN 规则
                if_parts = []
                for var in condition_vars:
                    value = condition[var]
                    if_parts.append(f"{var}={value}")

                then_part = f"{target_attr}={condition[target_attr]}"
                rule = f"IF {' AND '.join(if_parts)} THEN {then_part}"
                logic_rules.append(rule)

        return '\n'.join(logic_rules)


class InfoExtractor:
    """使用 LLM 进行信息抽取"""

    def __init__(self, api_key: str, api_base: str, model: str = "gpt-4-turbo-preview"):
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=api_base
        )
        self.model = model
        self.extraction_prompt = self._load_extraction_prompt()

    def _load_extraction_prompt(self) -> str:
        """加载信息抽取提示词"""
        # 尝试从文件加载
        script_dir = Path(__file__).parent
        prompt_file = script_dir / "prompts" / "extract_constraints.txt"
        
        if prompt_file.exists():
            try:
                with open(prompt_file, 'r', encoding='utf-8') as f:
                    return f.read()
            except Exception as e:
                print(f"警告: 读取 prompt 文件失败: {e}，使用默认 prompt")
        
        # 如果文件不存在或读取失败，使用默认 prompt
        return """你是一个建筑规范专家。请从以下规范条款中提取实体、属性和约束规则。

输出格式为JSON数组。

输入条款：
"{content}"

输出要求：
1. 提取建筑对象（Object）。
2. 提取属性（Attribute）。
3. 提取约束（Constraint），包含运算符、数值、单位和强弱等级（应/宜）。

期望输出格式：
[
  {{
    "object": "普通办公室",
    "attribute": "人均使用面积",
    "constraint": {{
      "operator": ">=",
      "value": 6,
      "unit": "m2",
      "strictness": "应"
    }}
  }},
  {{
    "object": "单间办公室",
    "attribute": "使用面积",
    "constraint": {{
      "operator": ">=",
      "value": 10,
      "unit": "m2",
      "strictness": "宜"
    }}
  }}
]

请只输出JSON数组，不要输出其他内容。"""

    async def extract_from_article(self, article_block: ArticleBlock) -> List[ExtractedInfo]:
        """从条款块中提取信息"""
        prompt = self.extraction_prompt.format(content=article_block.full_context)

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是一个专业的建筑规范信息抽取专家，擅长从规范文本中提取结构化信息。请严格按照JSON格式输出，不要添加任何解释性文字。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                response_format={"type": "json_object"} if "json" in self.model.lower() else None
            )

            content = response.choices[0].message.content.strip()

            # 清理响应内容，移除可能的 markdown 代码块标记
            if content.startswith("```json"):
                content = content[7:]
            elif content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

            # 尝试解析 JSON
            extracted_data = None
            try:
                # 方法1: 直接解析
                extracted_data = json.loads(content)
            except json.JSONDecodeError:
                # 方法2: 查找 JSON 数组
                json_match = re.search(r'\[[\s\S]*\]', content)
                if json_match:
                    try:
                        extracted_data = json.loads(json_match.group(0))
                    except json.JSONDecodeError:
                        pass
                
                # 方法3: 查找 JSON 对象中的 results 或 data 字段
                if extracted_data is None:
                    obj_match = re.search(r'\{[\s\S]*\}', content)
                    if obj_match:
                        try:
                            temp_obj = json.loads(obj_match.group(0))
                            if "results" in temp_obj:
                                extracted_data = temp_obj["results"]
                            elif "data" in temp_obj:
                                extracted_data = temp_obj["data"]
                        except json.JSONDecodeError:
                            pass

            if extracted_data is None:
                raise ValueError("无法解析JSON响应")

            # 转换为 ExtractedInfo 对象列表
            results = []
            if isinstance(extracted_data, list):
                for item in extracted_data:
                    if isinstance(item, dict):
                        # 验证必要字段
                        if "object" in item and "attribute" in item and "constraint" in item:
                            results.append(ExtractedInfo(
                                object=item.get("object", ""),
                                attribute=item.get("attribute", ""),
                                constraint=item.get("constraint", {})
                            ))
            elif isinstance(extracted_data, dict):
                # 如果是单个对象，转换为列表
                if "object" in extracted_data and "attribute" in extracted_data:
                    results.append(ExtractedInfo(
                        object=extracted_data.get("object", ""),
                        attribute=extracted_data.get("attribute", ""),
                        constraint=extracted_data.get("constraint", {})
                    ))
                # 或者检查是否有 results 字段
                elif "results" in extracted_data:
                    for item in extracted_data["results"]:
                        if isinstance(item, dict) and "object" in item:
                            results.append(ExtractedInfo(
                                object=item.get("object", ""),
                                attribute=item.get("attribute", ""),
                                constraint=item.get("constraint", {})
                            ))

            return results

        except Exception as e:
            print(f"提取信息时出错 (条款 {article_block.article_id}): {e}")
            # 打印前200个字符用于调试
            try:
                content_preview = response.choices[0].message.content[:200] if 'response' in locals() else "无响应内容"
                print(f"响应内容预览: {content_preview}...")
            except:
                pass
            return []

    async def extract_batch(self, article_blocks: List[ArticleBlock],
                            max_concurrent: int = 10) -> Dict[str, List[ExtractedInfo]]:
        """批量提取信息"""
        results = {}

        # 创建信号量限制并发数
        semaphore = asyncio.Semaphore(max_concurrent)

        async def extract_with_semaphore(block):
            async with semaphore:
                return block.article_id, await self.extract_from_article(block)

        # 创建所有任务
        tasks = [extract_with_semaphore(block) for block in article_blocks]

        # 执行所有任务并显示进度
        for coro in tqdm(asyncio.as_completed(tasks), total=len(tasks), desc="提取信息"):
            article_id, extracted = await coro
            results[article_id] = extracted

        return results


def process_markdown_files(input_dir: str, output_dir: str,
                           api_key: str, api_base: str,
                           direct_to_input: bool = False):
    """
    处理 Markdown 文件夹中的所有文件

    Args:
        input_dir: 输入文件夹路径（如 "test_0114-2/input/md"）
        output_dir: 输出文件夹路径
        api_key: LLM API Key
        api_base: LLM API Base URL
        direct_to_input: 如果为 True，直接生成 GraphRAG 格式的 JSON 到 input 目录，跳过中间文件
    """
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 查找所有 Markdown 文件
    md_files = list(input_path.glob("*.md"))

    print(f"找到 {len(md_files)} 个 Markdown 文件")

    # 初始化 LLM 提取器（如果提供了 API Key）
    extractor = None
    if api_key:
        extractor = InfoExtractor(api_key, api_base)

    all_results = {}

    for md_file in md_files:
        print(f"\n处理文件: {md_file.name}")

        # 解析 Markdown 文件
        parser = MarkdownParser(str(md_file))

        # 1. 切分条款
        print("  切分条款...")
        article_blocks = parser.split_articles()
        print(f"  找到 {len(article_blocks)} 个条款")

        if direct_to_input:
            # 模式：生成中间文件到 input 目录，同时生成 GraphRAG 格式文件
            
            # 1. 保存条款切分结果到 input 目录
            articles_output = input_path / f"{md_file.stem}_articles.json"
            print(f"  保存条款切分结果到: {articles_output}")
            with open(articles_output, 'w', encoding='utf-8') as f:
                json.dump([asdict(block) for block in article_blocks], f,
                          ensure_ascii=False, indent=2)
            
            # 2. 使用 LLM 提取信息（如果提供了 API Key）
            extracted_info = {}
            if extractor and article_blocks:
                print("  使用 LLM 提取信息...")
                extracted_info = asyncio.run(
                    extractor.extract_batch(article_blocks, max_concurrent=10)
                )
                
                # 保存提取结果到 input 目录
                extraction_output = input_path / f"{md_file.stem}_extracted.json"
                print(f"  保存提取结果到: {extraction_output}")
                with open(extraction_output, 'w', encoding='utf-8') as f:
                    # 转换为可序列化格式
                    serializable_results = {}
                    for article_id, info_list in extracted_info.items():
                        serializable_results[article_id] = [
                            asdict(info) for info in info_list
                        ]
                    json.dump(serializable_results, f, ensure_ascii=False, indent=2)
            
            # 3. 转换为 GraphRAG 格式并保存到 input 目录
            print("  转换为 GraphRAG 格式...")
            graphrag_docs = []
            for block in article_blocks:
                doc = {
                    "text": block.full_context,  # 使用包含父级上下文的完整文本
                    "title": f"条款 {block.article_id}",
                    "id": block.article_id,
                }
                # 添加元数据
                if block.parent_hierarchy:
                    doc["parent_hierarchy"] = block.parent_hierarchy
                if block.metadata:
                    doc["metadata"] = block.metadata
                
                graphrag_docs.append(doc)
            
            # 生成输出文件名（保持原文件名，只改扩展名）
            output_filename = md_file.stem + ".json"
            output_file = input_path / output_filename
            
            # 保存 GraphRAG 格式的 JSON
            print(f"  保存 GraphRAG 格式到: {output_file}")
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(graphrag_docs, f, ensure_ascii=False, indent=2)
            
            print(f"  [OK] 处理完成！共 {len(graphrag_docs)} 个文档")
            all_results[md_file.name] = {
                "articles": len(article_blocks),
                "graphrag_docs": len(graphrag_docs),
                "extracted_items": sum(len(v) for v in extracted_info.values()) if extracted_info else 0
            }
        else:
            # 原有逻辑：保存中间文件
            # 保存条款切分结果
            articles_output = output_path / f"{md_file.stem}_articles.json"
            with open(articles_output, 'w', encoding='utf-8') as f:
                json.dump([asdict(block) for block in article_blocks], f,
                          ensure_ascii=False, indent=2)

            # 2. 提取表格
            print("  提取表格...")
            table_rules = parser.extract_tables()
            print(f"  找到 {len(table_rules)} 个表格")

            # 保存表格规则
            tables_output = output_path / f"{md_file.stem}_tables.json"
            with open(tables_output, 'w', encoding='utf-8') as f:
                json.dump([asdict(rule) for rule in table_rules], f,
                          ensure_ascii=False, indent=2)

            # 3. 信息抽取
            if article_blocks and extractor:
                print("  使用 LLM 提取信息...")
                extracted_info = asyncio.run(
                    extractor.extract_batch(article_blocks, max_concurrent=10)
                )

                # 保存提取结果
                extraction_output = output_path / f"{md_file.stem}_extracted.json"
                with open(extraction_output, 'w', encoding='utf-8') as f:
                    # 转换为可序列化格式
                    serializable_results = {}
                    for article_id, info_list in extracted_info.items():
                        serializable_results[article_id] = [
                            asdict(info) for info in info_list
                        ]
                    json.dump(serializable_results, f, ensure_ascii=False, indent=2)

                all_results[md_file.name] = {
                    "articles": len(article_blocks),
                    "tables": len(table_rules),
                    "extracted_items": sum(len(v) for v in extracted_info.values())
                }

    # 保存处理摘要
    if direct_to_input:
        # 直接输出模式下，摘要也保存到 input 目录
        summary_output = input_path / "processing_summary.json"
        with open(summary_output, 'w', encoding='utf-8') as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\n处理完成！所有文件已保存到: {input_dir}")
        print("\n生成的文件:")
        for md_file in md_files:
            print(f"  - {md_file.stem}_articles.json")
            if extractor:
                print(f"  - {md_file.stem}_extracted.json")
            print(f"  - {md_file.stem}.json (GraphRAG 格式)")
        print("\n下一步: 运行 uv run graphrag index --root . 生成知识库")
    else:
        summary_output = output_path / "processing_summary.json"
        with open(summary_output, 'w', encoding='utf-8') as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\n处理完成！结果保存在: {output_dir}")


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv

    # 加载环境变量（从当前目录和父目录）
    script_dir = Path(__file__).parent
    print('script_dir----', script_dir)
    load_dotenv(script_dir / ".env")
    load_dotenv(script_dir.parent / ".env")  # 也尝试父目录

    # 配置参数 - 使用脚本所在目录作为基准
    INPUT_DIR = str(script_dir / "input")  # Markdown 文件所在目录
    OUTPUT_DIR = str(script_dir / "processed")
    API_BASE = "https://api.agicto.cn/v1"
    
    # 默认直接输出到 input 目录（生成中间文件 + GraphRAG 格式文件）
    DIRECT_TO_INPUT = True
    
    # 从环境变量读取 API Key（需要 LLM 提取时使用）
    API_KEY = os.getenv("GRAPHRAG_API_KEY", "")
    
    # 如果环境变量中没有，尝试从 settings.yaml 读取
    if not API_KEY:
        settings_file = script_dir / "settings.yaml"
        if settings_file.exists():
            try:
                with open(settings_file, 'r', encoding='utf-8') as f:
                    settings = yaml.safe_load(f)
                    # 尝试从 models.default_chat_model.api_key 读取
                    if settings and "models" in settings:
                        default_model = settings["models"].get("default_chat_model", {})
                        api_key_from_yaml = default_model.get("api_key", "")
                        # 如果是环境变量引用 ${GRAPHRAG_API_KEY}，尝试读取环境变量
                        if api_key_from_yaml.startswith("${") and api_key_from_yaml.endswith("}"):
                            env_var_name = api_key_from_yaml[2:-1]
                            API_KEY = os.getenv(env_var_name, "")
                        elif api_key_from_yaml:
                            API_KEY = api_key_from_yaml
                        
                        # 读取 api_base
                        api_base_from_yaml = default_model.get("api_base", "")
                        if api_base_from_yaml:
                            API_BASE = api_base_from_yaml
            except Exception as e:
                print(f"警告: 读取 settings.yaml 时出错: {e}")
    
    # 检查输入目录
    if not os.path.exists(INPUT_DIR):
        print(f"错误: 找不到输入目录 {INPUT_DIR}")
        print(f"请确保在 {script_dir} 目录下有 input 文件夹，且包含 .md 文件")
        exit(1)
    
    # 如果直接输出到 input 目录，需要 API Key 来生成 extracted 文件
    if DIRECT_TO_INPUT and not API_KEY:
        print("警告: 未设置 API Key，将跳过 LLM 信息提取步骤")
        print("生成的 *_extracted.json 文件将为空")
        print("如需提取信息，请设置 API Key:\n")
        print("1. 设置环境变量 GRAPHRAG_API_KEY")
        print("2. 在 settings.yaml 中配置 models.default_chat_model.api_key")
        print("3. 创建 .env 文件并设置 GRAPHRAG_API_KEY\n")
        # 继续执行，但不进行 LLM 提取
        extractor = None
    elif not DIRECT_TO_INPUT and not API_KEY:
        print("错误: 无法获取 API Key")
        print("请通过以下方式之一设置:")
        print("1. 设置环境变量 GRAPHRAG_API_KEY")
        print("2. 在 settings.yaml 中配置 models.default_chat_model.api_key")
        print("3. 创建 .env 文件并设置 GRAPHRAG_API_KEY")
        exit(1)
    
    print(f"输入目录: {INPUT_DIR}")
    if DIRECT_TO_INPUT:
        print(f"模式: 生成中间文件 + GraphRAG 格式 JSON 到 input 目录")
        print("将生成以下文件到 input 目录:")
        print("  - *_analyzed_articles.json (条款切分结果)")
        if API_KEY:
            print("  - *_analyzed_extracted.json (LLM 提取的信息)")
        print("  - *_analyzed.json (GraphRAG 格式，用于索引)")
        if API_KEY:
            print(f"API Base: {API_BASE}")
            print(f"API Key: {'*' * min(len(API_KEY), 10)}... (已设置)\n")
        else:
            print("（未设置 API Key，将跳过 LLM 信息提取）\n")
    else:
        print(f"输出目录: {OUTPUT_DIR}")
        print(f"API Base: {API_BASE}")
        print(f"API Key: {'*' * min(len(API_KEY), 10)}... (已设置)\n")

    process_markdown_files(INPUT_DIR, OUTPUT_DIR, API_KEY, API_BASE, direct_to_input=DIRECT_TO_INPUT)