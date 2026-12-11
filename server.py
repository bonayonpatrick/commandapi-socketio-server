import logging
import os
import secrets
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = Path(BASE_DIR / "uploads")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", 50))

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

socketio = SocketIO(app, cors_allowed_origins=os.environ.get("CORS_ORIGINS", "*"))

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ---------- HTTP routes ----------
@app.route("/")
def home():
    return "hello"


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files.get("file")
    filename = secure_filename(file.filename) if file else ""

    if not filename:
        return jsonify({"error": "No file"}), 400

    file.save(UPLOAD_DIR / filename)
    return jsonify({"success": True, "filename": filename})


@app.route("/download/<path:filename>")
def download(filename):
    return send_from_directory(UPLOAD_DIR, filename, as_attachment=True)


@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": f"File too large (max {MAX_UPLOAD_MB} MB)"}), 413


# ---------- Socket.IO events ----------
def relay(event, data):
    """Send `data` as `event` to every client except the sender."""
    log.info("Received (%s): %s", event, data)
    emit(event, data, broadcast=True, include_self=False)


@socketio.on("connect")
def on_connect():
    log.info("Client connected: %s", request.sid)


@socketio.on("disconnect")
def on_disconnect():
    log.info("Client disconnected: %s", request.sid)


@socketio.on("chat")
def on_chat(data):
    relay("response", data)


@socketio.on("error")
def on_error(data):
    relay("error_response", data)


if __name__ == "__main__":
    socketio.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", 5000)))
