import sys
import os

# This tells Python where to find the parser module — without this line,
# the test file wouldn't know where whatsapp_parser.py lives
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import tempfile
import zipfile

import pytest
from conftest import SAMPLES

from parser.whatsapp_parser import parse_export, extract_whatsapp_zip, Message

SCRATCH = os.path.join(tempfile.mkdtemp(), "chat.txt")


# ─── TEST 1: NORMAL MESSAGE ───────────────────────────────────────────────────
# Creates a temporary .txt file with one normal message and checks that
# the parser correctly extracts the sender, content, and flags

def test_normal_message():
    # Write a sample export line to a temporary file
    sample = "18/04/2026, 19:49 - Felix: Hello bro\n"
    with open(SCRATCH, "w", encoding="utf-8") as f:
        f.write(sample)

    messages = parse_export(SCRATCH)

    assert len(messages) == 1, "Should have parsed exactly 1 message"
    assert messages[0].sender == "Felix", "Sender should be Felix"
    assert messages[0].content == "Hello bro", "Content should be 'Hello bro'"
    assert messages[0].is_media == False, "Should not be flagged as media"
    assert messages[0].is_system == False, "Should not be flagged as system"
    print("[PASSED] Test 1: Normal message parsed correctly")


# ─── TEST 2: MEDIA MESSAGE ────────────────────────────────────────────────────
# Checks that a message with <Media omitted> is correctly flagged as media

def test_media_message():
    sample = "24/04/2026, 19:22 - Felix: <Media omitted>\n"
    with open(SCRATCH, "w", encoding="utf-8") as f:
        f.write(sample)

    messages = parse_export(SCRATCH)

    assert len(messages) == 1, "Should have parsed exactly 1 message"
    assert messages[0].is_media == True, "Should be flagged as media"
    assert messages[0].is_system == False, "Should not be flagged as system"
    print("[PASSED] Test 2: Media message flagged correctly")


# ─── TEST 3: SYSTEM MESSAGE ───────────────────────────────────────────────────
# Checks that a WhatsApp system event is correctly flagged as a system message

def test_system_message():
    sample = "17/04/2026, 17:36 - Daniel: Messages and calls are end-to-end encrypted. Only people in this chat can read them.\n"
    with open(SCRATCH, "w", encoding="utf-8") as f:
        f.write(sample)

    messages = parse_export(SCRATCH)

    assert len(messages) == 1, "Should have parsed exactly 1 message"
    assert messages[0].is_system == True, "Should be flagged as system message"
    print("[PASSED] Test 3: System message flagged correctly")


# ─── TEST 4: MULTILINE MESSAGE ────────────────────────────────────────────────
# Checks that a message split across multiple lines is joined into one message.
# WhatsApp allows users to press Enter mid-message, which creates continuation
# lines in the export that have no timestamp or sender — they belong to the
# previous message and must be joined to it.

def test_multiline_message():
    sample = (
        "18/04/2026, 19:49 - Felix: Good evening\n"
        "How are you doing today?\n"
    )
    with open(SCRATCH, "w", encoding="utf-8") as f:
        f.write(sample)

    messages = parse_export(SCRATCH)

    assert len(messages) == 1, "Multiline message should be joined into 1 message"
    assert "How are you doing today?" in messages[0].content, "Second line should be part of the message content"
    print("[PASSED] Test 4: Multiline message joined correctly")


def parse_text(text):
    with open(SCRATCH, "w", encoding="utf-8") as f:
        f.write(text)
    return parse_export(SCRATCH)


@pytest.mark.parametrize("line", [
    "18/04/26, 7:49 pm - Ada: hi",
    "18/04/26, 7:49\u202fpm - Ada: hi",
    "18/04/2026, 19:49 - Ada: hi",
    "4/18/26, 7:49 PM - Ada: hi",
    "[18/04/2026, 7:49:10 PM] Ada: hi",
])
def test_timestamp_formats(line):
    (message,) = parse_text(line)
    assert (message.sender, message.content) == ("Ada", "hi")
    assert message.timestamp.strftime("%Y-%m-%d %H:%M") == "2026-04-18 19:49"


def test_ordinary_words_are_not_system_events():
    (message,) = parse_text("18/04/2026, 19:49 - Ada: I added the notes before I left\n")
    assert not message.is_system


def test_system_lines_are_not_glued_to_messages():
    messages = parse_text(
        "18/04/2026, 19:49 - Ada: hi\n"
        "18/04/2026, 19:50 - Ada added Bola\n"
        "[18/04/2026, 19:51:00] Study Group: \u200eAda added you\n"
    )
    assert [(m.content, m.is_system) for m in messages] == [("hi", False), ("\u200eAda added you", True)]


def test_synthetic_sample_zip(tmp_path):
    path = extract_whatsapp_zip(os.path.join(SAMPLES, "synthetic_chat.zip"), str(tmp_path))
    messages = parse_export(path)
    assert len(messages) == 14
    assert sum(m.is_media for m in messages) == 2
    assert len({m.sender for m in messages}) == 5
    assert all(m.timestamp for m in messages)


def test_zip_without_chat_is_rejected(tmp_path):
    with zipfile.ZipFile(tmp_path / "empty.zip", "w") as archive:
        archive.writestr("photo.jpg", b"x")
    with pytest.raises(ValueError):
        extract_whatsapp_zip(str(tmp_path / "empty.zip"), str(tmp_path))
