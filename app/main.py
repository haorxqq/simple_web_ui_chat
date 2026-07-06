"""AI Chat + DocGen —— 聊天，然后把对话一键生成 PPT / PDF / HTML。

架构：
  /                 聊天页（多轮对话，聊完点「生成文件」）
  /workbench        文档生成工作台（prompt 或 content 直接出文件）
  /api/*            聊天代理 + 模型配置管理（config.json）
  /v1/generate            prompt/content -> 文件（docgen 原有能力）
  /v1/generate_from_chat  对话记录 -> LLM 整理成结构化内容 -> 文件
  /v1/files/{id}    下载

安全要点：
  - LLM 只产出内容 JSON，不产出代码；渲染逻辑全部服务端固化
  - HTML 输出对所有 LLM 文本转义，无 XSS 面
  - 文件 ID 使用 uuid4，下载路径不可遍历
"""
import os
import uuid
from typing import List, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .schema import GenerateRequest, GenerateResponse, DocumentContent
from .llm import generate_content, PROVIDERS, DEFAULT_PROVIDER
from .renderers import pptx_renderer, pdf_renderer, html_renderer
from .chat import router as chat_router, structure_from_chat

FILES_DIR = os.getenv("DOCGEN_FILES_DIR", "/tmp/docgen_files")
os.makedirs(FILES_DIR, exist_ok=True)

BASE_URL = os.getenv("DOCGEN_BASE_URL", "")

app = FastAPI(title="AI Chat + DocGen", version="2.0.0")
app.add_middleware(  # 供 iframe 宿主页面跨域调用；生产环境按需收紧
    CORSMiddleware,
    allow_origins=os.getenv("DOCGEN_CORS_ORIGINS", "*").split(","),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
app.include_router(chat_router)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

EXT = {"pptx": "pptx", "pdf": "pdf", "html": "html", "slides_html": "html"}
MIME = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "pdf": "application/pdf",
    "html": "text/html",
}


def _render(fmt: str, content: DocumentContent, path: str):
    if fmt == "pptx":
        pptx_renderer.render(content, path)
    elif fmt == "pdf":
        pdf_renderer.render(content, path)
    elif fmt == "html":
        html_renderer.render_document(content, path)
    elif fmt == "slides_html":
        html_renderer.render_slides(content, path)


def _render_to_response(fmt: str, content: DocumentContent) -> GenerateResponse:
    file_id = uuid.uuid4().hex
    ext = EXT[fmt]
    safe_title = "".join(c for c in content.title[:40] if c.isalnum() or c in " _-") or "document"
    filename = f"{safe_title}.{ext}"
    path = os.path.join(FILES_DIR, f"{file_id}.{ext}")
    try:
        _render(fmt, content, path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件渲染失败: {e}")
    return GenerateResponse(
        file_id=file_id, filename=filename, format=fmt,
        download_url=f"{BASE_URL}/v1/files/{file_id}?name={filename}",
        content=content,
    )


@app.get("/", include_in_schema=False)
def chat_page():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html")


@app.get("/workbench", include_in_schema=False)
def workbench_page():
    return FileResponse(os.path.join(STATIC_DIR, "workbench.html"), media_type="text/html")


@app.get("/healthz")
def healthz():
    return {"status": "ok", "default_provider": DEFAULT_PROVIDER,
            "providers": list(PROVIDERS)}


@app.post("/v1/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    # 1) 拿到结构化内容：优先 content 直渲染，否则调 LLM
    if req.content is not None:
        content = req.content
    elif req.prompt:
        try:
            content = generate_content(req.prompt, req.language, req.provider, req.model)
        except Exception as e:  # LLM 或 JSON 解析失败
            raise HTTPException(status_code=502, detail=f"LLM 内容生成失败: {e}")
    else:
        raise HTTPException(status_code=422, detail="必须提供 prompt 或 content 之一")
    # 2) 渲染文件
    return _render_to_response(req.format, content)


class ChatGenerateRequest(BaseModel):
    format: Literal["pptx", "pdf", "html", "slides_html"]
    messages: List[dict] = Field(default_factory=list)  # [{role, content}]
    language: str = "zh"
    instruction: str = ""  # 用户对成稿的补充要求


@app.post("/v1/generate_from_chat", response_model=GenerateResponse)
def generate_from_chat(req: ChatGenerateRequest):
    """把聊天记录整理成文档：用当前选中的聊天模型提炼结构化内容，再渲染文件。"""
    try:
        content = structure_from_chat(req.messages, req.language, req.instruction)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"对话内容整理失败: {e}")
    return _render_to_response(req.format, content)


@app.get("/v1/files/{file_id}")
def download(file_id: str, name: str = "download"):
    if not file_id.isalnum():  # 防路径遍历
        raise HTTPException(status_code=400, detail="非法 file_id")
    for ext, mime_key in (("pptx", "pptx"), ("pdf", "pdf"), ("html", "html")):
        path = os.path.join(FILES_DIR, f"{file_id}.{ext}")
        if os.path.exists(path):
            return FileResponse(path, media_type=MIME[mime_key], filename=name)
    raise HTTPException(status_code=404, detail="文件不存在或已过期")
