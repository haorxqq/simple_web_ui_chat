# AI Chat + DocGen

聊天框 + 文档生成，合体成一个服务：**和 AI 多轮对话，聊完一键把对话整理成 PPTX / PDF / HTML 文档 / 网页幻灯片**，返回下载链接。

```
浏览器 ── /            聊天页：多轮对话（支持图片附件、多模型切换）
       ── 📄 生成文件 ──▶ POST /v1/generate_from_chat
       │                    ① 对话记录 → 当前聊天模型 → 结构化内容 JSON
       │                    ② 服务端渲染器生成文件（python-pptx / reportlab / HTML 模板）
       │                    ③ 落盘 + 返回 download_url，文件气泡出现在对话里
       ── /workbench   工作台：不聊天，直接 prompt / content JSON 出文件
```

## 快速开始

```bash
pip install -r requirements.txt

# 配置聊天模型（含 API key，已 gitignore，不会被提交）
cp config.example.json config.json   # 然后填入你的 key

uvicorn app.main:app --host 0.0.0.0 --port 9020
# 或 ./start.sh
```

打开 http://localhost:9020 —— 聊天，然后点右上角「📄 生成文件」。

Docker：

```bash
docker build -t chat-docgen .
docker run -p 9020:9020 -v $(pwd)/config.json:/srv/config.json -v docgen-files:/data/files chat-docgen
```

## 两个页面

| 页面 | 路径 | 用途 |
|---|---|---|
| 聊天页 | `/` | 多轮对话打磨想法，聊完把对话一键整理成文件（用当前选中的聊天模型） |
| 工作台 | `/workbench` | 跳过聊天，直接用一句 prompt 或结构化 content JSON 生成文件 |

## API

### 聊天（移植自 simple_web_ui_chat，Flask → FastAPI）

| Method | Path | 用途 |
|---|---|---|
| POST | `/api/chat` | 多轮对话转发到所选 OpenAI 兼容端点（支持图片附件、`webSearch:true` 时启用联网搜索 tool-calling） |
| POST | `/api/test` | 测试端点连通性 |
| GET/POST | `/api/models` | 列出 / 新增模型配置 |
| PUT/DELETE | `/api/models/{id}` | 修改 / 删除模型配置 |
| PUT | `/api/current-model` | 切换当前模型 |

模型配置持久化在 `config.json`（**含真实 key，已加入 .gitignore，勿提交**）。

### 文档生成（来自 docgen）

**POST `/v1/generate_from_chat`** —— 对话 → 文件（聊天页「生成文件」按钮调用）

```json
{
  "format": "pptx | pdf | html | slides_html",
  "messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}],
  "instruction": "可选：控制在5页内，面向管理层",
  "language": "zh"
}
```

用 `config.json` 里当前选中的聊天模型把对话提炼成结构化内容，再由服务端渲染成文件。

**POST `/v1/generate`** —— prompt / content → 文件

| 字段 | 说明 |
|---|---|
| `format` | `pptx` / `pdf` / `html` / `slides_html` |
| `prompt` | 自然语言需求，走 LLM 生成内容 |
| `content` | 直接给结构化内容（见 schema），跳过 LLM |
| `provider` | 可选：`deepseek` / `minimax` / `dashscope` / `siliconflow`（key 走环境变量，见下） |
| `model` | 可选，覆盖该 provider 默认模型 |

返回均为：`{ file_id, filename, format, download_url, content }`；
**GET `/v1/files/{file_id}?name=xxx`** 下载文件；`/healthz` 健康检查。

## 配置

- **聊天模型**（聊天页 + `generate_from_chat` 用）：`config.json`，可在页面「Settings」里增删改
- **工作台 provider**（仅 `/v1/generate` 的 prompt 模式用）：环境变量
  `DEEPSEEK_API_KEY` / `MINIMAX_API_KEY` / `DASHSCOPE_API_KEY` / `SILICONFLOW_API_KEY`、
  `DOCGEN_DEFAULT_PROVIDER`（默认 `deepseek`）；可放 `.env`（已 gitignore），`./start.sh` 会自动加载
- 其他：`DOCGEN_FILES_DIR`（生成文件目录，默认 `/tmp/docgen_files`）、`DOCGEN_BASE_URL`（download_url 前缀）、`DOCGEN_PDF_FONT`（PDF 中文字体路径）
- **联网搜索**（聊天页输入框旁 🌐 按钮）：`TAVILY_API_KEY`，[tavily.com](https://tavily.com) 注册后在控制台获取，放入 `.env`。未配置时点击 🌐 发送会报错提示去配置

## 内容 Schema（LLM 与渲染器的契约）

```json
{
  "title": "标题", "subtitle": "副标题", "author": "作者",
  "sections": [{
    "heading": "章节/页标题",
    "paragraphs": ["段落"], "bullets": ["要点"],
    "table": {"headers": ["列"], "rows": [["值"]]},
    "stats": [{"value": "87%", "label": "指标"}],
    "notes": "PPT演讲备注"
  }]
}
```

## 安全设计

- LLM 只输出内容 JSON，不输出任何代码/HTML，渲染逻辑全部服务端固化 → 无任意代码执行面
- HTML 输出对所有模型文本做转义 → 无 XSS 面
- 文件 ID 为 uuid4，下载端点校验 ID 格式 → 无路径遍历
- `config.json` / `.env` 含真实 key，均已 gitignore

## 项目结构

```
├── app/
│   ├── main.py            # FastAPI 入口：页面 + 生成/下载端点
│   ├── chat.py            # 聊天代理 + 模型配置管理 + 对话→结构化内容
│   ├── llm.py             # 工作台 provider 抽象（OpenAI 兼容端点）
│   ├── websearch.py       # 联网搜索工具（Tavily），供 /api/chat 的 tool-calling 调用
│   ├── schema.py          # 内容 Schema（LLM 与渲染器的契约）
│   ├── renderers/         # pptx / pdf / html 渲染器
│   └── static/
│       ├── index.html     # 聊天页
│       └── workbench.html # 文档生成工作台
├── config.example.json    # 聊天模型配置示例（复制为 config.json 填 key）
├── requirements.txt
├── Dockerfile
└── start.sh
```

## License

MIT
