# Deploying for free, from a phone

Uses Render's free web service, which did not ask for a card when this was written (December 2026). Terms change, so check the sign-up page. A free service sleeps after 15 minutes without traffic, takes about a minute to wake, and forgets uploaded chats when it does.

## 1. Keys (all optional)

The app runs without them and says which features are off.

- **Gemini**, for question answering: create a key at https://aistudio.google.com/apikey.
- **Azure AI Language**, for entity and key phrase extraction: if you already have a resource, copy its key and endpoint from the Azure portal under **Keys and Endpoint**. If not, a university email can sign up for [Azure for Students](https://azure.microsoft.com/free/students) without a card. Then create a **Language service** on the free **F0** tier.

## 2. Deploy

1. Sign up at https://render.com with GitHub.
2. **New > Web Service**, and pick `whatsapp-note-extractor`.
3. Settings:
   - Language: Python 3
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn --workers 1 --threads 8 --timeout 300 --bind 0.0.0.0:$PORT app:app`
   - Instance Type: **Free**
4. Environment variables: `FLASK_SECRET_KEY` (any long random text), plus `GEMINI_API_KEY`, `AZURE_LANGUAGE_KEY` and `AZURE_LANGUAGE_ENDPOINT` if you have them.
5. Tap **Deploy Web Service** and wait for "Live".

Keep the number of workers at 1. Uploaded chats live in the worker's memory.

## 3. Check it

Open the address, upload [samples/synthetic_chat.zip](samples/synthetic_chat.zip) (download it to your phone from GitHub first), open each filter and ask one question. Add the link to the README only after this works.

Do not test a public deployment with a real chat. The Gemini free tier may use what you send to improve Google's models.
