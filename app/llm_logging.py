"""LLM 调用 input/output 落盘。按天滚动，保留 14 天。

不记 apiKey、不记图片 base64（多模态消息里的 image_url 只记 "[image omitted]"）。
"""
import json
import logging
import os
from logging.handlers import TimedRotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logger = logging.getLogger("llm_calls")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    handler = TimedRotatingFileHandler(
        os.path.join(LOG_DIR, "llm.log"), when="midnight", backupCount=14, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logger.addHandler(handler)


def _sanitize_content(content):
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, dict) and p.get("type") == "text":
                parts.append(p.get("text", ""))
            elif isinstance(p, dict) and p.get("type") == "image_url":
                parts.append("[image omitted]")
        return "\n".join(parts)
    return content


def _sanitize_messages(messages: list) -> list:
    return [
        {"role": m.get("role"), "content": _sanitize_content(m.get("content"))}
        for m in messages
    ]


def log_llm_call(
    tag: str,
    *,
    endpoint: str = "",
    model: str = "",
    input_messages: list | None = None,
    output_text: str = "",
    error: str = "",
) -> None:
    record: dict = {"tag": tag, "endpoint": endpoint, "model": model}
    if input_messages is not None:
        record["input"] = _sanitize_messages(input_messages)
    if output_text:
        record["output"] = output_text
    if error:
        record["error"] = error
    logger.info(json.dumps(record, ensure_ascii=False))


def log_validation(tag: str, *, model: str = "", valid: bool, error: str = "") -> None:
    """记一行 LLM 输出是否通过 DocumentContent 校验（JSON 解析 + schema 校验）。"""
    record: dict = {"tag": tag, "model": model, "valid": valid}
    if error:
        record["error"] = error
    logger.info(json.dumps(record, ensure_ascii=False))
