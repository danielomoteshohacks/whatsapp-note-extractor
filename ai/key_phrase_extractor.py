# ai/key_phrase_extractor.py
#
# This file connects to Azure AI Language and extracts key phrases from
# WhatsApp messages. Key phrase extraction is different from entity extraction —
# instead of identifying specific named things like dates and phone numbers,
# it identifies the main topics and concepts in a piece of text.
#
# For example:
#   "Submit your ENG 301 assignment before Friday 5pm through the portal"
#   Key phrases: ["ENG 301 assignment", "Friday 5pm", "portal"]
#
# This gives us a topic index that works independently of exact keywords.
# A message about "the physics practical" and another about "PHY 301 lab work"
# might share key phrases even though they use different words.
#
# The key phrases are stored on each Message object as a list of strings.
# They are used by the filter system on Day 5 and the search index on Day 7.

from ai.azure_client import analyse, get_language_client
from parser.whatsapp_parser import Message


# Attaches a "key_phrases" list to every message.
def extract_key_phrases(messages: list[Message]) -> list[Message]:
    for m in messages:
        m.key_phrases = []

    pairs, _ = analyse(messages, "extract_key_phrases")
    for message, result in pairs:
        message.key_phrases = list(result.key_phrases)

    return messages
