# AI Chat

A lightweight, self-hosted web UI for chatting with any OpenAI-compatible LLM endpoint (OpenAI, Anthropic, Moonshot/Kimi, SiliconFlow, MiniMax, Ollama, ...).

## Features

- 🔌 **Multi-model management** — Add / edit / delete model configs with one click
- 🔄 **Top bar model switcher** — Quick model switching without opening Settings
- 🖼️ **Multimodal attachments** — Image attachments are sent in OpenAI Vision format
- 📎 **File preview & remove** — Files queue up before sending
- 💾 **Server-side persistence** — All model configs saved in `config.json` (not localStorage)
- 🔍 **Connection test** — One-click endpoint validation
- 🎨 **Single-file frontend** — Pure HTML/CSS/JS, no build step

## Project Structure

```
.
├── server.py          # Flask backend (API proxy + static file serving)
├── index.html         # Single-page frontend
├── config.json        # Model list & server config
└── requirements.txt   # Python dependencies
```

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure your API keys

Edit `config.json` and fill in your real API keys:

```json
{
  "server": { "host": "0.0.0.0", "port": 5200, "debug": true },
  "models": [
    {
      "id": "1",
      "name": "Your Model",
      "endpoint": "https://api.example.com/v1/chat/completions",
      "model": "model-id",
      "apiKey": "sk-..."
    }
  ],
  "current_model_id": "1"
}
```

### 3. Run

```bash
python server.py
```

Then open http://localhost:5200 in your browser.

## API Endpoints

| Method | Path                       | Purpose                            |
|--------|----------------------------|------------------------------------|
| GET    | `/`                        | Serves the frontend                |
| POST   | `/api/chat`                | Forwards chat to the selected model|
| POST   | `/api/test`                | Test endpoint connectivity         |
| GET    | `/api/models`              | List all saved models              |
| POST   | `/api/models`              | Add a new model                    |
| PUT    | `/api/models/<id>`         | Update a model                     |
| DELETE | `/api/models/<id>`         | Delete a model                     |
| PUT    | `/api/current-model`       | Set the currently selected model   |
| GET    | `/api/health`              | Health check                       |

## Multimodal Note

When an image is attached, the backend automatically converts the request to the OpenAI Vision multimodal format (`type: image_url` with base64 data URI). Only vision-capable models (e.g., GPT-4o, Claude 3+, Kimi-K2.6, Qwen-VL) can actually understand images; text-only models will see only the textual prompt.

## License

MIT
