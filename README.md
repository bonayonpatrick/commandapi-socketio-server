# CommandAPI Socket.IO Server

A lightweight Flask + Socket.IO server that handles file upload/download and relays chat-style messages between connected clients.

## Features

- **File upload/download** — HTTP endpoints for uploading files to the server and downloading them back
- **Socket.IO relay** — broadcasts `chat` and `error` events to all connected clients except the sender
- **Configurable upload limit** — max upload size set via environment variable
- **Production-ready** — ships with a Dockerfile configured for Gunicorn + gthread workers

## Requirements

- Python 3.14+
- Flask
- Flask-SocketIO
- simple-websocket
- gunicorn

Install dependencies:

```bash
pip install -r requirements.txt
```

## Running locally

```bash
python server.py
```

By default the server listens on `0.0.0.0:5000`. Configure with environment variables:

| Variable | Default | Description |
|---|---|---|
| `HOST` | `0.0.0.0` | Bind host |
| `PORT` | `5000` | Bind port |
| `MAX_UPLOAD_MB` | `50` | Max upload size in MB |
| `AUTH_TOKEN` | *(required)* | Shared secret, min 8 chars. Server refuses to start without it |
| `CORS_ORIGINS` | *(empty = same-origin only)* | Comma-separated browser origins allowed for Socket.IO |
| `ALLOWED_EXTENSIONS` | *(empty = all)* | Comma-separated allowed upload extensions, e.g. `txt,png,pdf` |

Generate a token:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Authentication

`/upload`, `/download/...` and the Socket.IO connection all require the token.
Only `GET /` (health check) is public.

HTTP: send `Authorization: Bearer <token>` (or `X-API-Key: <token>`).

```bash
curl -H "Authorization: Bearer $AUTH_TOKEN" -F file=@a.txt https://your-server/upload
curl -H "Authorization: Bearer $AUTH_TOKEN" -O https://your-server/download/<name>
```

Socket.IO (JavaScript): `io(url, { auth: { token } })`
Socket.IO (Python): `sio.connect(url, headers={"Authorization": f"Bearer {token}"})`

Always serve over HTTPS so the token can't be sniffed (Render does this for you).

## HTTP Endpoints

### `GET /`
Health check. Returns `"hello"`.

### `POST /upload`
Uploads a file.

- Form field: `file`
- Requires token. Files are stored with a random prefix; use the returned `filename` to download
- Response: `{"success": true, "filename": "<name>"}` on success, `{"error": "No file"}` (400) if missing
- Returns `413` if the file exceeds `MAX_UPLOAD_MB`

### `GET /download/<filename>`
Downloads a previously uploaded file as an attachment.

## Socket.IO Events

| Event (received) | Behavior |
|---|---|
| `connect` | Logs the client connection |
| `disconnect` | Logs the client disconnection |
| `chat` | Relayed to all other clients as `response` |
| `error` | Relayed to all other clients as `error_response` |

## Deployment

The project includes a `Dockerfile` for deployment (e.g. on [Render](https://render.com)).

```bash
docker build -t commandapi-socketio-server .
docker run -p 10000:10000 commandapi-socketio-server
```

**Note:** The server keeps Socket.IO sessions in-process, so it must run with a **single worker** (`WEB_CONCURRENCY=1`). Running multiple workers will break active Socket.IO connections.

## Project Structure

```
.
├── server.py          # Flask app + Socket.IO event handlers
├── requirements.txt   # Python dependencies
├── Dockerfile          # Production container config (Gunicorn + gthread)
└── uploads/            # Created at runtime; stores uploaded files
```