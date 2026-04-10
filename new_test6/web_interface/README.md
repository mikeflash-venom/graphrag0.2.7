# GraphRAG 建筑知识图谱 - 可视化查询界面

将 `uv run graphrag query --root . --method local --query "问题"` 做成 Web 界面，在浏览器中输入问题即可得到答案。

## 使用前准备

1. **安装 Web 依赖**（在仓库根目录执行一次）：
   ```powershell
   cd E:\graphrag\graphrag_0209\graphrag-2.7.0
   uv sync --group web
   ```
2. 已在 **new_test6** 目录下完成索引：`uv run graphrag index --root .`
3. 本机已安装 `uv`，且 `uv run graphrag` 可在仓库根目录下正常运行

## 启动方式

在 **PowerShell** 中任选一种方式：

**方式一：在仓库根目录用 uv 运行（推荐）**

```powershell
cd E:\graphrag\graphrag_0209\graphrag-2.7.0
uv run python new_test6/web_interface/app.py
```

**方式二：先进入 web_interface 再运行**

```powershell
cd E:\graphrag\graphrag_0209\graphrag-2.7.0\new_test6\web_interface
python app.py
```

或使用 uvicorn：

```powershell
cd E:\graphrag\graphrag_0209\graphrag-2.7.0\new_test6\web_interface
uv run uvicorn app:app --host 0.0.0.0 --port 8080
```

启动后终端会提示：`Starting server on http://0.0.0.0:8080`

## 访问界面

浏览器打开：**http://localhost:8080**

- 在输入框输入问题（例如：“一、二级耐火等级的单层仓库，每座最大面积不限，每个防火分区最大多少平方米？”），回车或点击发送。
- 后端会执行：`uv run graphrag query --root <new_test6> --method local --query "你的问题"`，并将返回的 Markdown 答案渲染在页面上。
- 右侧“参考规范文档”会列出 `new_test6/input` 下的 `.md` 文件，可点击查看原文。

## 依赖

- FastAPI、uvicorn、Jinja2（由仓库根目录 `pyproject.toml` 的 `[dependency-groups] web` 提供）。**必须先执行 `uv sync --group web` 再启动界面。**

## 说明

- 查询会调用硅基流动 API（使用 new_test6 下 `settings.yaml` 和 `.env` 中的配置），请确保 API 可用。
- 每次问答会写入 `web_interface/logs/query_history.json`，便于回溯。
