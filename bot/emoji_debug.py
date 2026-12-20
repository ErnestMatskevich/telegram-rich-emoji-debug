"""Small, dependency-free Telegram Rich Message reproduction bot."""
import datetime as dt
import getpass
import hashlib
import hmac
import json
import os
import pathlib
import re
import secrets
import time
import urllib.error
import urllib.request

EMOJI = "5276324072815375359"
PREFIX = "emoji-debug:"
LOG = pathlib.Path(os.environ.get("DEBUG_LOG_PATH", "emoji-debug-v2.jsonl"))
SALT = secrets.token_bytes(32)
ALLOWED = ["message", "channel_post", "inline_query", "callback_query"]


MODES = {
    "html": ("html", False),
    "html-skip": ("html", True),
    "json": ("blocks", False),
    "json-skip": ("blocks", True),
}


def rich(revision, mode="html"):
    fmt, skip = MODES[mode]
    callback = f"{PREFIX}{mode}:{revision}"
    if fmt == "html":
        body = {"html": (
            "<h2>Rich Emoji Debug</h2>"
            f'<p><tg-emoji emoji-id="{EMOJI}">❤️</tg-emoji> Revision: {revision}</p>'
            f'<p><tg-button type="callback_data" style="primary" data="{callback}">Edit message</tg-button></p>'
        )}
    else:
        body = {"blocks": [
            {"type": "heading", "size": 2, "text": "Rich Emoji Debug"},
            {"type": "paragraph", "text": [
                {"type": "custom_emoji", "custom_emoji_id": EMOJI, "alternative_text": "❤️"},
                f" Revision: {revision}",
            ]},
            {"type": "paragraph", "text": {
                "type": "button", "button": {
                    "text": "Edit message", "style": "primary", "callback_data": callback,
                },
            }},
        ]}
    if skip:
        body["skip_entity_detection"] = True
    return body


def inline_result(mode):
    return {
        "type": "article", "id": f"debug-v2-{mode}",
        "title": f"Debug: {mode}", "description": "Send, then press Edit message",
        "input_message_content": {"rich_message": rich(0, mode)},
    }


def emoji_ids(obj):
    if isinstance(obj, dict):
        return ([obj["custom_emoji_id"]] if obj.get("type") == "custom_emoji" and "custom_emoji_id" in obj else []) + [
            ident for value in obj.values() for ident in emoji_ids(value)
        ]
    if isinstance(obj, list):
        return [ident for value in obj for ident in emoji_ids(value)]
    return []


def pseudonym(value):
    return hmac.new(SALT, str(value).encode(), hashlib.sha256).hexdigest()[:16]


def scrub(obj):
    if isinstance(obj, list):
        return [scrub(x) for x in obj]
    if not isinstance(obj, dict):
        return obj
    result = {}
    for key, value in obj.items():
        if key in {"from", "sender_chat", "forward_origin", "via_bot", "username",
                   "first_name", "last_name", "title", "phone_number", "invite_link",
                   "author_signature", "quote", "reply_to_message",
                   "external_reply", "text", "query"}:
            # Only preserve whether a reply existed, not the original message.
            if key in {"reply_to_message", "external_reply"}:
                result[key + "_present"] = True
            continue
        if key in {"id", "chat_id", "message_id", "inline_message_id",
                   "callback_query_id", "inline_query_id", "message_thread_id",
                   "chat_instance", "update_id"}:
            result[key] = pseudonym(value)
        else:
            result[key] = scrub(value)
    return result


def event(kind, **fields):
    line = json.dumps({"time": dt.datetime.now(dt.timezone.utc).isoformat(),
                       "event": kind, **scrub(fields)}, ensure_ascii=False)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    if os.environ.get("DEBUG_LOG_STDOUT") == "1":
        print(line, flush=True)


class ApiError(Exception):
    pass


