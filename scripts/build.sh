#!/bin/sh
set -eu
revision="$(cat /build-input/upstream.sha)"
jobs="${BUILD_JOBS:-2}"
case "$jobs" in ''|*[!0-9]*|0) echo "Invalid BUILD_JOBS" >&2; exit 1 ;; esac
git init /src
git -C /src remote add origin https://github.com/tdlib/telegram-bot-api.git
git -C /src fetch --depth 1 origin "$revision"
git -C /src checkout --detach FETCH_HEAD
test "$(git -C /src rev-parse HEAD)" = "$revision"
git -C /src submodule update --init --recursive --depth 1
# Separate repositories: TDLib is an upstream submodule, not a Bot API directory.
test "$(git -C /src/td rev-parse HEAD)" = f10611ee1f03f91ddae8185483a1ccfd3d664668
git -C /src apply --check /build-input/bot-api-trace.patch
git -C /src/td apply --check /build-input/tdlib-trace.patch
git -C /src apply /build-input/bot-api-trace.patch
git -C /src/td apply /build-input/tdlib-trace.patch
mkdir -p /out
{
    printf 'Bot API: '; git -C /src rev-parse HEAD
    printf 'TDLib: '; git -C /src/td rev-parse HEAD
    printf 'Diagnostics: rich-emoji-trace-v1\n'
} | tee /out/upstream-versions.txt
cmake -S /src -B /src/build -DCMAKE_BUILD_TYPE=Release
cmake --build /src/build --target telegram-bot-api --parallel "$jobs"
install -m 755 /src/build/telegram-bot-api /out/telegram-bot-api
