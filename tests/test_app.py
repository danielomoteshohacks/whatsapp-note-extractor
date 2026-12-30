import io
import os

import pytest

import app as web
from conftest import SAMPLES


@pytest.fixture
def client():
    web._chats.clear()
    web.app.config["TESTING"] = True
    return web.app.test_client()


def upload(client, name="synthetic_chat.zip", data=None):
    if data is None:
        with open(os.path.join(SAMPLES, name), "rb") as f:
            data = f.read()
    return client.post("/", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


@pytest.mark.parametrize("name", ["synthetic_chat.zip", "synthetic_chat.txt"])
def test_upload_shows_dashboard(client, name):
    res = upload(client, name)
    assert res.status_code == 200
    assert b"<strong>14</strong> messages" in res.data
    assert b"not configured" not in res.data
    assert client.get("/dashboard").status_code == 200


@pytest.mark.parametrize("filter_name,expected", [
    ("links", b"example.com/submit"),
    ("deadlines", b"Registration closes tonight"),
    ("announcements", b"Attention all"),
    ("questions", b"Who has the timetable"),
    ("media", b"Media omitted"),
])
def test_filters(client, filter_name, expected):
    upload(client)
    res = client.get(f"/filter/{filter_name}")
    assert res.status_code == 200
    assert expected in res.data


def test_search_answers_and_escapes_model_output(client, fake_gemini):
    upload(client)
    res = client.post("/search", data={"query": "when is the assignment due"})
    assert b"The assignment is due Friday." in res.data
    assert b"<script>alert(1)</script>" not in res.data
    assert b"&lt;script&gt;" in res.data
    assert "DEMO 101 assignment" in fake_gemini[-1]


def test_visitors_cannot_see_each_others_chat(client):
    upload(client)
    stranger = web.app.test_client()
    for path in ("/dashboard", "/filter/links"):
        assert stranger.get(path).status_code == 302
    assert stranger.post("/search", data={"query": "notes"}).status_code == 302


def test_missing_azure_keys_show_a_message(client, monkeypatch):
    monkeypatch.delenv("AZURE_LANGUAGE_KEY")
    res = upload(client)
    assert res.status_code == 200
    assert b"Azure AI Language is not configured" in res.data
    assert b"Registration closes tonight" in client.get("/filter/deadlines").data


def test_failing_azure_shows_a_message_and_stops_early(client, fake_azure):
    fake_azure.error = RuntimeError("401")
    res = upload(client)
    assert res.status_code == 200
    assert b"Azure returned nothing" in res.data


def test_missing_gemini_key_shows_a_message(client, monkeypatch):
    upload(client)
    monkeypatch.delenv("GEMINI_API_KEY")
    res = client.post("/search", data={"query": "assignment"})
    assert res.status_code == 200
    assert b"GEMINI_API_KEY is not set" in res.data


@pytest.mark.parametrize("name,data,message", [
    ("chat.pdf", b"x", b".zip or .txt"),
    ("chat.zip", b"not a zip", b"not a valid zip"),
    ("chat.txt", b"nothing that looks like a chat", b"No WhatsApp messages"),
    ("chat.txt", b"\xff\xfe\x00", b"not readable text"),
])
def test_bad_uploads(client, name, data, message):
    res = upload(client, name, data)
    assert res.status_code == 400
    assert message in res.data


def test_media_only_chat_does_not_crash(client):
    res = upload(client, "chat.txt", b"12/01/2026, 08:10 - Ada: <Media omitted>\n")
    assert res.status_code == 200


def test_oversized_upload(client):
    assert upload(client, "chat.txt", b"a" * (21 * 1024 * 1024)).status_code == 413


def test_uploads_are_not_left_on_disk(client):
    before = set(os.listdir("."))
    upload(client)
    assert set(os.listdir(".")) == before
