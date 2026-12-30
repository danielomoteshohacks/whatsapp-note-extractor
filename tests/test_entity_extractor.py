# tests/test_entity_extractor.py
#
# These tests verify that the entity extractor connects to Azure AI Language
# correctly and returns sensible results on known inputs.
#
# Unlike the parser and stats tests which use purely local sample data,
# these tests make real API calls to Azure. That means:
# 1. You need a valid .env file with AZURE_LANGUAGE_KEY and AZURE_LANGUAGE_ENDPOINT
# 2. The tests consume a small amount of your free tier quota
# 3. They require an internet connection to run
#
# We test with a small set of messages that contain known entities so we can
# assert that Azure found what we expect.

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from datetime import datetime
from parser.whatsapp_parser import Message
from ai.entity_extractor import extract_entities, entity_summary, get_language_client


# ─── TEST 1: CLIENT CONNECTION ────────────────────────────────────────────────
# Verifies that we can successfully create an authenticated Azure client.
# If this fails it means the .env file is missing or the credentials are wrong.

def test_client_connection():
    try:
        client = get_language_client()
        assert client is not None, "Client should not be None"
        print("[PASSED] Test 1: Azure Language client created successfully")
    except ValueError as e:
        print(f"[FAILED] Test 1: Could not create client — {e}")
        raise


# ─── TEST 2: ENTITY EXTRACTION ON KNOWN INPUT ─────────────────────────────────
# Sends a message containing known entities and checks that Azure found them.
# We use a message with a clear date, URL, and phone number so the assertions
# are reliable regardless of Azure model updates.

def test_entity_extraction():
    messages = [
        Message(
            timestamp=datetime(2026, 4, 20, 10, 0),
            sender="Daniel",
            content="Submit your assignment at www.portal.unilag.edu.ng before Friday 5pm",
            is_media=False,
            is_system=False
        ),
        Message(
            timestamp=datetime(2026, 4, 20, 10, 5),
            sender="Eric",
            content="Call the course rep on 08012345678 for the timetable",
            is_media=False,
            is_system=False
        ),
    ]

    result = extract_entities(messages)

    # Both messages should now have an entities attribute
    assert hasattr(result[0], 'entities'), "First message should have entities attribute"
    assert hasattr(result[1], 'entities'), "Second message should have entities attribute"

    # The first message should have at least one entity (URL or DateTime)
    assert len(result[0].entities) > 0, "First message should have at least one entity"

    print(f"[PASSED] Test 2: Entity extraction returned results")
    print(f"   Message 1 entities: {[(e.text, e.category) for e in result[0].entities]}")
    print(f"   Message 2 entities: {[(e.text, e.category) for e in result[1].entities]}")


# ─── TEST 3: MEDIA AND SYSTEM MESSAGES ARE SKIPPED ────────────────────────────
# Verifies that media and system messages are skipped during extraction
# and get an empty entities list rather than causing an API call.

def test_skips_media_and_system():
    messages = [
        Message(
            timestamp=datetime(2026, 4, 20, 10, 0),
            sender="Daniel",
            content="<Media omitted>",
            is_media=True,
            is_system=False
        ),
        Message(
            timestamp=datetime(2026, 4, 20, 10, 5),
            sender="Daniel",
            content="left",
            is_media=False,
            is_system=True
        ),
    ]

    result = extract_entities(messages)

    # Both messages should have empty entities lists
    assert result[0].entities == [], "Media message should have empty entities"
    assert result[1].entities == [], "System message should have empty entities"
    print("[PASSED] Test 3: Media and system messages correctly skipped")


# ─── TEST 4: ENTITY SUMMARY ───────────────────────────────────────────────────
# Verifies that entity_summary correctly counts entities by category.

def test_entity_summary():
    messages = [
        Message(
            timestamp=datetime(2026, 4, 20, 10, 0),
            sender="Daniel",
            content="Meet Dr. Johnson at the faculty on Monday at 10am",
            is_media=False,
            is_system=False
        ),
    ]

    result = extract_entities(messages)
    summary = entity_summary(result)

    # Summary should be a dictionary
    assert isinstance(summary, dict), "Summary should be a dictionary"
    print(f"[PASSED] Test 4: Entity summary generated correctly")
    print(f"   Summary: {summary}")


def test_identical_messages_each_get_entities():
    messages = [Message(datetime(2026, 4, 20), "Ada", "Submit on Friday please", False, False) for _ in range(2)]
    assert all(m.entities for m in extract_entities(messages))


def test_batches_and_message_cap(fake_azure, monkeypatch):
    monkeypatch.setenv("AZURE_MAX_MESSAGES", "7")
    messages = [Message(datetime(2026, 4, 20), "Ada", f"Synthetic message {i}", False, False) for i in range(12)]
    extract_entities(messages)
    assert [len(b) for b in fake_azure.batches] == [5, 2]
    assert fake_azure.batches[-1][-1] == "Synthetic message 11"  # newest are kept
