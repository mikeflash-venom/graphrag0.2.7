# new_test6 参数配置与 Prompt 确认清单

## 一、settings.yaml 参数总览

### 1. 模型 (models)
| 参数 | 值 | 说明 |
|------|-----|------|
| default_chat_model | type: chat, provider: openai (硅基流动), model: Qwen/Qwen3-32B | 对话/抽取/报告生成 |
| default_embedding_model | type: embedding, model: Qwen/Qwen3-Embedding-4B | 向量与检索 |

### 2. 输入 (input)
| 参数 | 值 |
|------|-----|
| base_dir | input |
| file_type | json |
| file_pattern | `.*(_md\|_extracted_flat)\.json$` |
| text_column | text |
| title_column | title |

### 3. 分块 (chunks)
| 参数 | 值 |
|------|-----|
| size | 1200 |
| overlap | 100 |
| group_by_columns | [id] |

### 4. 输出与存储
| 项 | type | base_dir / 说明 |
|----|------|-----------------|
| output | file | output |
| cache | file | cache |
| reporting | file | logs |
| vector_store | lancedb | db_uri: output\\lancedb, container_name: default |

### 5. 工作流 (索引阶段)
| 配置块 | 使用模型 | Prompt 路径 | 其他 |
|--------|----------|-------------|------|
| embed_text | default_embedding_model | - | vector_store_id: default_vector_store |
| extract_graph | default_chat_model | **prompts/extract_graph.txt** | entity_types: [facility, clause, document, requirement, component], max_gleanings: 1 |
| summarize_descriptions | default_chat_model | **prompts/summarize_descriptions.txt** | max_length: 500 |
| extract_graph_nlp | - | - | extractor_type: regex_english, async_mode: threaded |
| cluster_graph | - | - | max_cluster_size: 10 |
| extract_claims | enabled: **false** | prompts/extract_claims.txt | - |
| **community_reports** | default_chat_model | **graph_prompt**: prompts/community_report_graph.txt<br>**text_prompt**: prompts/community_report_text.txt | max_length: 2000, max_input_length: 8000 |
| embed_graph | enabled: false | - | - |
| umap | enabled: false | - | - |

### 6. 查询 (query)
| 搜索方式 | chat_model | embedding_model | Prompt 路径 |
|----------|------------|-----------------|-------------|
| local_search | default_chat_model | default_embedding_model | **prompts/local_search_system_prompt.txt**；top_k_entities: 60, top_k_relationships: 60, max_context_tokens: 24000 |
| **global_search** | default_chat_model | - | **map_prompt**: prompts/global_search_map_system_prompt.txt<br>**reduce_prompt**: prompts/global_search_reduce_system_prompt.txt<br>**knowledge_prompt**: prompts/global_search_knowledge_system_prompt.txt |
| drift_search | default_chat_model | default_embedding_model | **prompt**: prompts/drift_search_system_prompt.txt<br>**reduce_prompt**: prompts/drift_reduce_prompt.txt |
| basic_search | default_chat_model | default_embedding_model | **prompts/basic_search_system_prompt.txt** |

---

## 二、Prompt 文件存在性检查

**根目录**：`new_test6/`（即 settings.yaml 所在目录）。  
所有路径均相对于该目录，例如 `prompts/xxx.txt` = `new_test6/prompts/xxx.txt`。

| settings 中的路径 | 是否存在 | 说明 |
|-------------------|----------|------|
| prompts/extract_graph.txt | ✅ 有（已从 new_test3 复制） | 索引阶段「实体/关系抽取」 |
| prompts/summarize_descriptions.txt | ✅ 有（已从 new_test3 复制） | 索引阶段「描述摘要」 |
| prompts/extract_claims.txt | ❌ 缺失 | extract_claims.enabled=false，当前不参与索引，不影响 |
| prompts/community_report_graph.txt | ✅ 有 | 索引阶段社区报告（图） |
| prompts/community_report_text.txt | ✅ 有 | 索引阶段社区报告（文本） |
| prompts/local_search_system_prompt.txt | ❌ **缺失** | 查询时若用 local_search，会回退到框架默认 prompt |
| prompts/global_search_map_system_prompt.txt | ✅ 有 | Global 搜索 Map 阶段 |
| prompts/global_search_reduce_system_prompt.txt | ✅ 有 | Global 搜索 Reduce 阶段 |
| prompts/global_search_knowledge_system_prompt.txt | ✅ 有 | Global 知识约束（仅在 allow_general_knowledge=True 时拼入 reduce） |
| prompts/drift_search_system_prompt.txt | ❌ 缺失 | 使用 drift_search 时回退默认 |
| prompts/drift_reduce_prompt.txt | ❌ 缺失 | 使用 drift_search 时回退默认 |
| prompts/basic_search_system_prompt.txt | ❌ 缺失 | 使用 basic_search 时回退默认 |

