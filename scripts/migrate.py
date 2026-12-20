"""Explicit, one-time cloud logout of the test bot. Run locally using Python."""
import getpass
import json
import re
import sys
import urllib.request
import urllib.error


def call(token, method):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=b"{}", headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.load(resp)
    except (OSError, ValueError):
        raise SystemExit(f"{method} failed; no automatic retry. Check Telegram connectivity.") from None
    if not body.get("ok"):
        raise SystemExit(f"{method} failed ({body.get('error_code')}); no automatic retry.")
    return body.get("result")


def main():
    token = getpass.getpass("TEST bot token (hidden): ").strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Invalid token format.")
    me = call(token, "getMe")
    username = me["username"]
    if username.casefold() != "richemojidebugbot":
        raise SystemExit("Wrong bot. This script only migrates @RichEmojiDebugBot.")
    if call(token, "getWebhookInfo").get("url"):
        raise SystemExit("Webhook configured: stop it manually before migration.")
    print(f"Verified @{username}. Stop all cloud pollers first. Cloud re-login is blocked for 10 minutes.")
    if input("Type LOGOUT to continue: ").strip() != "LOGOUT":
        raise SystemExit("Cancelled.")
    if call(token, "logOut") is not True:
        raise SystemExit("Unexpected logout response. Do not retry blindly.")
    print("Cloud logout succeeded. Enable DEBUG_RUN_BOT=1 on Railway.")


if __name__ == "__main__":
    main()
