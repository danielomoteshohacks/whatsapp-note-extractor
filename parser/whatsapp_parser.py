import re                      # Python's built-in regex library — used to match patterns in text
import zipfile                 # Built-in Python library for opening and extracting .zip files
import os                      # Built-in Python library for file and folder path operations
from dataclasses import dataclass  # Lets us create clean data objects with named fields without writing a full class
from datetime import datetime      # Used to convert raw timestamp strings into real Python datetime objects
from typing import Optional        # Allows a field to be either a value or None, without crashing


# ─── MESSAGE OBJECT ───────────────────────────────────────────────────────────
# This defines what a single parsed WhatsApp message looks like.
# Every message in the chat will be converted into one of these objects.
# @dataclass automatically generates __init__ and __repr__ so we don't have to write them manually.

@dataclass
class Message:
    timestamp: Optional[datetime]  # When the message was sent. Optional because some timestamps may not parse cleanly
    sender: str                    # The name or phone number of the person who sent the message
    content: str                   # The actual text of the message
    is_media: bool                 # True if the message is a media placeholder like "<Media omitted>"
    is_system: bool                # True if this is a system event like "John left" or "You were added"


# ─── DATE FORMAT VARIANTS ─────────────────────────────────────────────────────
# Exports differ by phone, region and settings: day or month first, 2 or 4 digit
# year, 12 or 24 hour clock, with or without seconds. The day/month order cannot
# be read from a single line, so it is decided once per file (see is_month_first).

def date_formats(month_first: bool) -> list[str]:
    date = "%m/%d/" if month_first else "%d/%m/"
    times = ["%I:%M:%S %p", "%I:%M %p", "%I:%M:%S%p", "%I:%M%p", "%H:%M:%S", "%H:%M"]
    return [date + year + ", " + time for year in ("%Y", "%y") for time in times]


def is_month_first(raw_timestamps: list[str]) -> bool:
    """A second number above 12 can only be a day, so the file is month first."""
    return any(int(raw.split("/")[1]) > 12 for raw in raw_timestamps)


# ─── MAIN REGEX PATTERN ───────────────────────────────────────────────────────
# This is the core of the parser. It reads a single line and tries to extract
# three things from it: the timestamp, the sender's name, and the message content.
#
# A typical WhatsApp export line looks like one of these:
#   [12/05/2024, 10:30 AM] John Doe: Have you seen the assignment?
#   12/05/2024, 10:30 AM - John Doe: Have you seen the assignment?
#
# Breaking the pattern down piece by piece:
#   [\[‎]?           — optionally matches an opening bracket [ or a hidden WhatsApp formatting character
#                      (the ‎ is a zero-width character WhatsApp sometimes inserts — invisible but real)
#   (               — opens the first capture group: the timestamp
#     \d{1,2}/\d{1,2}/\d{2,4}  — matches the date: 1-2 digits, slash, 1-2 digits, slash, 2-4 digits
#     ,\s            — matches the comma and space after the date
#     \d{1,2}:\d{2}  — matches the time: hours and minutes
#     (?::\d{2})?    — optionally matches seconds (:45) — the ?: means don't capture, just match
#     (?:\s?[AP]M)?  — optionally matches AM or PM with an optional space before it
#   )               — closes the timestamp capture group
#   [\]‎\s\-]+       — matches whatever separates the timestamp from the sender name
#                      (could be a closing bracket, a dash, a space, or any combination)
#   ([^:]+?)        — second capture group: the sender name
#                      [^:]+ means "one or more characters that are NOT a colon"
#                      the ? makes it non-greedy so it stops at the first colon it finds
#   :\s             — matches the colon and space that separates the sender from the message
#   (.+)            — third capture group: the message content — everything after the colon

TIMESTAMP = r'\d{1,2}/\d{1,2}/\d{2,4},\s\d{1,2}:\d{2}(?::\d{2})?(?:\s?[APap][Mm])?'

# Every new entry starts with a timestamp, optionally inside [brackets].
ENTRY_PATTERN = re.compile(r'[\[\u200e]*(' + TIMESTAMP + r')[\]\u200e\s\-]+(.*)')

# A message from a person has "Sender: text" after the timestamp. System events
# ("Ada added Bola") have no colon on Android.
SENDER_PATTERN = re.compile(r'([^:]+?):\s(.+)')


# ─── KEYWORD LISTS ────────────────────────────────────────────────────────────
# When a media file is shared on WhatsApp but you export without media,
# WhatsApp replaces the file with a placeholder text. These are all the
# placeholder variants we check for to flag a message as media.

