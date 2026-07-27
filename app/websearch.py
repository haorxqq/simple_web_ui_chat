"""联网搜索工具：基于 Tavily API，供 /api/chat 的 tool-calling 循环调用。

认证：环境变量 TAVILY_API_KEY（https://tavily.com 注册后在控制台获取），
放入项目根目录 .env，./start.sh 会自动加载。
"""
import os

import requests

TAVILY_API_URL = "https://api.tavily.com/search"

WEB_SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "搜索互联网获取实时信息，用于回答模型训练数据之外的问题（新闻、价格、天气、最新事件等）。",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词"},
            },
            "required": ["query"],
        },
    },
}


def is_configured() -> bool:
    return bool(os.getenv("TAVILY_API_KEY"))


def web_search(query: str, max_results: int = 5) -> list[dict]:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY 未配置")
    resp = requests.post(
        TAVILY_API_URL,
        json={
            "api_key": api_key,
            "query": query,
            "max_results": max_results,
            "include_answer": False,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {"title": r.get("title", ""), "url": r.get("url", ""), "content": r.get("content", "")}
        for r in data.get("results", [])
    ]
