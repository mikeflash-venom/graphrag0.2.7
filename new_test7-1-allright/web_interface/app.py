# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "fastapi",
#     "uvicorn",
#     "jinja2",
#     "pydantic",
#     "pyyaml",
# ]
# ///

import os
import subprocess
import logging
import json
import urllib.request
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Ensure logs directory exists
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "query_history.json")

# Paths: web_interface 所在目录的上一级为 --root（如 new_test6），再上一级为 graphrag 仓库根目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))  # 即 new_test7，作为 graphrag --root
GRAPHRAG_REPO_ROOT = os.path.abspath(os.path.join(PROJECT_ROOT, ".."))  # graphrag-2.7.0，uv run 的 cwd
INPUT_DIR = os.path.join(PROJECT_ROOT, "input")

# ---------- 双阶段问答：语义重构 LLM 配置 ----------
def _load_llm_config():
    """从 new_test7/settings.yaml 或环境变量读取 default_chat_model 的 api_key、api_base、model。"""
    try:
        import yaml
        settings_path = os.path.join(PROJECT_ROOT, "settings.yaml")
        if os.path.exists(settings_path):
            with open(settings_path, "r", encoding="utf-8") as f:
                cfg = yaml.safe_load(f)
            if cfg and "models" in cfg and "default_chat_model" in cfg["models"]:
                m = cfg["models"]["default_chat_model"]
                return {
                    "api_key": m.get("api_key") or os.environ.get("GRAPHRAG_API_KEY", ""),
                    "api_base": m.get("api_base", "https://api.siliconflow.cn/v1").rstrip("/"),
                    "model": m.get("model", "Qwen/Qwen3-32B"),
                }
    except Exception as e:
        logger.warning(f"Could not load LLM config from settings.yaml: {e}")
    return {
        "api_key": os.environ.get("GRAPHRAG_API_KEY", ""),
        "api_base": os.environ.get("GRAPHRAG_API_BASE", "https://api.siliconflow.cn/v1").rstrip("/"),
        "model": os.environ.get("GRAPHRAG_CHAT_MODEL", "Qwen/Qwen3-32B"),
    }

REFORMULATION_SYSTEM = """你是一个建筑规范问答助手。用户会输入一个关于建筑、消防、无障碍等规范的问题。
请将用户的问题整理为一句话的标准化表述，明确：用户想查询的「对象」（如酒店袋形走道、消防救援口、停机坪出口）以及想查的「指标」（如长度、宽度、数量、不应小于多少等）。
只输出整理后的一句话，不要给出具体数值或答案。若用户问题已足够清晰，可稍作同义改写并输出。"""

def reformulate_question(user_query: str) -> str:
    """阶段一：调用大模型对用户问题做语义重构/标准化，返回整理后的一句话。"""
    config = _load_llm_config()
    if not config.get("api_key"):
        logger.warning("No API key for reformulation; returning original query.")
        return user_query.strip()
    url = f"{config['api_base']}/chat/completions"
    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": REFORMULATION_SYSTEM},
            {"role": "user", "content": user_query},
        ],
        "max_tokens": 256,
        "temperature": 0.3,
    }
    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {config['api_key']}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = (body.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        return (content.strip() or user_query.strip())
    except Exception as e:
        logger.exception(f"Reformulation LLM call failed: {e}")
        return user_query.strip()

def save_query_log(query: str, answer: str, question_understanding: str = ""):
    """Save query, optional question_understanding, and answer to a JSON file."""
    log_entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "query": query,
        "answer": answer,
    }
    if question_understanding:
        log_entry["question_understanding"] = question_understanding
    
    try:
        history = []
        if os.path.exists(LOG_FILE):
            try:
                with open(LOG_FILE, "r", encoding="utf-8") as f:
                    history = json.load(f)
                    if not isinstance(history, list):
                        history = []
            except json.JSONDecodeError:
                history = []
        
        history.append(log_entry)
        
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
            
    except Exception as e:
        logger.error(f"Failed to save log: {e}")

app = FastAPI()

# Mount templates directory (relative to this file so it works when cwd is new_test3)
templates = Jinja2Templates(directory=os.path.join(BASE_DIR, "templates"))

class QueryRequest(BaseModel):
    query: str

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Avoid 404 in logs when browser requests favicon."""
    return Response(status_code=204)

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/documents")
async def list_documents():
    """List all markdown files in the input directory."""
    if not os.path.exists(INPUT_DIR):
        return {"documents": []}
    
    files = []
    try:
        for filename in os.listdir(INPUT_DIR):
            if filename.lower().endswith(".md"):
                files.append(filename)
    except Exception as e:
        logger.error(f"Error listing documents: {e}")
        return {"documents": [], "error": str(e)}
        
    return {"documents": sorted(files)}

@app.get("/documents/{filename}")
async def get_document(filename: str):
    """Get the content of a specific markdown file."""
    # Security check to prevent path traversal
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
        
    file_path = os.path.join(INPUT_DIR, filename)
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
        
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"filename": filename, "content": content}
    except Exception as e:
        logger.error(f"Error reading document {filename}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/query")
async def query_graphrag(request: QueryRequest):
    """双阶段：先语义重构用户问题，再执行知识库检索，返回问题理解与知识库回答。"""
    query_text = (request.query or "").strip()
    logger.info(f"Received query: {query_text}")

    if not query_text:
        return {"question_understanding": "", "answer": "请输入问题"}

    # 阶段一：大模型整理用户问题为一句话
    question_understanding = ""
    try:
        question_understanding = reformulate_question(query_text)
        logger.info(f"Question understanding: {question_understanding}")
    except Exception as e:
        logger.warning(f"Reformulation failed, using original: {e}")
        question_understanding = query_text

    # --root 指向 new_test7；uv 在 graphrag-2.7.0 下执行
    logger.info(f"GraphRAG --root: {PROJECT_ROOT}, subprocess cwd: {GRAPHRAG_REPO_ROOT}")

    cmd = [
        "uv", "run", "graphrag", "query",
        "--root", PROJECT_ROOT,
        "--method", "local",
        "--query", query_text,
    ]
    logger.info(f"Executing: {' '.join(cmd)}")

    answer = ""
    try:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        process = subprocess.run(
            cmd,
            cwd=GRAPHRAG_REPO_ROOT,
            capture_output=True,
            text=False,
            env=env,
            timeout=120,
        )

        try:
            output = process.stdout.decode("utf-8")
        except UnicodeDecodeError:
            try:
                output = process.stdout.decode("gbk")
            except UnicodeDecodeError:
                output = process.stdout.decode("utf-8", errors="replace")

        try:
            error_output = process.stderr.decode("utf-8")
        except UnicodeDecodeError:
            try:
                error_output = process.stderr.decode("gbk")
            except UnicodeDecodeError:
                error_output = process.stderr.decode("utf-8", errors="replace")

        if process.returncode != 0:
            logger.error(f"Command failed with return code {process.returncode}, stderr: {error_output}")
            answer = f"查询出错 (Exit Code {process.returncode}):\n{error_output}\n\nStdout:\n{output}"
        else:
            logger.info("Query successful")
            answer = output

    except subprocess.TimeoutExpired:
        logger.error("GraphRAG query timed out")
        answer = "查询超时，请稍后重试。"
    except Exception as e:
        logger.exception("Query execution error")
        answer = f"发生内部错误: {str(e)}"

    save_query_log(query_text, answer, question_understanding=question_understanding)
    return {"question_understanding": question_understanding, "answer": answer}

if __name__ == "__main__":
    import uvicorn
    port = 8080
    print(f"Starting server on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
