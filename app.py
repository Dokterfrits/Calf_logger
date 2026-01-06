from flask import Flask, render_template_string, request, jsonify, send_from_directory
import os
from datetime import datetime
from werkzeug.utils import secure_filename
import json

app = Flask(__name__)
UPLOAD_FOLDER = 'images'
CONFIG_FILE = 'config.json'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    return {'parameters': []}


def save_config(config):
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)


def load_html_template():
    with open('template.html', 'r', encoding='utf-8') as f:
        return f.read()


def parse_filename(filename):
    """Parse metadata from filename"""
    name_without_ext = os.path.splitext(filename)[0]
    parts = name_without_ext.split('_')

    # First part is timestamp (not used for display)
    # Second part is the title number
    title = parts[1] if len(parts) > 1 else filename
    params = {}

    # Parse remaining parts as parameters
    for part in parts[2:]:
        if '-' in part:
            key, value = part.split('-', 1)
            # Handle URL encoding for spaces and special chars
            key = key.replace('%20', '_')  # Replace spaces in keys with underscores
            value = value.replace('%20', ' ').replace('%2C', ',')
            params[key] = value

    return title, params


def create_filename(title, params):
    """Create filename from title and params - use date param as timestamp"""
    # Try to find the date parameter for the timestamp
    timestamp = None
    date_param_keys = ['upload_date', 'date', 'upload-date']  # Common date parameter names

    for key in date_param_keys:
        if key in params and params[key]:
            try:
                # Convert date like "2026-01-15" to timestamp format
                date_obj = datetime.strptime(params[key], '%Y-%m-%d')
                timestamp = date_obj.strftime('%Y%m%d')
                break
            except:
                pass

    # Fallback to current date if no valid date found
    if not timestamp:
        timestamp = datetime.now().strftime('%Y%m%d')

    # Encode values and keys that might have spaces or special chars
    encoded_params = {}
    for k, v in params.items():
        # Replace spaces in keys with underscores
        encoded_k = str(k).replace(' ', '_')
        # Encode values
        encoded_v = str(v).replace(' ', '%20').replace(',', '%2C')
        encoded_params[encoded_k] = encoded_v

    param_str = '_'.join([f"{k}-{v}" for k, v in encoded_params.items()])
    base = f"{timestamp}_{title}"
    if param_str:
        base += f"_{param_str}"
    return secure_filename(base)


@app.route('/')
def index():
    return load_html_template()


@app.route('/manifest.json')
def manifest():
    return jsonify({
        "name": "Image Gallery",
        "short_name": "Gallery",
        "description": "Upload and manage your images",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#1a1a1a",
        "theme_color": "#1a1a1a",
        "icons": [
            {
                "src": "/icon-192.png",
                "sizes": "192x192",
                "type": "image/png"
            },
            {
                "src": "/icon-512.png",
                "sizes": "512x512",
                "type": "image/png"
            }
        ]
    })


@app.route('/sw.js')
def service_worker():
    sw_code = """
const CACHE_NAME = 'image-gallery-v1';
const urlsToCache = [
  '/',
  '/manifest.json'
];

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(urlsToCache))
  );
});

self.addEventListener('fetch', event => {
  event.respondWith(
    caches.match(event.request)
      .then(response => response || fetch(event.request))
  );
});
    """
    return sw_code, 200, {'Content-Type': 'application/javascript'}


@app.route('/icon-192.png')
def icon_192():
    return send_from_directory('.', 'icon-192.png')


@app.route('/icon-512.png')
def icon_512():
    return send_from_directory('.', 'icon-512.png')


@app.route('/images/<path:filename>')
def serve_image(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


@app.route('/api/images')
def get_images():
    images = []
    for filename in sorted(os.listdir(UPLOAD_FOLDER), reverse=True):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
            title, params = parse_filename(filename)
            images.append({
                'filename': filename,
                'title': title,
                'params': params
            })
    return jsonify(images)


@app.route('/api/upload', methods=['POST'])
def upload_image():
    if 'image' not in request.files:
        return jsonify({'error': 'No image'}), 400

    file = request.files['image']
    title = request.form.get('title', 'untitled')
    params = json.loads(request.form.get('params', '{}'))

    ext = os.path.splitext(file.filename)[1]
    new_filename = create_filename(title, params) + ext

    file.save(os.path.join(UPLOAD_FOLDER, new_filename))
    return jsonify({'success': True})


@app.route('/api/update', methods=['POST'])
def update_image():
    data = request.json
    old_filename = data['filename']
    new_title = data['title']
    new_params = data['params']

    old_path = os.path.join(UPLOAD_FOLDER, old_filename)
    ext = os.path.splitext(old_filename)[1]
    new_filename = create_filename(new_title, new_params) + ext
    new_path = os.path.join(UPLOAD_FOLDER, new_filename)

    os.rename(old_path, new_path)
    return jsonify({'success': True})


@app.route('/api/config', methods=['GET', 'POST'])
def config():
    if request.method == 'POST':
        save_config(request.json)
        return jsonify({'success': True})
    else:
        return jsonify(load_config())


@app.route('/api/delete', methods=['POST'])
def delete_image():
    data = request.json
    filename = data['filename']
    file_path = os.path.join(UPLOAD_FOLDER, filename)

    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'File not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)