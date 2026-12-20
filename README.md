# Telegram Rich Emoji Debug

Minimal reproduction for [#880](https://github.com/tdlib/telegram-bot-api/issues/880)
and [#904](https://github.com/tdlib/telegram-bot-api/issues/904).
No Watch Tracker backend, posters, aiogram, or database.

## Observations (cloud Bot API, 20–21 Dec 2026)

| Format | Basic group | Supergroup, standalone | Supergroup, reply |
|---|---|---|---|
| HTML | preserved | fallback | preserved |
| HTML + skip_entity_detection | preserved | fallback | preserved |
| Structured blocks | preserved | fallback | preserved |
| Blocks + skip_entity_detection | preserved | fallback | preserved |

All 29 edit calls succeeded. The emoji appearance was checked in the Telegram
client, not inferred from the successful API response. No claim is made yet
about which component is defective.

## Railway deployment (no local Docker or WSL)

Create an independent Railway project and deploy this repository's main branch.
The root Dockerfile is auto-detected. Use one replica, no public domain, and no
public TCP proxy. The service listens only on 127.0.0.1:8081 inside the container.
No public healthcheck is required. If a volume is available, mount it at /data
to persist the diagnostic logs and Bot API credentials/session. Never share that
volume or raw TDLib logs.

In the service Variables add:
- TELEGRAM_API_ID and TELEGRAM_API_HASH (from my.telegram.org).
- DEBUG_RUN_BOT=0 (baseline API-only startup; default is 0).
- TELEGRAM_BOT_TOKEN (only @RichEmojiDebugBot; not needed until phase two).

The build checks out the official Bot API revision in scripts/upstream.sha
and its pinned TDLib submodule, then compiles in Release mode. Diagnostic-only patches are applied to
upstream sources (see patches/README.md). Default BUILD_JOBS is 2 to limit compiler memory; a Railway
build variable can override the Docker build argument if needed. The startup
log prints both upstream commit hashes. The local HTTP listener alone does not
prove Telegram/MTProto connectivity.

Railway auto-detects Dockerfile. No railway.toml is needed for this new service
(config-as-code for new services is deprecated). Keep root directory at /,
replicas at 1, restart policy On Failure (or Never during debugging), and
serverless/sleep disabled while testing. Do not add a public endpoint.

## Explicit migration — only after the build succeeds

1. Stop the old test script on your PC. Do not stop or change Watch Tracker.
2. Once Railway says the local API is listening, download this repo or just
   scripts/migrate.py and run `python scripts/migrate.py` on your PC (ordinary
   Python, no WSL or Docker). It verifies @RichEmojiDebugBot, checks that there
   is no webhook, and prompts for confirmation before cloud logOut.
3. Cloud logOut blocks cloud re-login for 10 minutes; see
   https://core.telegram.org/bots/api#logout.
4. Set TELEGRAM_BOT_TOKEN in Railway, then DEBUG_RUN_BOT=1 and redeploy.
5. The bot uses only the loopback Bot API. Wait for "Running @RichEmojiDebugBot".
   If startup/login fails, inspect the logs; do not repeatedly log out or use
   the production bot's token. Leave the volume/session intact.

To return to cloud Bot API, first stop the poller, then explicitly log out of
the local API (preserve its state until done), wait for any migration restriction,
and run the Python bot against the cloud. Never run two pollers concurrently.

## Testing

In each chat, type `@RichEmojiDebugBot test`. Send a new standalone message
for each format and press Edit message; repeat as a reply in the same chat.
For direct bot messages use /rich MODE or /richreply MODE (bot must be added).
There is no automatic edit on send and no fallback retry. Record visual results:
inline editMessageText returns True, not the resulting rich message.
The log contains pseudonymous identifiers; inline callback cannot itself reveal
reply status or chat type, so record these manually. Review logs before sharing.
The old and new messages use compatible callback format.

## C++ trace (after baseline reproduction)

Keep the existing Railway variables and test-bot session; no additional
cloud logOut is needed for this redeploy. The patched C++ build may take
as long as the initial build. Startup should print
`Diagnostics: rich-emoji-trace-v1`. See [patches/README.md](patches/README.md)
for the trace stages and interpretation. Test fresh inline messages one
at a time and copy only lines prefixed `[rich-emoji-trace]`.

## Local smoke tests

`python -m unittest discover -s tests -v`

The tests use fakes; they do not call Telegram. No token, API hash, private
chat logs, or TDLib database should ever be committed. This is a diagnostic
project; stop the Railway service when not in use to limit runtime costs.
