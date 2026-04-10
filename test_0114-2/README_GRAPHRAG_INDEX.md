# GraphRAG 知识图谱生成流程说明

## 当前状态

✅ **已完成**：
1. 预处理脚本已运行，生成了 `articles.json` 文件（包含父级上下文）
2. 转换脚本已运行，将 `articles.json` 转换为 GraphRAG 格式
3. `settings.yaml` 已配置为使用 JSON 输入格式

## 文件说明

### 输入文件（`input/` 目录）
- `安全防范工程技术标准_analyzed.json` - 507 个文档（条款）
- `厂房建筑模数协调标准_analyzed.json` - 121 个文档（条款）

每个文档包含：
- `text`: 包含父级上下文的完整条款文本（如 "1 总 则\n条款内容..."）
- `title`: 条款标题（如 "条款 1.0.1"）
- `id`: 条款编号（如 "1.0.1"）
- `parent_hierarchy`: 父级标题层级数组
- `metadata`: 元数据（文件路径等）

### 配置文件
- `settings.yaml` 已配置：
  - `file_type: json`
  - `file_pattern: '.*\.json$'`
  - `text_column: text`
  - `title_column: title`

## 运行 GraphRAG 索引

现在可以直接运行 GraphRAG 索引命令：

```bash
cd E:\graphrag\graphrag-2.7.0\test_0114-2
uv run graphrag index --root .
```

## 预期结果

运行索引后，GraphRAG 将：
1. 读取 `input/` 目录下的 JSON 文件
2. 使用 `extract_graph_new.txt` prompt 提取实体和关系
3. 保留父级上下文信息（因为 `text` 字段包含完整的父级标题）
4. 生成知识图谱，包含：
   - 实体：Norm, Article, Object, Attribute, Constraint, ExternalStandard
   - 关系：实体之间的关系
   - 社区报告：相关实体的聚类和总结

## 注意事项

1. **父级上下文已保留**：每个文档的 `text` 字段都包含完整的父级标题层级，例如：
   ```
   "1 总 则\n条款内容..."
   "4 建筑设计\n4.2 办公用房\n条款内容..."
   ```
   这样 GraphRAG 在提取实体时能够正确识别上下文。

2. **表格处理**：如果文档中包含表格，GraphRAG 会使用优化后的 prompt 进行语义解构。

3. **约束规则提取**：GraphRAG 会使用 `extract_graph_new.txt` 中优化的 prompt 提取完整的约束信息（运算符、数值、单位、强度、条件）。

## 如果遇到问题

1. **检查 API Key**：确保 `GRAPHRAG_API_KEY` 环境变量已设置
2. **检查文件格式**：确认 JSON 文件格式正确（数组格式）
3. **查看日志**：检查 `logs/` 目录下的日志文件

## 后续步骤

索引完成后，可以使用以下命令进行查询：
- `graphrag query local --root . --query "你的问题"`
- `graphrag query global --root . --query "你的问题"`


