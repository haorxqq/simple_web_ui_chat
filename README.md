# Simple Web UI Chat

> 🪶 **Dead-simple, single-file chat UI for any OpenAI-compatible LLM.**
> No build tools. No frameworks. No database. Just 4 files.

A minimal self-hosted chat web app — **the whole thing fits in 4 files** and runs with one command. Works with OpenAI, Anthropic, Moonshot/Kimi, SiliconFlow, MiniMax, Ollama, or any OpenAI-compatible endpoint.

## ✨ Why "Simple"?

| Aspect | What "simple" means here |
|--------|--------------------------|
| 📁 Files | **4 total**: `server.py` + `index.html` + `config.json` + `requirements.txt` |
| 🛠️ Frontend | **No build step.** Pure HTML/CSS/JS in a single file. Open it directly works. |
| � Backend | **~280 lines** of plain Flask. No ORM, no framework magic, no DI containers. |
| 🗄️ Database | **None.** Config persisted in a JSON file. |
| 🚀 Deploy | `pip install -r requirements.txt && python server.py`. Done. |
| 🧠 Mental model | Read all the code in 10 minutes. Hack it in 20. |

## 🎯 Features (kept intentionally minimal)

- 🔌 Manage multiple model configs (add / edit / delete) via the UI
- 🔄 Switch models from a dropdown in the chat header
- �️ Image attachments using the OpenAI Vision multimodal format
- 🔍 One-click endpoint connection test
- 💾 Config stored server-side in `config.json` (no localStorage)

## 📂 Project Structure

```
.
├── server.py          # Flask backend (~280 lines)
├── index.html         # Single-page frontend (HTML + CSS + JS, no build)
├── config.json        # Model list & server config
└── requirements.txt   # 3 Python deps: flask, flask-cors, requests
```

That's it. **No node_modules. No webpack. No tsconfig. No Dockerfile.**

## 🚀 Quick Start (1 minute)

```bash
# 1. Install (3 packages only)
pip install -r requirements.txt

# 2. Edit config.json — fill in at least one model with your API key

# 3. Run
python server.py
```

Open http://localhost:5200 — done.

## ⚙️ Minimal `config.json` Example

```json
{
  "server": { "host": "0.0.0.0", "port": 5200, "debug": true },
  "models": [
    {
      "id": "1",
      "name": "My Model",
      "endpoint": "https://api.openai.com/v1/chat/completions",
      "model": "gpt-4o-mini",
      "apiKey": "sk-..."
    }
  ],
  "current_model_id": "1"
}
```

## 📡 API Endpoints

| Method | Path                  | Purpose                             |
|--------|-----------------------|-------------------------------------|
| GET    | `/`                   | Serves the frontend                 |
| POST   | `/api/chat`           | Forwards chat to the selected model |
| POST   | `/api/test`           | Test endpoint connectivity          |
| GET    | `/api/models`         | List all saved models               |
| POST   | `/api/models`         | Add a new model                     |
| PUT    | `/api/models/<id>`    | Update a model                      |
| DELETE | `/api/models/<id>`    | Delete a model                      |
| PUT    | `/api/current-model`  | Set the currently selected model    |
| GET    | `/api/health`         | Health check                        |

## 🖼️ Multimodal Note

Image attachments are auto-converted to OpenAI Vision format (`type: image_url` with base64 data URI). Vision-capable models (GPT-4o, Claude 3+, Kimi-K2.6, Qwen-VL, etc.) can understand them; text-only models will only see the text prompt.

## 🔒 Security Note

`config.json` may contain your API keys. **Don't commit real keys to a public repo.** Either add `config.json` to `.gitignore` after you fill it in, or replace keys with placeholders before pushing.

## 📜 License

MIT — do whatever you want.
