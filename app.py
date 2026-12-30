# app.py
#
# The main Flask web application.
# Handles all routes: the upload page, the dashboard, and the filter results.
#
# Routes:
#   GET  /              — upload page
#   POST /              — process uploaded file, show dashboard
#   GET  /dashboard     — dashboard for the chat already uploaded
#   GET  /filter/<name> — show filtered messages for a given filter category
#   POST /search        — ask a question about the chat

import os
import tempfile
import threading
import time
import uuid
import zipfile

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, session, url_for

from parser.whatsapp_parser import parse_export, extract_whatsapp_zip, MAX_CHAT_BYTES
from dashboard.stats import compute_stats
from ai.azure_client import azure_configured, max_messages
from ai.entity_extractor import extract_entities, entity_summary
from ai.key_phrase_extractor import extract_key_phrases
from parser.filters import apply_filter
from ai.query_engine import run_query

load_dotenv()

app = Flask(__name__)

# The session cookie only holds a random id for the visitor's chat. Without
# FLASK_SECRET_KEY a random key is used, which is safe but resets on restart.
app.secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(32)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Render serves over HTTPS only and sets RENDER=true.
app.config["SESSION_COOKIE_SECURE"] = os.getenv("RENDER") == "true"
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

# Parsed chats are held in memory only, one per visitor, so nobody can see
# another person's chat. Old ones are dropped to limit memory and retention.
CHAT_TTL_SECONDS = 60 * 60
MAX_CHATS = 20
_chats = {}
_chats_lock = threading.Lock()


def save_chat(data: dict) -> None:
    with _chats_lock:
        _chats.pop(session.get("chat_id"), None)
        now = time.time()
        for key in [k for k, (at, _) in _chats.items() if now - at > CHAT_TTL_SECONDS]:
            del _chats[key]
        while len(_chats) >= MAX_CHATS:
            del _chats[min(_chats, key=lambda k: _chats[k][0])]
        session["chat_id"] = uuid.uuid4().hex
        _chats[session["chat_id"]] = (now, data)


def load_chat():
    with _chats_lock:
        entry = _chats.get(session.get("chat_id"))
    if not entry or time.time() - entry[0] > CHAT_TTL_SECONDS:
        return None
    return entry[1]


def upload_error(message: str, status: int = 400):
    return render_template("index.html", error=message), status


@app.errorhandler(413)
def too_large(error):
    return upload_error("That file is over 20 MB. Export the chat without media and try again.", 413)


def read_messages(file) -> list:
    """Parses the upload inside a temporary folder that is deleted straight away."""
    name = file.filename.lower()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "upload.zip" if name.endswith(".zip") else "chat.txt")
        file.save(path)
        if name.endswith(".zip"):
            path = extract_whatsapp_zip(path, folder)
        elif os.path.getsize(path) > MAX_CHAT_BYTES:
            raise ValueError("The chat text is larger than 10 MB.")
        return parse_export(path)


def run_azure(messages: list) -> list[str]:
    """Adds entities and key phrases when Azure is available; returns notices to show."""
    for m in messages:
        m.entities, m.key_phrases = [], []

    if not azure_configured():
        return ["Azure AI Language is not configured (AZURE_LANGUAGE_KEY and AZURE_LANGUAGE_ENDPOINT), "
                "so entity and key phrase extraction were skipped. Statistics and filters still work."]
    try:
        extract_entities(messages)
        extract_key_phrases(messages)
    except Exception as e:
        print(f"[Azure] unavailable: {type(e).__name__}")
        return ["Azure AI Language could not be reached. Check the key and endpoint."]

    notices = []
    eligible = [m for m in messages if not m.is_media and not m.is_system and len(m.content.strip()) >= 10]
    if len(eligible) > max_messages():
        notices.append(f"Only the newest {max_messages()} messages were analysed by Azure.")
    if eligible and not any(m.entities or m.key_phrases for m in eligible):
        notices.append("Azure returned nothing. If you expected results, check the key, endpoint and quota.")
    return notices


def render_dashboard(chat: dict):
    messages = chat["messages"]
    return render_template(
        "dashboard.html",
        stats=compute_stats(messages),
        entity_summary=entity_summary(messages),
        notices=chat["notices"],
    )


# ─── ROUTE 1: UPLOAD PAGE ─────────────────────────────────────────────────────
@app.route("/", methods=["GET"])
def index():
    return render_template("index.html")


# ─── ROUTE 2: PROCESS UPLOAD AND SHOW DASHBOARD ───────────────────────────────
@app.route("/", methods=["POST"])
def upload():
    file = request.files.get("file")

    if not file or not file.filename:
        return upload_error("Choose a WhatsApp export file first.")

    if not file.filename.lower().endswith((".zip", ".txt")):
        return upload_error("Please upload a WhatsApp .zip or .txt export.")

    try:
        messages = read_messages(file)
    except zipfile.BadZipFile:
        return upload_error("That file is not a valid zip.")
    except UnicodeDecodeError:
        return upload_error("The chat file is not readable text.")
    except ValueError as e:
        return upload_error(str(e))

    if not any(not m.is_system for m in messages):
        return upload_error("No WhatsApp messages were found in that file.")

    chat = {"messages": messages, "notices": run_azure(messages)}
    save_chat(chat)
    return render_dashboard(chat)


@app.route("/dashboard")
def dashboard():
    chat = load_chat()
    if not chat:
        return redirect(url_for("index"))
    return render_dashboard(chat)


# ─── ROUTE 3: FILTER RESULTS ──────────────────────────────────────────────────
# Handles all five preset filters via a single route.
# The filter name comes from the URL — /filter/links, /filter/deadlines, etc.

FILTER_LABELS = {
    "links": "Links",
    "deadlines": "Deadlines",
    "announcements": "Announcements",
    "questions": "Questions",
    "media": "Files & Media",
}


@app.route("/filter/<filter_name>")
def filter_results(filter_name):
    if filter_name not in FILTER_LABELS:
        return redirect(url_for("dashboard"))

    chat = load_chat()
    if not chat:
        return redirect(url_for("index"))

    results = apply_filter(filter_name, chat["messages"])

    return render_template(
        "results.html",
        messages=results,
        filter_name=FILTER_LABELS[filter_name],
        total=len(results),
        source="filter"
    )


# ─── ROUTE 4: NATURAL LANGUAGE SEARCH ────────────────────────────────────────
# Picks the messages that best match the question by keyword, then asks Gemini
# to answer from those messages only.

@app.route("/search", methods=["POST"])
def search():
    chat = load_chat()
    if not chat:
        return redirect(url_for("index"))

    query = request.form.get("query", "").strip()[:500]

    if not query:
        return redirect(url_for("dashboard"))

    answer, results = run_query(query, chat["messages"])

    return render_template(
        "results.html",
        messages=results,
        filter_name=f'Search: "{query}"',
        total=len(results),
        source="search",
        query_summary=answer
    )


# ─── RUN THE APP ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # The debugger can run code from the browser, so it is opt-in.
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
