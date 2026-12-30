# ai/azure_client.py
#
# Shared Azure AI Language setup and batching used by both extractors.

import os

from azure.ai.textanalytics import TextAnalyticsClient
from azure.core.credentials import AzureKeyCredential
from dotenv import load_dotenv

load_dotenv()

BATCH_SIZE = 5          # documents per request for entity recognition
MAX_DOC_CHARS = 5000    # the service rejects documents over 5,120 characters
MAX_FAILURES = 3        # stop early on a bad key or an exhausted quota


def azure_configured() -> bool:
    return bool(os.getenv("AZURE_LANGUAGE_KEY") and os.getenv("AZURE_LANGUAGE_ENDPOINT"))


def max_messages() -> int:
    """Newest messages sent to Azure per upload, to stay within the free tier."""
    return int(os.getenv("AZURE_MAX_MESSAGES") or 500)


def get_language_client() -> TextAnalyticsClient:
    if not azure_configured():
        raise ValueError(
            "AZURE_LANGUAGE_KEY and AZURE_LANGUAGE_ENDPOINT must be set in your .env file."
        )
    return TextAnalyticsClient(
        endpoint=os.getenv("AZURE_LANGUAGE_ENDPOINT"),
        credential=AzureKeyCredential(os.getenv("AZURE_LANGUAGE_KEY"))
    )


def analyse(messages: list, operation: str) -> tuple[list, int]:
    """
    Runs one Azure operation over the newest text messages.
    Returns (pairs of (message, result), number of messages Azure failed on).
    """
    processable = [
        m for m in messages
        if not m.is_media and not m.is_system and len(m.content.strip()) >= 10
    ][-max_messages():]
    if not processable:
        return [], 0

    call = getattr(get_language_client(), operation)
    pairs, failed, failures_in_a_row = [], 0, 0

    for start in range(0, len(processable), BATCH_SIZE):
        batch = processable[start:start + BATCH_SIZE]
        if failures_in_a_row >= MAX_FAILURES:
            failed += len(batch)
            continue
        try:
            results = call([m.content[:MAX_DOC_CHARS] for m in batch])
        except Exception as e:
            print(f"[Azure] {operation} batch failed: {type(e).__name__}")
            failed += len(batch)
            failures_in_a_row += 1
            continue
        failures_in_a_row = 0
        for message, result in zip(batch, results):
            if result.is_error:
                failed += 1
            else:
                pairs.append((message, result))

    return pairs, failed
