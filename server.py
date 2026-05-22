"""
AI Chat Backend Server
Flask-based service providing API proxy + static file serving + model config persistence
"""

import json
import os
import time
import threading
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import requests

app = Flask(__name__, static_folder='.', static_url_path='')
CORS(app)

CONFIG_FILE = os.path.join(os.path.dirname(__file__), 'config.json')
_config_lock = threading.Lock()

DEFAULT_CONFIG = {
    "server": {"host": "0.0.0.0", "port": 5200, "debug": True},
    "models": [],
    "current_model_id": None
}


def load_config():
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
    except FileNotFoundError:
        print(f"Config file {CONFIG_FILE} not found, using default config")
        cfg = dict(DEFAULT_CONFIG)
    cfg.setdefault('models', [])
    cfg.setdefault('current_model_id', None)
    return cfg


def save_config(cfg):
    with _config_lock:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)


config = load_config()


def resolve_user_config(user_config):
    """Extract endpoint / api_key / model from user-supplied config."""
    return (
        user_config.get('endpoint'),
        (user_config.get('apiKey') or '').replace('Bearer ', ''),
        user_config.get('model')
    )


def build_headers(api_key):
    headers = {'Content-Type': 'application/json'}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'
    return headers


def build_multimodal_content(text, files):
    """Build multimodal content from attachments: images use image_url, others go to text description."""
    image_files = [f for f in files if f.get('type', '').startswith('image/')]
    other_files = [f for f in files if not f.get('type', '').startswith('image/')]

    other_desc = ''
    if other_files:
        other_desc = '\n\n[Attachments]\n' + '\n'.join(
            f"- {f['name']} ({f['type']})" for f in other_files
        )

    if image_files:
        content = []
        merged_text = (text or '') + other_desc
        if merged_text.strip():
            content.append({'type': 'text', 'text': merged_text})
        for img in image_files:
            mime = img.get('type', 'image/png')
            content.append({
                'type': 'image_url',
                'image_url': {'url': f"data:{mime};base64,{img.get('content', '')}"}
            })
        return content

    # No images: return plain string for compatibility with text-only models
    return (text or '') + other_desc if other_desc else text


def extract_error(response):
    try:
        return response.json().get('error', {}).get('message', f'HTTP {response.status_code}')
    except Exception:
        return f'HTTP {response.status_code}: {response.text[:200]}'


@app.route('/')
def index():
    return send_from_directory('.', 'index.html')


@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'message': 'AI Chat Backend is running'})


@app.route('/api/chat', methods=['POST'])
def chat():
    """Forward chat request to the configured AI API, with image attachment support."""
    try:
        data = request.json or {}
        messages = data.get('messages', [])
        files = data.get('files', [])
        endpoint, api_key, model = resolve_user_config(data.get('config', {}))

        if not endpoint:
            return jsonify({'error': 'API endpoint is required'}), 400
        if not model:
            return jsonify({'error': 'Model ID is required'}), 400

        # Merge attachments into the last user message
        if files and messages and messages[-1].get('role') == 'user':
            messages[-1]['content'] = build_multimodal_content(messages[-1].get('content', ''), files)

        response = requests.post(
            endpoint,
            json={'model': model, 'messages': messages, 'stream': False},
            headers=build_headers(api_key),
            timeout=60
        )

        if response.status_code != 200:
            return jsonify({'error': extract_error(response)}), response.status_code

        content = response.json().get('choices', [{}])[0].get('message', {}).get('content', 'No response')
        return jsonify({'content': content})

    except requests.exceptions.Timeout:
        return jsonify({'error': 'Request timeout. Please try again.'}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({'error': 'Connection error. Please check the endpoint.'}), 502
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/test', methods=['POST'])
def test_connection():
    """Test API connection."""
    try:
        user_config = (request.json or {}).get('config', {})
        endpoint, api_key, model = resolve_user_config(user_config)

        if not endpoint:
            return jsonify({'success': False, 'message': 'API endpoint is required'}), 400
        if not model:
            return jsonify({'success': False, 'message': 'Model ID is required'}), 400

        response = requests.post(
            endpoint,
            json={'model': model, 'messages': [{'role': 'user', 'content': 'Hi'}], 'max_tokens': 10},
            headers=build_headers(api_key),
            timeout=10
        )
        if response.status_code == 200:
            return jsonify({'success': True, 'message': 'Connection successful!'})
        return jsonify({'success': False, 'message': extract_error(response)}), 400

    except requests.exceptions.Timeout:
        return jsonify({'success': False, 'message': 'Connection timeout'}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({'success': False, 'message': 'Cannot connect to the server. Please check the endpoint.'}), 502
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500


# ==================== Model Management APIs ====================

@app.route('/api/models', methods=['GET'])
def get_models():
    return jsonify({
        'models': config['models'],
        'current_model_id': config['current_model_id']
    })


@app.route('/api/models', methods=['POST'])
def add_model():
    try:
        data = request.json or {}
        name = (data.get('name') or '').strip()
        endpoint = (data.get('endpoint') or '').strip()
        model = (data.get('model') or '').strip()

        if not name:     return jsonify({'error': 'Model name is required'}), 400
        if not endpoint: return jsonify({'error': 'API endpoint is required'}), 400
        if not model:    return jsonify({'error': 'Model ID is required'}), 400

        new_model = {
            'id': str(int(time.time() * 1000)),
            'name': name,
            'endpoint': endpoint,
            'model': model,
            'apiKey': data.get('apiKey', '')
        }
        config['models'].append(new_model)
        save_config(config)
        return jsonify({'success': True, 'model': new_model})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/models/<model_id>', methods=['PUT'])
def update_model(model_id):
    try:
        data = request.json or {}
        for i, m in enumerate(config['models']):
            if m['id'] == model_id:
                config['models'][i] = {
                    'id': model_id,
                    'name': data.get('name', m['name']),
                    'endpoint': data.get('endpoint', m['endpoint']),
                    'model': data.get('model', m['model']),
                    'apiKey': data.get('apiKey', m.get('apiKey', ''))
                }
                save_config(config)
                return jsonify({'success': True, 'model': config['models'][i]})
        return jsonify({'error': 'Model not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/models/<model_id>', methods=['DELETE'])
def delete_model(model_id):
    try:
        before = len(config['models'])
        config['models'] = [m for m in config['models'] if m['id'] != model_id]
        if len(config['models']) == before:
            return jsonify({'error': 'Model not found'}), 404
        # If deleting the currently selected model, fall back to the first one (or None)
        if config['current_model_id'] == model_id:
            config['current_model_id'] = config['models'][0]['id'] if config['models'] else None
        save_config(config)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/current-model', methods=['PUT'])
def set_current_model():
    try:
        model_id = (request.json or {}).get('id')
        if not model_id:
            return jsonify({'error': 'Model ID is required'}), 400
        if not any(m['id'] == model_id for m in config['models']):
            return jsonify({'error': 'Model not found'}), 404
        config['current_model_id'] = model_id
        save_config(config)
        return jsonify({'success': True, 'current_model_id': model_id})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    srv = config['server']
    print("=" * 60)
    print("  AI Chat App")
    print("=" * 60)
    print(f"  Frontend: http://localhost:{srv['port']}")
    print(f"  Loaded models: {len(config['models'])}")
    print(f"  Current model id: {config['current_model_id']}")
    print("=" * 60)
    print("  Press Ctrl+C to stop the server")
    print("=" * 60)
    app.run(host=srv['host'], port=srv['port'], debug=srv['debug'])
