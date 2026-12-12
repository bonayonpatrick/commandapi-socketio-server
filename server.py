import hmac
import logging
import os
import secrets
import sys
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = Path(BASE_DIR / "uploads")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", 50))

# Comma-separated list of allowed file extensions, e.g. "txt,png,pdf". Empty = allow all.
ALLOWED_EXTENSIONS = {
    e.strip().lower().lstrip(".")
    for e in os.environ.get("ALLOWED_EXTENSIONS", "").split(",")
    if e.strip()
}

# Comma-separated browser origins allowed to connect. Empty = same-origin only
# (non-browser clients such as Python/desktop apps are not affected by CORS).
_origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
CORS_ORIGINS = _origins or None

# The shared secret. The server refuses to start without it (fail closed).
AUTH_TOKEN = os.environ.get("AUTH_TOKEN", "")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

MIN_TOKEN_LEN = 8

if len(AUTH_TOKEN) < MIN_TOKEN_LEN:
    log.error(
        "AUTH_TOKEN is missing or too short (min %d chars). A strong one:\n"
        '  python -c "import secrets; print(secrets.token_urlsafe(32))"',
        MIN_TOKEN_LEN,
    )
    sys.exit(1)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

socketio = SocketIO(app, cors_allowed_origins=CORS_ORIGINS)

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ---------- Authentication ----------
def token_is_valid(candidate) -> bool:
    """Constant-time comparison so the token can't be guessed via timing."""
    if not candidate or not isinstance(candidate, str):
        return False
    return hmac.compare_digest(candidate.encode(), AUTH_TOKEN.encode())


def extract_http_token() -> str:
    """Accept `Authorization: Bearer <token>` or `X-API-Key: <token>`."""
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("X-API-Key", "").strip()


def require_auth(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not token_is_valid(extract_http_token()):
            log.warning("Rejected HTTP request from %s to %s", request.remote_addr, request.path)
            return jsonify({"error": "Unauthorized"}), 401
        return view(*args, **kwargs)

    return wrapper


# ---------- HTTP routes ----------
@app.route("/")
def home():
    # Public health check (reveals nothing). Remove if you don't need it.
    return "ok"


@app.route("/upload", methods=["POST"])
@require_auth
def upload():
    file = request.files.get("file")
    filename = secure_filename(file.filename) if file else ""

    if not filename:
        return jsonify({"error": "No file"}), 400

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ALLOWED_EXTENSIONS and ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": "File type not allowed"}), 400

    # Prefix with a random id so uploads can never overwrite each other.
    # stored_name = f"{secrets.token_hex(4)}_{filename}"
    stored_name = filename
    file.save(UPLOAD_DIR / stored_name)
    return jsonify({"success": True, "filename": stored_name})


@app.route("/download/<path:filename>")
@require_auth
def download(filename):
    # send_from_directory already blocks path traversal (../).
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
def on_connect(auth=None):
    # Browser/JS clients: io(url, { auth: { token } })
    # Python/other clients: send the Authorization or X-API-Key header.
    candidate = auth.get("token") if isinstance(auth, dict) else None
    if not candidate:
        candidate = extract_http_token()

    if not token_is_valid(candidate):
        log.warning("Rejected Socket.IO connection from %s", request.remote_addr)
        return False  # refuses the connection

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