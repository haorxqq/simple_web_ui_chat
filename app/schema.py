"""统一文档内容 Schema —— LLM 输出与渲染器之间的契约。

设计原则：LLM 只产出结构化内容(JSON)，不产出任何可执行代码/标记，
渲染由服务端代码完成，从根源上规避注入类风险(XSS / 任意代码执行)。
"""
from typing import List, Optional, Literal
from pydantic import BaseModel, Field, model_validator


class ContentBlock(BaseModel):
    """允许 LLM 对可选字段传 null（SYSTEM_PROMPT 里明确说"空字段用...或 null"）。
    去掉值为 None 的 key，让字段自身的默认值（""/[]）生效，而不是校验失败。
    """

    @model_validator(mode="before")
    @classmethod
    def _drop_null_values(cls, data):
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if v is not None}
        return data


class TableBlock(ContentBlock):
    headers: List[str] = Field(default_factory=list)
    rows: List[List[str]] = Field(default_factory=list)


class StatBlock(ContentBlock):
    value: str  # 如 "87%"、"¥1.2M"
    label: str  # 如 "客户续约率"


class ChartSeries(ContentBlock):
    name: str
    values: List[float] = Field(default_factory=list)


class ChartBlock(ContentBlock):
    type: Literal["bar", "line", "pie"] = "bar"
    categories: List[str] = Field(default_factory=list)
    series: List[ChartSeries] = Field(default_factory=list)


class Section(ContentBlock):
    """一个章节（PDF/HTML）或一页幻灯片（PPTX/HTML slides）。"""
    heading: str = ""
    paragraphs: List[str] = Field(default_factory=list)
    bullets: List[str] = Field(default_factory=list)
    table: Optional[TableBlock] = None
    stats: List[StatBlock] = Field(default_factory=list)
    chart: Optional[ChartBlock] = None  # 数值趋势/对比：真正的可编辑图表（仅 PPTX 渲染）
    notes: str = ""  # PPT 演讲者备注


class DocumentContent(ContentBlock):
    """LLM 必须输出且仅输出符合此结构的 JSON。"""
    title: str
    subtitle: str = ""
    author: str = ""
    sections: List[Section] = Field(default_factory=list)


class GenerateRequest(BaseModel):
    format: Literal["pptx", "pdf", "html", "slides_html"]
    # 二选一：prompt(走 LLM 生成内容) 或 content(直接渲染，跳过 LLM)
    prompt: Optional[str] = None
    content: Optional[DocumentContent] = None
    language: str = "zh"          # 提示 LLM 的输出语言
    provider: Optional[str] = None  # 覆盖默认 provider: deepseek/minimax/dashscope/siliconflow
    model: Optional[str] = None     # 覆盖该 provider 的默认模型


class GenerateResponse(BaseModel):
    file_id: str
    filename: str
    format: str
    download_url: str
    content: DocumentContent  # 回传结构化内容，便于客户端预览/二次编辑
