# new_test2：从 MD 生成 _extracted.json

## 作用

- 读取 `input` 目录下的 **.md** 文件（如规范正文）。
- 按条款号（如 1.0.1、2.5.7）切分条文，调用 LLM 抽取「对象 / 属性 / 约束」。Prompt 已尽量让每条有内容（适用范围、原则性条款也概括为至少一条），减少空条款。
- 将结果写入同目录下的 **`<原md文件名>_extracted.json`**，格式与 new_test1 的 _extracted.json 一致。

## 环境

- Python 3.8+
- `openai`（`pip install openai`，或使用项目已有环境）。
- 硅基流动（或其它 OpenAI 兼容）API：需配置 **API Key**。

## 配置 API Key

任选其一：

1. 环境变量：`GRAPHRAG_API_KEY` 或 `OPENAI_API_KEY`
2. 在 new_test2 或项目根目录的 **.env** 中写：`GRAPHRAG_API_KEY=你的key`
3. 命令行：`python md_to_extracted.py --api-key 你的key`

可选：`API_BASE`、`EXTRACT_MODEL`、`EXTRACT_TIMEOUT`（默认 120 秒）、`EXTRACT_RETRIES`（解析失败重试次数，默认 1）、`EXTRACT_WORKERS`（并发数，默认 5）。命令行可加 `--workers 10` 提高并发（注意 API 限流）。

## 运行

在 **new_test2** 目录下执行（默认 5 个并发，显著缩短总耗时）：

```bash
cd E:\graphrag\graphrag_0209\graphrag-2.7.0\new_test2
python md_to_extracted.py
```

提高并发（例如 10）以进一步加速（若 API 不限流）：

```bash
python md_to_extracted.py --workers 10
```

指定 input 目录（默认 `new_test2/input`）：

```bash
python md_to_extracted.py --input "E:\graphrag\graphrag_0209\graphrag-2.7.0\new_test2\input"
```

## 输出

- 每个 `xxx.md` 会生成同目录下的 **`xxx_extracted.json`**（按条款号嵌套：`{"1.0.1": [...], "1.0.2": [...]}`）。
- 若需 **`xxx_extracted_flat.json`**（供 GraphRAG 按 id/title/text 加载），在 new_test2 下执行：
  ```bash
  python extracted_to_flat.py
  ```
  会读取同目录 input 下的每个 `*_extracted.json`，生成对应的 `*_extracted_flat.json`，**保证两者内容一致，仅格式不同**。

### 为什么 _extracted.json 和 _extracted_flat.json “内容不一样”？

- **格式本来就不一样**（设计如此）：
  - **xxx_extracted.json**：`{ "1.0.1": [ { "object", "attribute", "constraint" }, ... ], "1.0.2": [...] }`，按条款聚合，便于查看/编辑。
  - **xxx_extracted_flat.json**：`[ { "id": "extracted_1.0.1", "title": "条款 1.0.1", "text": "# 条款 1.0.1\n\n对象：…；属性：…；约束：…" }, ... ]`，列表形式，供 GraphRAG 当作文档加载。
- **若“事实内容”不一致**（例如条款 1.0.3 在 extracted 里有 7 条、在 flat 里没有或条数不同）：
  - 多半是 **flat 不是从当前这份 extracted 生成的**。例如在 new_test1 里运行 `prepare_input_json.py` 会读 **new_test1/input** 下的 _extracted.json；而 new_test2 的 _extracted.json 是 md_to_extracted.py 新生成的，两者不是同一份数据。
  - **做法**：在 new_test2 下先跑 `python md_to_extracted.py` 生成 _extracted.json，再跑 `python extracted_to_flat.py`，这样 flat 一定由当前 new_test2 的 extracted 生成，内容一致。

### 为什么 new_test2 的 xxx_extracted_flat.json 比 new_test1 的少、还不一样？

- **条数少**：new_test2 的 `extracted_to_flat.py` **默认只输出有抽取内容的条款**（空条款不写进 flat），所以条目数 = 有内容的条款数。new_test1 的 `prepare_input_json.py` 是**每条条款都输出**（包括 0 条抽取的），所以 new_test1 的 flat 条目数 = 全部条款数（例如 211），其中很多条是空 "text"（只有 `# 条款 x.x.x\n\n`）。  
  若你希望 new_test2 的 flat **条数与 new_test1 一致**（每条条款都有一项），可加参数：  
  `python extracted_to_flat.py --include-empty`
- **内容不一样**：两边 flat 的来源不同——new_test1 的 flat 来自 **new_test1/input** 下的 _extracted.json（可能是别的流程或历史版本），new_test2 的 flat 来自 **new_test2/input** 下的 _extracted.json（由 `md_to_extracted.py` 从 .md 现抽）。同一份规范、不同抽取或不同版本，内容自然可能不同。  
  若要以 new_test2 为准，只用 new_test2 的 extracted + flat 即可。
