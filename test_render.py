"""离线测试：不调 LLM，用样例 JSON 直接测三个渲染器 + API 端到端"""
import json, os
from app.schema import DocumentContent

sample = {
  "title": "SSG 销售 AI 助手 Lexi 项目进展",
  "subtitle": "What to Show Playbook 交付 · 2026 Q3 汇报",
  "author": "ISS CEC DT Team",
  "sections": [
    {"heading": "项目概览",
     "paragraphs": ["Lexi 是面向 SSG 销售人员的 AI 助手，基于 Land & Expand 框架提供 What to Show 播报能力，帮助销售在正确的时机向客户展示正确的方案。"],
     "stats": [{"value": "87%", "label": "推荐采纳率"}, {"value": "3.2min", "label": "平均响应时间"}, {"value": "156", "label": "活跃销售用户"}],
     "notes": "开场强调业务价值"},
    {"heading": "TCV 分层消息质量",
     "bullets": ["高 TCV 客户：定制化方案卡片，含 ROI 测算", "中 TCV 客户：标准 playbook + 案例引用", "长尾客户：自动化推荐，轻量触达"],
     "table": {"headers": ["TCV 层级", "消息策略", "转化率"], "rows": [["> $1M", "定制方案", "42%"], ["$100K–1M", "标准 Playbook", "28%"], ["< $100K", "自动推荐", "15%"]]}},
    {"heading": "安全合规进展",
     "paragraphs": ["安全审查走 High risk 路径，目标 2026 年 9 月 Go-Live。"],
     "bullets": ["渗透测试：排期中", "代码扫描：已完成初扫", "BIA 评审：行动项处理中"]}
  ]
}
content = DocumentContent.model_validate(sample)

from app.renderers import pptx_renderer, pdf_renderer, html_renderer
os.makedirs("out", exist_ok=True)
pptx_renderer.render(content, "out/test.pptx")
pdf_renderer.render(content, "out/test.pdf")
html_renderer.render_document(content, "out/test_doc.html")
html_renderer.render_slides(content, "out/test_slides.html")
print("renderers OK:", os.listdir("out"))

# API 端到端（content 直渲染路径）
from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app)
r = c.post("/v1/generate", json={"format": "pptx", "content": sample})
assert r.status_code == 200, r.text
j = r.json()
print("API OK:", j["filename"], j["download_url"])
r2 = c.get(f"/v1/files/{j['file_id']}?name={j['filename']}")
assert r2.status_code == 200 and len(r2.content) > 10000
print("download OK:", len(r2.content), "bytes")
# 缺参校验
assert c.post("/v1/generate", json={"format": "pdf"}).status_code == 422
print("validation OK")
