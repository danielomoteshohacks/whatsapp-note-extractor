# WhatsApp Note Extractor

A small Flask app that reads a WhatsApp group chat export and helps you find what matters in it: links, deadlines, announcements, questions and shared files. Built for the IEEE CS x GCE AI/ML Track.

It is not deployed anywhere yet. [DEPLOY.md](DEPLOY.md) explains how to host it for free.

## What it does

- Accepts a `.zip` or `.txt` export from Android or iPhone.
- Shows a dashboard: message, member and active day counts, busiest day and hour, top contributors, common words and two charts.
- Five filters: links, deadlines, announcements, questions and files. They use keyword and pattern rules, including common Nigerian Pidgin phrases.
- With Azure AI Language configured, tags dates, links, people and other entities, and extracts key phrases.
- With a Gemini key, answers questions about the chat. It picks up to about 60 messages by keyword matching and asks Gemini to answer from those. There is no vector search.

Without the keys, the dashboard and filters still work and the app says what is switched off.

## Screenshots

Taken from the app running locally with the [synthetic sample chat](samples/) and no API keys.

![Upload page](docs/screenshots/upload.png)
![Dashboard](docs/screenshots/dashboard.png)
![Charts and contributors](docs/screenshots/charts.png)
![Deadlines filter](docs/screenshots/deadlines.png)

## Stack

Python 3.12, Flask, Jinja templates, Chart.js, Azure AI Language, Google Gemini (`google-genai`), pytest.

## Setup

```bash
git clone https://github.com/danielomoteshohacks/whatsapp-note-extractor.git
cd whatsapp-note-extractor
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # optional: add your keys
python app.py
```

Open http://localhost:5000 and upload `samples/synthetic_chat.zip`.

To export your own chat in WhatsApp: open the group, choose **Export chat**, then **Without media**.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Azure and Gemini are replaced with fake clients, so no keys are needed. All test data is made up. CI runs the same tests.

## Privacy

- With keys configured, message text is sent to Microsoft Azure and, when you ask a question, to Google.
- The upload is deleted after parsing. Parsed messages stay in server memory, visible only to the browser that uploaded them, for up to an hour.
- Never commit a real chat. `.gitignore` blocks `.zip` files and default export names.

## Limitations

- Azure and Gemini have been tested only against stand-ins in the latest round of work, not the live services. Model answers can be wrong.
- The filters are keyword rules, so they miss things and sometimes include the wrong message.
- Only the newest 500 messages are sent to Azure (change with `AZURE_MAX_MESSAGES`). Large chats take a while.
- Chats are lost when the server restarts, and the app runs as a single process.
- There are no user accounts or rate limits. On a public deployment, anyone can use your API quota.
- Day/month order is guessed per file. A month-first export where no day is above 12 will be read as day-first.
- Charts load Chart.js from a CDN, so they need internet access.

## License

[MIT](LICENSE)
