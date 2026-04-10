# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "fastapi",
#     "uvicorn",
#     "jinja2",
#     "pydantic",
# ]
# ///

import os
import subprocess
import logging
import json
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

# Paths: web_interface is under new_test3, GraphRAG CLI runs from repo root
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(BASE_DIR, ".."))  # new_test3 (--root for graphrag)
GRAPHRAG_REPO_ROOT = os.path.abspath(os.path.join(PROJECT_ROOT, ".."))  # graphrag-2.7.0 (cwd for uv run)
INPUT_DIR = os.path.join(PROJECT_ROOT, "input")

def save_query_log(query: str, answer: str):
    """Save query and answer to a JSON file."""
    log_entry = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "query": query,
        "answer": answer
    }
    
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
    query_text = request.query
    logger.info(f"Received query: {query_text}")
    
    if not query_text:
        return {"answer": "请输入问题"}

    # --root must point to new_test3 (PROJECT_ROOT); uv run must run from graphrag-2.7.0 (GRAPHRAG_REPO_ROOT)
    logger.info(f"GraphRAG --root: {PROJECT_ROOT}, subprocess cwd: {GRAPHRAG_REPO_ROOT}")

    cmd = [
        "uv", "run", "graphrag", "query",
        "--root", PROJECT_ROOT,
        "--method", "local",
        "--query", query_text
    ]
    logger.info(f"Executing: {' '.join(cmd)}")

    try:
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"

        process = subprocess.run(
            cmd,
            cwd=GRAPHRAG_REPO_ROOT,
            capture_output=True,
            # We capture as bytes to handle decoding manually if needed
            text=False,
            env=env
        )
        
        # Try decoding stdout
        try:
            output = process.stdout.decode('utf-8')
        except UnicodeDecodeError:
            try:
                output = process.stdout.decode('gbk')
            except UnicodeDecodeError:
                output = process.stdout.decode('utf-8', errors='replace')
                
        # Try decoding stderr
        try:
            error_output = process.stderr.decode('utf-8')
        except UnicodeDecodeError:
            try:
                error_output = process.stderr.decode('gbk')
            except UnicodeDecodeError:
                error_output = process.stderr.decode('utf-8', errors='replace')
        
        if process.returncode != 0:
            logger.error(f"Command failed with return code {process.returncode}")
            logger.error(f"Stderr: {error_output}")
            return {"answer": f"查询出错 (Exit Code {process.returncode}):\n{error_output}\n\nStdout:\n{output}"}
        
        logger.info("Query successful")
        
        # Save to history log
        save_query_log(query_text, output)
        
        return {"answer": output}

    except Exception as e:
        logger.exception("An error occurred during query execution")
        return {"answer": f"发生内部错误: {str(e)}"}

if __name__ == "__main__":
    import uvicorn
    port = 8080
    print(f"Starting server on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
