"""聊天代理 + 模型配置管理 + 对话整理成文档内容。

移植自原 Flask server.py：
  - /api/chat 把多轮对话转发到所选 OpenAI 兼容端点（支持图片附件）
  - /api/models 系列接口管理模型配置，持久化在项目根目录 config.json
config.json 含真实 API key，已加入 .gitignore，勿提交。
"""
import json
import os
import threading
import time
from typing import Any

import requests
from fastapi import APIRouter, HTTPException

from .llm import SYSTEM_PROMPT, _strip_code_fence
from .llm_logging import log_llm_call, log_validation
from .schema import DocumentContent
from .websearch import WEB_SEARCH_TOOL, is_configured as web_search_configured, web_search

router = APIRouter()

CONFIG_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")
_config_lock = threading.Lock()


def load_config() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg = json.load(f)
    except FileNotFoundError:
        cfg = {}
    cfg.setdefault("models", [])
    cfg.setdefault("current_model_id", None)
    return cfg


def save_config(cfg: dict):
    with _config_lock:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)


def _resolve(user_config: dict):
    return (
        user_config.get("endpoint"),
        (user_config.get("apiKey") or "").replace("Bearer ", ""),
        user_config.get("model"),
    )


def _headers(api_key: str) -> dict:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _extract_error(response: requests.Response) -> str:
    try:
        return response.json().get("error", {}).get("message", f"HTTP {response.status_code}")
    except Exception:
        return f"HTTP {response.status_code}: {response.text[:200]}"


def _multimodal_content(text: str, files: list) -> Any:
    """附件转多模态 content：图片走 image_url，其余文件名并入文本。"""
    image_files = [f for f in files if f.get("type", "").startswith("image/")]
    other_files = [f for f in files if not f.get("type", "").startswith("image/")]

    other_desc = ""
    if other_files:
        other_desc = "\n\n[Attachments]\n" + "\n".join(
            f"- {f['name']} ({f['type']})" for f in other_files
        )

    if image_files:
        content = []
        merged = (text or "") + other_desc
        if merged.strip():
            content.append({"type": "text", "text": merged})
        for img in image_files:
            mime = img.get("type", "image/png")
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{img.get('content', '')}"},
            })
        return content
    return (text or "") + other_desc if other_desc else text


@router.get("/api/health")
def health():
    return {"status": "ok", "message": "chat backend is running"}


MAX_TOOL_ROUNDS = 3


