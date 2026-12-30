"""No test talks to Azure or Gemini. Fake clients stand in for both."""
import os
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

import ai.azure_client
import ai.query_engine

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")


class FakeAzure:
    """Mimics the two Azure operations: finds URLs and weekdays, returns long words as phrases."""

    def __init__(self):
        self.batches = []
        self.error = None

    def _check(self, documents):
        if self.error:
            raise self.error
        assert len(documents) <= 5, "Azure rejects larger batches"
        self.batches.append(documents)

    def recognize_entities(self, documents):
        self._check(documents)
        results = []
        for text in documents:
            found = [(m.group(0), "URL") for m in re.finditer(r"(https?://|www\.)\S+", text)]
            found += [(m.group(0), "DateTime") for m in re.finditer(r"Monday|Friday|tonight|tomorrow", text)]
            results.append(SimpleNamespace(is_error=False, entities=[
                SimpleNamespace(text=t, category=c, subcategory=None, confidence_score=0.99) for t, c in found
            ]))
        return results

    def extract_key_phrases(self, documents):
        self._check(documents)
        return [SimpleNamespace(is_error=False, key_phrases=re.findall(r"[A-Za-z]{6,}", t)) for t in documents]


@pytest.fixture(autouse=True)
def fake_azure(monkeypatch):
    fake = FakeAzure()
    # Fake values, set even if the developer has real ones in .env.
    monkeypatch.setenv("AZURE_LANGUAGE_KEY", "fake-key")
    monkeypatch.setenv("AZURE_LANGUAGE_ENDPOINT", "https://fake.invalid/")
    monkeypatch.delenv("AZURE_MAX_MESSAGES", raising=False)
    monkeypatch.setattr(ai.azure_client, "get_language_client", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
def fake_gemini(monkeypatch):
    prompts = []

    def generate_content(model, contents):
        prompts.append(contents)
        return SimpleNamespace(text="The **assignment** is due Friday.\n<script>alert(1)</script>")

    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setattr(ai.query_engine, "get_gemini_client",
                        lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    return prompts
