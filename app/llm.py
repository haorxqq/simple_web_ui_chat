"""LLM Provider 抽象层。

DeepSeek / MiniMax / 阿里云百炼(DashScope) / 硅基流动 均提供 OpenAI 兼容端点，
统一用 openai SDK + 不同 base_url 调用，通过环境变量配置，运行时可按请求切换。
"""
import json
import os
import re
from dataclasses import dataclass

from openai import OpenAI

from .llm_logging import log_llm_call, log_validation
from .schema import DocumentContent


@dataclass
class ProviderConfig:
    base_url: str
    api_key_env: str
    default_model: str


PROVIDERS = {
    "deepseek": ProviderConfig(
        base_url="https://api.deepseek.com/v1",
        api_key_env="DEEPSEEK_API_KEY",
        default_model="deepseek-chat",
    ),
    "minimax": ProviderConfig(
        base_url="https://api.minimaxi.com/v1",
        api_key_env="MINIMAX_API_KEY",
        default_model="MiniMax-Text-01",
    ),
    "dashscope": ProviderConfig(  # 阿里云百炼 OpenAI 兼容模式
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="DASHSCOPE_API_KEY",
        default_model="qwen3.7-max",
    ),
    "siliconflow": ProviderConfig(
        base_url="https://api.siliconflow.cn/v1",
        api_key_env="SILICONFLOW_API_KEY",
        default_model="Qwen/Qwen2.5-72B-Instruct",
    ),
}

DEFAULT_PROVIDER = os.getenv("DOCGEN_DEFAULT_PROVIDER", "deepseek")

SYSTEM_PROMPT = """你是一个文档内容生成引擎。根据用户需求生成文档的结构化内容。

你必须只输出一个 JSON 对象，不要输出任何其他文字、解释或 Markdown 代码块标记。
JSON 结构如下：
{
  "title": "文档标题",
  "subtitle": "副标题(可选，无则空字符串)",
  "author": "作者(可选)",
  "sections": [
    {
      "heading": "章节/幻灯片标题",
      "paragraphs": ["段落文本..."],
      "bullets": ["要点1", "要点2"],
      "table": {"headers": ["列1","列2"], "rows": [["a","b"]]},
      "stats": [{"value": "87%", "label": "指标说明"}],
      "chart": {"type": "bar|line|pie", "categories": ["类别1","类别2"], "series": [{"name": "系列名", "values": [1, 2]}]},
      "notes": "演讲者备注(仅PPT需要，可选)"
    }
  ]
}

规则：
- section 内各字段均可选，按内容需要使用；空字段用空数组/空字符串/null。
- 生成幻灯片时每个 section 是一页，内容要精炼（每页 bullets 不超过 5 条，每条不超过 25 字）。
- 生成文档(PDF/HTML)时 paragraphs 为主，可配合 bullets 和 table。
- 有数值趋势/对比数据时优先用 chart（真正的可编辑图表，仅 PPTX 会渲染），不要和 stats 重复表达同一组数据；
  chart 是随时间/类别变化的趋势用 line，类别对比用 bar，占比构成用 pie。
- 每页尽量只用一种数据可视化方式（stats / table / chart 三选一），避免同一页塞太多。
- 输出语言：{language}。
- 不要在任何字段中包含 HTML 标签、脚本或代码。
"""


def _strip_code_fence(text: str) -> str:
    """容错：部分模型无视指令包一层 ```json ...```。"""
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        return m.group(1)
    # 或者截取首个 { 到最后一个 }
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def generate_content(
    prompt: str,
    language: str = "zh",
    provider: str | None = None,
    model: str | None = None,
) -> DocumentContent:
    name = (provider or DEFAULT_PROVIDER).lower()
    if name not in PROVIDERS:
        raise ValueError(f"未知 provider: {name}，可选 {list(PROVIDERS)}")
    cfg = PROVIDERS[name]
    api_key = os.getenv(cfg.api_key_env)
    if not api_key:
        raise RuntimeError(f"环境变量 {cfg.api_key_env} 未设置")

    request_messages = [
        {"role": "system", "content": SYSTEM_PROMPT.replace("{language}", language)},
        {"role": "user", "content": prompt},
    ]
    effective_model = model or cfg.default_model
    try:
        resp = client.chat.completions.create(
            model=effective_model,
            messages=request_messages,
            temperature=0.5,
            # 支持 json_object 的 provider 会强约束输出；不支持的忽略该参数即可，
            # 若个别 provider 报错可在此按 name 分支去掉。
            response_format={"type": "json_object"},
        )
    except Exception as e:
        log_llm_call("generate_content", endpoint=cfg.base_url, model=effective_model, input_messages=request_messages, error=str(e))
        raise
    raw = resp.choices[0].message.content or ""
    log_llm_call("generate_content", endpoint=cfg.base_url, model=effective_model, input_messages=request_messages, output_text=raw)
    try:
        data = json.loads(_strip_code_fence(raw))
        doc = DocumentContent.model_validate(data)
    except Exception as e:
        log_validation("generate_content", model=effective_model, valid=False, error=str(e))
        raise
    log_validation("generate_content", model=effective_model, valid=True)
    return doc
