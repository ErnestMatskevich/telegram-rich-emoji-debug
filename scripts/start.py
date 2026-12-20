"""Run a private Bot API and (optionally) the diagnostic poller."""
import os
import pathlib
import signal
import socket
import subprocess
import sys
import time

ROOT = pathlib.Path("/app")
PORT = 8081
children = []
stopping = False


def stop(signum=None, frame=None):
    global stopping
    stopping = True
    for p in reversed(children):
        if p.poll() is None:
            p.terminate()


def wait_for_port(server, timeout=60):
    deadline = time.monotonic() + timeout
    while not stopping and time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("Bot API exited before listening")
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("Bot API did not open its loopback port")


def main():
    for key in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH"):
        if not os.environ.get(key):
            raise SystemExit(f"Missing Railway variable: {key}")
    run_bot = os.environ.get("DEBUG_RUN_BOT", "0")
    if run_bot not in ("0", "1"):
        raise SystemExit("DEBUG_RUN_BOT must be 0 or 1")
    if run_bot == "1" and not os.environ.get("TELEGRAM_BOT_TOKEN"):
        raise SystemExit("Missing test bot token")
    state = pathlib.Path(os.environ.get("DEBUG_DATA_DIR", "/data")).resolve()
    state.mkdir(parents=True, exist_ok=True)
    (state / "telegram").mkdir(exist_ok=True)
    print((ROOT / "upstream-versions.txt").read_text(), flush=True)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    # The server reads its API credentials from the environment, not argv.
    server_env = dict(os.environ)
    server_env.pop("TELEGRAM_BOT_TOKEN", None)
    server = subprocess.Popen([
        "/usr/local/bin/telegram-bot-api",
        "--http-ip-address=127.0.0.1", f"--http-port={PORT}",
        f"--dir={state / 'telegram'}", "--verbosity=0",
    ], env=server_env)
    children.append(server)
    try:
        wait_for_port(server)
        print("Bot API is listening on loopback; Telegram authentication not yet verified.", flush=True)
        if run_bot == "1" and not stopping:
            bot_env = dict(os.environ)
            bot_env.pop("TELEGRAM_API_ID", None)
            bot_env.pop("TELEGRAM_API_HASH", None)
            bot_env.update(TELEGRAM_BOT_API_URL=f"http://127.0.0.1:{PORT}",
                           DEBUG_LOG_PATH=str(state / "emoji-debug.jsonl"),
                           DEBUG_LOG_STDOUT="1",
                           DEBUG_REQUIRE_TOKEN="1")
            bot = subprocess.Popen([sys.executable, "-u", str(ROOT / "bot/emoji_debug.py")],
                                   env=bot_env)
            children.append(bot)
        else:
            print("API-only mode. No bot account will be logged in. Migrate the TEST bot, then set DEBUG_RUN_BOT=1.", flush=True)
        while not stopping:
            for proc in children:
                if proc.poll() is not None:
                    print(f"Child process exited: {proc.returncode}", flush=True)
                    return 1
            time.sleep(0.5)
        return 0
    finally:
        stop()
        for proc in reversed(children):
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    sys.exit(main())
