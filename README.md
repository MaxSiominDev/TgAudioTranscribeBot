# Telegram Voice Transcript Bot

A small Telegram bot that transcribes voice messages and circle videos using the OpenAI API.
It runs on DigitalOcean Functions.

## Features

- Detects the language automatically, including Russian, English, and Hebrew.
- Supports forwarded voice messages and circle videos.
- Restricts access by Telegram user ID and works in private chats only.
- Validates incoming webhooks with a secret token.
- Splits long transcripts into multiple Telegram messages.

## Requirements

- A Telegram bot token from [@BotFather](https://t.me/BotFather).
- An [OpenAI API key](https://platform.openai.com/api-keys).
- A DigitalOcean account and [`doctl`](https://docs.digitalocean.com/reference/doctl/).
- Python 3.13 or newer for local tests.
- FFmpeg on `PATH` for local tests.

## Configuration

Copy `.env.example` to `.env` and fill in the values below.

| Variable | Required | Description |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | yes | Token from BotFather. |
| `OPENAI_API_KEY` | yes | OpenAI API key. |
| `ALLOWED_USER_IDS` | yes | Comma-separated Telegram user IDs. At least one ID is required. |
| `TRANSCRIBE_MODEL` | no | Transcription model. Defaults to `gpt-transcribe`. |
| `TELEGRAM_WEBHOOK_SECRET` | yes | Secret used to verify Telegram webhook requests. |
| `DO_API_KEY_ID` | yes | DigitalOcean namespace access key ID. |
| `DO_API_SECRET` | yes | DigitalOcean namespace secret key. |

Messages from other users and group chats are ignored. The bot logs the user ID
of ignored messages to help with initial setup.

## Deployment

1. Create a DigitalOcean Functions namespace and a namespace access key pair
   under **Access & Security**.
2. Connect to the namespace with `doctl serverless connect <namespace>`.
3. Fill in `.env`. You can generate the webhook secret with `openssl rand -hex 32`.
4. Run `make deploy` and copy the URL of `bot/webhook` from the control panel.
5. Register the webhook with the same secret you put in `.env`.

```bash
curl "https://api.telegram.org/bot<TOKEN>/setWebhook" \
  -d "url=<WEBHOOK_URL>" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>" \
  -d 'allowed_updates=["message"]'
```

Send a voice message or video note from an allowed account. The bot replies with
`Transcribing...` and replaces it with the transcript when it is ready.

## Local development

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
ruff check .
ruff format --check .
```

Tests use mocked HTTP responses and do not call external APIs.

## Limitations

- Bots can download files up to 20 MB through the Telegram Bot API.
- The worker has a 15-minute execution limit.
- Failed API requests are not retried automatically. Resend the message to try again.
- Telegram webhook retries can occasionally cause duplicate replies.

## Privacy

Audio is sent to the OpenAI API for transcription. For circle videos, the worker extracts
the audio track in memory and sends only that track. The bot does not store recordings
or transcripts. Function logs contain metadata such as user IDs, duration, file size,
and outcome, along with brief error descriptions. Recordings, transcript text, bot
tokens, and API keys are never logged.

## License

MIT. See [LICENSE](LICENSE).
