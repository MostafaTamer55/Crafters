"""Point the Telegram bot at the deployed server (or switch back to long polling).

    python scripts/set_webhook.py https://your-app.vercel.app/webhook/telegram
    python scripts/set_webhook.py --delete        # back to local polling

Reads TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET from .env. The same secret must be set
in the Vercel project's environment variables.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import get_settings  # noqa: E402
from src.telegram import TelegramClient  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("url", nargs="?", help="public https URL ending in /webhook/telegram")
    parser.add_argument("--delete", action="store_true", help="remove the webhook")
    args = parser.parse_args()

    settings = get_settings()
    client = TelegramClient(settings)
    if not client.configured:
        print("TELEGRAM_BOT_TOKEN is not set in .env")
        return 1

    if args.delete:
        await client.delete_webhook()
        print("Webhook removed. Local polling can be used again.")
        return 0

    url = (args.url or settings.telegram_webhook_url).strip()
    secret = settings.telegram_webhook_secret.strip()
    if not url.startswith("https://"):
        print("Give the public https URL, e.g. https://your-app.vercel.app/webhook/telegram")
        return 1
    if not secret:
        print("TELEGRAM_WEBHOOK_SECRET is not set in .env (any long random string).")
        return 1
    await client.set_webhook(url, secret)
    print(f"Webhook set to {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