**结论**：  
- **索引**：`extract_graph.txt` 与 `summarize_descriptions.txt` 已就绪，在 `new_test6` 下执行 `graphrag index --root .` 可正常跑通索引。  
- **查询**：当前已有 7 个 prompt 文件（见下），覆盖 **global_search** 与索引；若使用 local / drift / basic search，建议从 new_test3 复制对应 prompt，否则使用框架默认。

---

## 三、new_test6 下已有的 7 个 Prompt 内容要点

### 1. prompts/extract_graph.txt
- **用途**：索引阶段从文本中抽取实体与关系（entity_types: facility, clause, document, requirement, component）。
- **占位符**：{entity_types}, {input_text}, {tuple_delimiter}, {record_delimiter}, {completion_delimiter}。
- **说明**：内容与 new_test3 一致，面向中国工程/建筑规范语料。

### 2. prompts/summarize_descriptions.txt
- **用途**：索引阶段对同一实体/实体组的多个描述做综合摘要，限制长度。
- **占位符**：{entity_name}, {description_list}, {max_length}。

### 3. prompts/community_report_graph.txt
- **用途**：索引时根据「实体+关系」生成社区报告（图策略）。
- **约束**：  
  - 仅引用输入中**明确出现**的规范/条款，不得添加 MH5013、GJB3502、GB50157 或英文标准名。  
  - 报告全文及规范名**仅用中文**，不用 "Clause X.X.X"。  
- **占位符**：`{input_text}`, `{max_report_length}`。

### 4. prompts/community_report_text.txt
- **用途**：索引时根据文本生成社区报告（文本策略）。
- **约束**：与 graph 版一致（仅引用输入内规范、仅中文、不添加图谱外标准）。
- **占位符**：`{input_text}`, `{max_report_length}`。

### 5. prompts/global_search_map_system_prompt.txt
- **用途**：Global 搜索第一步，对每批 community reports 生成要点（JSON）。
- **约束**：  
  - 仅引用数据表中出现的规范；禁止 MH5013、GJB3502、GB50157；若表中出现英文 "Clause"/MH5013/GJB3502 也不得写入要点。  
  - 描述与规范名**仅中文**。  
  - 数值对应条文：问某一具体条文/对象时，仅用该条文对应数值。  
- **占位符**：`{context_data}`, `{max_length}`。

### 6. prompts/global_search_reduce_system_prompt.txt
- **用途**：Global 搜索第二步，合并各 analyst 要点为最终回答。
- **约束**：  
  - 仅引用分析师报告中出现的规范；不得添加 MH5013、GJB3502、GB50157 或英文标题；**即使报告中出现上述内容也不得写入最终答案**。  
  - 问「建筑通向停机坪的出口」时，只引用 建筑防火通用规范/建筑设计防火规范 **条款 2.2.12**。  
  - 全文及规范名**仅中文**，不用 "Clause"。  
- **占位符**：`{report_data}`, `{response_type}`, `{max_length}`。

### 7. prompts/global_search_knowledge_system_prompt.txt
- **用途**：仅在 `allow_general_knowledge=True` 时拼入 reduce 的 system prompt；当前代码中该开关为 False，故**当前未参与**实际请求。
- **约束**：与 reduce 一致——仅引用数据集中规范、仅中文、不添加 MH5013/GJB3502/GB50157。

---

## 四、建议操作

1. **若要在 new_test6 下完整跑通索引**：  
   `extract_graph.txt` 与 `summarize_descriptions.txt` 已就绪，直接在 new_test6 目录下执行：  
   `graphrag index --root .` 即可。

2. **若会使用 local_search / drift_search / basic_search**：  
   可从 new_test3 复制对应 prompt，保证行为与 new_test3 一致且可调：  
   - local_search_system_prompt.txt  
   - drift_search_system_prompt.txt  
   - drift_reduce_prompt.txt  
   - basic_search_system_prompt.txt  

3. **当前以 global_search 为主**：  
   new_test6 的 global 与索引相关 prompt 已齐且约束一致（仅图谱内规范、中文、停机坪出口用 2.2.12），无需再改；索引可正常执行，查询以 global_search 为主即可。

---

*文档由配置与 prompt 检查生成，便于统一核对 new_test6 的参数与 prompt。*