class API:
    def __init__(self, base, token):
        self.base = base.rstrip("/")
        self.token = token

    def call(self, method, **payload):
        req = urllib.request.Request(
            f"{self.base}/bot{self.token}/{method}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                response = json.load(resp)
        except urllib.error.HTTPError as error:
            try:
                response = json.load(error)
            except (ValueError, OSError):
                response = {"ok": False, "error_code": error.code, "description": "Non-JSON HTTP error"}
        except (OSError, ValueError) as error:
            event("transport_error", method=method, error_type=type(error).__name__)
            raise ApiError(f"{method}: transport error ({type(error).__name__})") from None
        if method != "getUpdates" or not response.get("ok"):
            # Avoid disclosing bot token even if an upstream error echoes it.
            safe = json.loads(json.dumps(response).replace(self.token, "[REDACTED]"))
            event("api", method=method, request=payload, response=safe, response_custom_emoji_ids=emoji_ids(safe.get("result")))
        if not response.get("ok"):
            desc = str(response.get("description", "Unknown error")).replace(self.token, "[REDACTED]")
            raise ApiError(f"{method}: {response.get('error_code')} {desc}")
        return response.get("result")


def handle(api, update):
    if "inline_query" in update:
        iq = update["inline_query"]
        event("inline_query", chat_type=iq.get("chat_type"), premium=iq.get("from", {}).get("is_premium", False))
        results = [inline_result(mode) for mode in MODES] if iq.get("query", "").strip().lower() == "test" else []
        api.call("answerInlineQuery", inline_query_id=iq["id"], results=results, cache_time=0, is_personal=True)
        return
    if "callback_query" in update:
        cb = update["callback_query"]
        match = re.fullmatch(re.escape(PREFIX) + r"(?:(html|html-skip|json|json-skip):)?(\d{1,8})", cb.get("data", ""))
        if not match:
            api.call("answerCallbackQuery", callback_query_id=cb["id"])
            return
        mode = match.group(1) or "html"
        revision = int(match.group(2)) + 1
        msg = cb.get("message", {})
        if cb.get("inline_message_id"):
            target = {"inline_message_id": cb["inline_message_id"]}
        elif msg.get("chat") and "message_id" in msg:
            target = {"chat_id": msg["chat"]["id"], "message_id": msg["message_id"]}
        else:
            api.call("answerCallbackQuery", callback_query_id=cb["id"], text="Missing message identifier")
            return
        event("edit_requested", target=target, revision=revision, mode=mode,
              chat_type=msg.get("chat", {}).get("type"),
              reply_present=None if not msg else bool(msg.get("reply_to_message") or msg.get("external_reply")),
              premium=cb.get("from", {}).get("is_premium", False))
        # Acknowledge before the edit, and never retry with fallback emojis.
        api.call("answerCallbackQuery", callback_query_id=cb["id"])
        api.call("editMessageText", **target, rich_message=rich(revision, mode))
        print(f"Edited {mode}: revision {revision} ({'inline' if 'inline_message_id' in target else 'direct'}). Check appearance in Telegram.")
        return
    msg = update.get("message") or update.get("channel_post")
    if not msg:
        return
    command = (msg.get("text") or "").split(maxsplit=1)
    if not command:
        return
    verb = command[0].split("@", 1)[0].lower()
    if verb == "/start":
        api.call("sendMessage", chat_id=msg["chat"]["id"],
                 text="Use /rich or /richreply with optional mode: html, html-skip, json, json-skip. Inline: @this_bot test. Press Edit message.")
    elif verb in {"/rich", "/richreply"}:
        mode = command[1].strip().lower() if len(command) > 1 else "html"
        if mode not in MODES:
            return
        target = {"chat_id": msg["chat"]["id"]}
        if msg.get("is_topic_message") and msg.get("message_thread_id"):
            target["message_thread_id"] = msg["message_thread_id"]
        if verb == "/richreply":
            target["reply_parameters"] = {"message_id": msg["message_id"]}
        event("direct_send", chat_type=msg["chat"]["type"], reply=verb == "/richreply", mode=mode)
        api.call("sendRichMessage", **target, rich_message=rich(0, mode))


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token and os.environ.get("DEBUG_REQUIRE_TOKEN") == "1":
        raise SystemExit("Missing test bot token.")
    token = token or getpass.getpass("Test bot token (hidden): ")
    token = token.strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Invalid bot token format.")
    base = os.environ.get("TELEGRAM_BOT_API_URL", "https://api.telegram.org")
    # Only use a trusted endpoint. Do not send a token to an arbitrary proxy.
    if not (base == "https://api.telegram.org" or
            re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):\d+", base)):
        raise SystemExit("Only official API or loopback HTTP endpoint is supported.")
    api = API(base, token)
    try:
        me = api.call("getMe")
        if me["username"].casefold() != "richemojidebugbot":
            raise SystemExit("Wrong bot. Expected @RichEmojiDebugBot.")
        if api.call("getWebhookInfo").get("url"):
            raise SystemExit("Webhook is configured. Stop it yourself before using polling.")
    except ApiError as e:
        raise SystemExit(str(e)) from None
    print(f"Running @{me['username']}. Inline query: @{me['username']} test")
    print(f"Logs: {LOG.resolve()}. Ctrl+C stops the bot.")
    offset = None
    while True:
        params = {"timeout": 25, "allowed_updates": ALLOWED}
        if offset is not None:
            params["offset"] = offset
        try:
            updates = api.call("getUpdates", **params)
        except ApiError as e:
            print(e)
            time.sleep(5)
            continue
        for update in updates:
            offset = update["update_id"] + 1
            try:
                handle(api, update)
            except ApiError as e:
                print(e)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
