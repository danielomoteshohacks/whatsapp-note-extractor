# ai/entity_extractor.py
#
# This file connects to Azure AI Language and runs Named Entity Recognition (NER)
# on WhatsApp messages. NER is the process of automatically identifying and
# categorising key pieces of information in text — dates, times, URLs, phone
# numbers, person names, and so on.
#
# The output of this file is the same list of Message objects that the parser
# produced, but each message now has an extra field: a list of entities found
# in its content. This entity metadata is what powers the smart filters on Day 5
# and the search indexing on Day 7.
#
# Azure AI Language processes text in batches of up to 5 documents at a time
# on the free tier. We handle this by splitting messages into batches and
# processing each batch separately, then reassembling the results.

from dataclasses import dataclass

from ai.azure_client import analyse, get_language_client
from parser.whatsapp_parser import Message


# ─── ENTITY OBJECT ────────────────────────────────────────────────────────────
# Represents a single entity extracted from a message.
# For example, from "Submit ENG 301 assignment by Friday 5pm" Azure might extract:
#   Entity(text="Friday 5pm", category="DateTime", subcategory="DateRange")
#   Entity(text="ENG 301", category="Organization")

@dataclass
class Entity:
    text: str          # The actual text of the entity as it appeared in the message
    category: str      # The type of entity: DateTime, Person, URL, PhoneNumber, etc.
    subcategory: str   # A more specific classification within the category
    confidence: float  # How confident Azure is in this extraction (0.0 to 1.0)


# ─── MAIN EXTRACTION FUNCTION ─────────────────────────────────────────────────
# Attaches an "entities" list to every message (empty where Azure was not asked
# or returned nothing) and returns the number of messages Azure failed on.

def extract_entities(
    messages: list[Message],
    confidence_threshold: float = 0.7
) -> list[Message]:
    for m in messages:
        m.entities = []

    # Results are paired with their message object, so identical texts such as
    # repeated reminders each keep their entities.
    pairs, _ = analyse(messages, "recognize_entities")
    for message, result in pairs:
        message.entities = [
            Entity(
                text=entity.text,
                category=entity.category,
                subcategory=entity.subcategory or "",
                confidence=round(entity.confidence_score, 3)
            )
            for entity in result.entities
            if entity.confidence_score >= confidence_threshold
        ]

    return messages


def entity_summary(messages: list[Message]) -> dict:
    summary = {}
    for m in messages:
        for entity in getattr(m, 'entities', []):
            summary[entity.category] = summary.get(entity.category, 0) + 1
    return dict(sorted(summary.items(), key=lambda x: x[1], reverse=True))