@router.post("/api/chat")
def chat(payload: dict):
    messages = payload.get("messages", [])
    files = payload.get("files", [])
    use_web_search = bool(payload.get("webSearch"))
    endpoint, api_key, model = _resolve(payload.get("config", {}))

    if not endpoint:
        raise HTTPException(status_code=400, detail="API endpoint is required")
    if not model:
        raise HTTPException(status_code=400, detail="Model ID is required")
    if use_web_search and not web_search_configured():
        raise HTTPException(status_code=400, detail="联网搜索未配置：请在服务端设置环境变量 TAVILY_API_KEY")

    if files and messages and messages[-1].get("role") == "user":
        messages[-1]["content"] = _multimodal_content(messages[-1].get("content", ""), files)

    log_input = list(messages)
    tools = [WEB_SEARCH_TOOL] if use_web_search else None
    if use_web_search:
        # 用户主动打开了搜索开关：强提示模型使用 web_search，而不是用 tool_choice
        # 强制调用 —— 部分模型（如千问 thinking 模式）不支持把 tool_choice 设为具体函数。
        messages = [{
            "role": "system",
            "content": "用户已开启联网搜索模式。除非用户的问题明显与实时/最新信息无关，"
                       "否则请先调用 web_search 工具获取最新信息，再基于结果回答。",
        }] + messages

    try:
        for _ in range(MAX_TOOL_ROUNDS + 1):
            body = {"model": model, "messages": messages, "stream": False}
            if tools:
                body["tools"] = tools
                body["tool_choice"] = "auto"
            resp = requests.post(endpoint, json=body, headers=_headers(api_key), timeout=120)
            if resp.status_code != 200:
                raise HTTPException(status_code=resp.status_code, detail=_extract_error(resp))

            msg = resp.json().get("choices", [{}])[0].get("message", {})
            tool_calls = msg.get("tool_calls")
            if not tool_calls:
                content = msg.get("content") or "No response"
                log_llm_call("chat", endpoint=endpoint, model=model, input_messages=log_input, output_text=content)
                return {"content": content}

            messages.append(msg)
            for tc in tool_calls:
                args = _tool_call_args(tc)
                try:
                    results = web_search(args.get("query", ""))
                    tool_content = json.dumps(results, ensure_ascii=False)
                except Exception as e:
                    tool_content = json.dumps({"error": str(e)}, ensure_ascii=False)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id"),
                    "content": tool_content,
                })
    except requests.exceptions.Timeout:
        log_llm_call("chat", endpoint=endpoint, model=model, input_messages=log_input, error="timeout")
        raise HTTPException(status_code=504, detail="Request timeout. Please try again.")
    except requests.exceptions.ConnectionError:
        log_llm_call("chat", endpoint=endpoint, model=model, input_messages=log_input, error="connection error")
        raise HTTPException(status_code=502, detail="Connection error. Please check the endpoint.")
    except HTTPException as e:
        log_llm_call("chat", endpoint=endpoint, model=model, input_messages=log_input, error=str(e.detail))
        raise

    return {"content": "已达到搜索轮数上限，请简化问题后重试"}


def _tool_call_args(tool_call: dict) -> dict:
    try:
        return json.loads(tool_call.get("function", {}).get("arguments") or "{}")
    except json.JSONDecodeError:
        return {}


@router.post("/api/test")
def test_connection(payload: dict):
    endpoint, api_key, model = _resolve(payload.get("config", {}))
    if not endpoint:
        return {"success": False, "message": "API endpoint is required"}
    if not model:
        return {"success": False, "message": "Model ID is required"}
    try:
        resp = requests.post(
            endpoint,
            json={"model": model, "messages": [{"role": "user", "content": "Hi"}], "max_tokens": 10},
            headers=_headers(api_key),
            timeout=10,
        )
    except requests.exceptions.Timeout:
        return {"success": False, "message": "Connection timeout"}
    except requests.exceptions.ConnectionError:
        return {"success": False, "message": "Cannot connect to the server. Please check the endpoint."}
    if resp.status_code == 200:
        return {"success": True, "message": "Connection successful!"}
    return {"success": False, "message": _extract_error(resp)}


# ==================== 模型配置管理 ====================

@router.get("/api/models")
def get_models():
    cfg = load_config()
    return {"models": cfg["models"], "current_model_id": cfg["current_model_id"]}