MEDIA_KEYWORDS = [
    "<media omitted>",    # Most common placeholder
    "image omitted",      # Seen on some Android exports
    "video omitted",
    "audio omitted",
    "sticker omitted",
    "document omitted",
]

# iPhone exports give system events a sender and start the text with an invisible
# left-to-right mark. Only then are these phrases treated as a system event, so an
# ordinary message such as "I added the notes before I left" is kept.

ENCRYPTION_NOTICE = "messages and calls are end-to-end encrypted"

SYSTEM_KEYWORDS = [
    "added",
    "removed",
    "left",
    "created group",
    "created this group",
    "changed the subject",
    "changed this group",
    "you were added",
    "joined using this group",
]


# ─── ZIP EXTRACTOR ────────────────────────────────────────────────────────────
# A WhatsApp export is a .zip holding the chat .txt and any media. Only the text
# file is extracted. It is written under a fixed name, so a crafted zip cannot
# choose where it lands, and its size is capped to guard against zip bombs.

MAX_CHAT_BYTES = 10 * 1024 * 1024


def extract_whatsapp_zip(zip_path: str, extract_to: str = "data/") -> str:
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        names = [n for n in zip_ref.namelist() if n.endswith('.txt')]
        if not names:
            raise ValueError("No .txt file found in the zip. Make sure this is a valid WhatsApp export.")
        # iPhone exports call the chat _chat.txt; prefer it over shared documents.
        name = next((n for n in names if os.path.basename(n) == "_chat.txt"), names[0])
        with zip_ref.open(name) as source:
            data = source.read(MAX_CHAT_BYTES + 1)

    if len(data) > MAX_CHAT_BYTES:
        raise ValueError("The chat text is larger than 10 MB.")

    os.makedirs(extract_to, exist_ok=True)
    txt_path = os.path.join(extract_to, "chat.txt")
    with open(txt_path, "wb") as target:
        target.write(data)
    return txt_path


# ─── TIMESTAMP PARSER ─────────────────────────────────────────────────────────
# Takes the raw timestamp string extracted by the regex (e.g. "12/05/2024, 10:30 AM")
# and tries to convert it into a real Python datetime object.
# It loops through every format in DATE_FORMATS and tries each one.
# The moment a format works, it returns the result immediately.
# If none of the formats match, it returns None instead of crashing the whole parser.

def parse_timestamp(raw: str, month_first: bool = False) -> Optional[datetime]:
    # Newer exports put a narrow no-break space before am/pm.
    raw = " ".join(raw.split())
    for fmt in date_formats(month_first):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


# ─── MEDIA DETECTOR ───────────────────────────────────────────────────────────
# Checks whether a message's content contains any of the media placeholder keywords.
# .lower() converts the content to lowercase first so the check is case-insensitive —
# "<Media Omitted>" and "<media omitted>" will both be caught.
# any() returns True as soon as it finds one match, without checking the rest.

def is_media_message(content: str) -> bool:
    return any(kw in content.lower() for kw in MEDIA_KEYWORDS)


# ─── SYSTEM MESSAGE DETECTOR ──────────────────────────────────────────────────

def is_system_message(sender: str, content: str) -> bool:
    lowered = content.lower()
    if lowered.lstrip("\u200e").startswith(ENCRYPTION_NOTICE):
        return True
    return content.startswith("\u200e") and any(kw in lowered for kw in SYSTEM_KEYWORDS)


# ─── MAIN PARSER FUNCTION ─────────────────────────────────────────────────────
# Takes the path to a WhatsApp .txt export and returns one Message per entry.
# Lines without a timestamp continue the message above them.

def parse_export(filepath: str) -> list[Message]:
    # utf-8-sig drops the byte order mark some exports start with.
    with open(filepath, 'r', encoding='utf-8-sig') as f:
        lines = [line.strip() for line in f if line.strip()]

    matches = [ENTRY_PATTERN.match(line) for line in lines]
    month_first = is_month_first([m.group(1) for m in matches if m])

    messages = []
    current = None

    for line, match in zip(lines, matches):
        if match:
            if current:
                messages.append(current)
                current = None

            raw_time, rest = match.groups()
            entry = SENDER_PATTERN.match(rest)
            if not entry:
                continue  # a system event with no sender

            sender, content = entry.group(1).strip(), entry.group(2).strip()
            current = Message(
                timestamp=parse_timestamp(raw_time, month_first),
                sender=sender,
                content=content,
                is_media=is_media_message(content),
                is_system=is_system_message(sender, content)
            )

        elif current:
            current.content += "\n" + line

    if current:
        messages.append(current)

    return messages
