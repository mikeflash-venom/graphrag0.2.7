#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试硅基流动 SiliconFlow 的 Pro/zai-org/GLM-5 模型是否可用。

使用前请在当前终端设置环境变量（PowerShell 示例）：
    $env:SILICONFLOW_API_KEY="你的API密钥"
    $env:SILICONFLOW_BASE_URL="https://api.siliconflow.cn/v1"

运行：python test_siliconflow_glm5.py
"""

import os
import sys

# 模型 ID（硅基流动上的 GLM-5）
MODEL_ID = "Pro/zai-org/GLM-5"


def get_env(key: str, default: str = "") -> str:
    """从环境变量读取配置，未设置时返回 default。"""
    return os.environ.get(key, default).strip()


def test_with_requests():
    """使用 requests 直接调用 chat/completions 接口。"""
    import requests

    api_key = get_env("SILICONFLOW_API_KEY")
    base_url = get_env("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
    url = base_url.rstrip("/") + "/chat/completions"

    if not api_key:
        print("[错误] 未设置环境变量 SILICONFLOW_API_KEY，请先设置后再运行。")
        return False

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": "请用一句话介绍你自己。"}],
        "stream": False,
        "max_tokens": 200,
    }

    print(f"[信息] 请求地址: {url}")
    print(f"[信息] 模型: {MODEL_ID}")
    print("[信息] 发送测试请求...")

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        content = (
            data.get("choices", [{}])[0].get("message", {}).get("content", "")
        )
        print("[成功] GLM-5 模型可用，接口调用成功。")
        print("[回复] ", content[:500] if content else "(无文本)")
        return True
    except requests.exceptions.RequestException as e:
        print(f"[失败] 请求异常: {e}")
        if hasattr(e, "response") and e.response is not None:
            try:
                err_body = e.response.json()
                print(f"[错误详情] {err_body}")
            except Exception:
                print(f"[响应内容] {e.response.text[:500]}")
        return False
    except Exception as e:
        print(f"[失败] 其他错误: {e}")
        return False


def main():
    """入口：优先用 requests，若无则提示安装。"""
    try:
        import requests  # noqa: F401
    except ImportError:
        print("[错误] 需要安装 requests。请运行: pip install requests")
        sys.exit(1)

    ok = test_with_requests()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