@router.post("/api/models")
def add_model(payload: dict):
    name = (payload.get("name") or "").strip()
    endpoint = (payload.get("endpoint") or "").strip()
    model = (payload.get("model") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Model name is required")
    if not endpoint:
        raise HTTPException(status_code=400, detail="API endpoint is required")
    if not model:
        raise HTTPException(status_code=400, detail="Model ID is required")

    cfg = load_config()
    new_model = {
        "id": str(int(time.time() * 1000)),
        "name": name,
        "endpoint": endpoint,
        "model": model,
        "apiKey": payload.get("apiKey", ""),
    }
    cfg["models"].append(new_model)
    if not cfg["current_model_id"]:
        cfg["current_model_id"] = new_model["id"]
    save_config(cfg)
    return {"success": True, "model": new_model}


@router.put("/api/models/{model_id}")
def update_model(model_id: str, payload: dict):
    cfg = load_config()
    for i, m in enumerate(cfg["models"]):
        if m["id"] == model_id:
            cfg["models"][i] = {
                "id": model_id,
                "name": payload.get("name", m["name"]),
                "endpoint": payload.get("endpoint", m["endpoint"]),
                "model": payload.get("model", m["model"]),
                "apiKey": payload.get("apiKey", m.get("apiKey", "")),
            }
            save_config(cfg)
            return {"success": True, "model": cfg["models"][i]}
    raise HTTPException(status_code=404, detail="Model not found")


@router.delete("/api/models/{model_id}")
def delete_model(model_id: str):
    cfg = load_config()
    before = len(cfg["models"])
    cfg["models"] = [m for m in cfg["models"] if m["id"] != model_id]
    if len(cfg["models"]) == before:
        raise HTTPException(status_code=404, detail="Model not found")
    if cfg["current_model_id"] == model_id:
        cfg["current_model_id"] = cfg["models"][0]["id"] if cfg["models"] else None
    save_config(cfg)
    return {"success": True}


@router.put("/api/current-model")
def set_current_model(payload: dict):
    model_id = payload.get("id")
    if not model_id:
        raise HTTPException(status_code=400, detail="Model ID is required")
    cfg = load_config()
    if not any(m["id"] == model_id for m in cfg["models"]):
        raise HTTPException(status_code=404, detail="Model not found")
    cfg["current_model_id"] = model_id
    save_config(cfg)
    return {"success": True, "current_model_id": model_id}


# ==================== 对话 → 文档结构化内容 ====================

def _current_model() -> dict:
    cfg = load_config()
    models = cfg["models"]
    if not models:
        raise RuntimeError("尚未配置任何聊天模型，请先在设置里添加")
    for m in models:
        if m["id"] == cfg["current_model_id"]:
            return m
    return models[0]


def _text_of(content: Any) -> str:
    """多模态 content 只取文本部分。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def structure_from_chat(messages: list, language: str = "zh", instruction: str = "") -> DocumentContent:
    """把整段对话交给当前聊天模型，整理成 DocumentContent。"""
    m = _current_model()
    transcript = "\n\n".join(
        f"[{msg.get('role', 'user')}] {_text_of(msg.get('content'))}"
        for msg in messages if _text_of(msg.get("content")).strip()
    )
    if not transcript:
        raise RuntimeError("对话内容为空")

    user_prompt = (
        "以下是用户与AI助手的完整对话记录。请把对话中讨论、确定的内容提炼整理成一份文档的结构化内容 JSON"
        "（以对话的结论和成果为主，不要逐句复述对话过程）。\n\n"
        f"=== 对话记录开始 ===\n{transcript}\n=== 对话记录结束 ===\n"
    )
    if instruction.strip():
        user_prompt += f"\n补充要求：{instruction.strip()}"

    request_messages = [
        {"role": "system", "content": SYSTEM_PROMPT.replace("{language}", language)},
        {"role": "user", "content": user_prompt},
    ]
    resp = requests.post(
        m["endpoint"],
        json={
            "model": m["model"],
            "messages": request_messages,
            "temperature": 0.4,
            "stream": False,
        },
        headers=_headers((m.get("apiKey") or "").replace("Bearer ", "")),
        timeout=180,
    )
    if resp.status_code != 200:
        error = _extract_error(resp)
        log_llm_call("structure_from_chat", endpoint=m["endpoint"], model=m["model"], input_messages=request_messages, error=error)
        raise RuntimeError(error)
    raw = resp.json().get("choices", [{}])[0].get("message", {}).get("content", "")
    log_llm_call("structure_from_chat", endpoint=m["endpoint"], model=m["model"], input_messages=request_messages, output_text=raw)
    try:
        data = json.loads(_strip_code_fence(raw))
        doc = DocumentContent.model_validate(data)
    except Exception as e:
        log_validation("structure_from_chat", model=m["model"], valid=False, error=str(e))
        raise
    log_validation("structure_from_chat", model=m["model"], valid=True)
    return doc
