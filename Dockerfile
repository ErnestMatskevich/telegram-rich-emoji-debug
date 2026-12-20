FROM debian:bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates git cmake build-essential gperf libssl-dev zlib1g-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*
ARG BUILD_JOBS=2
COPY scripts/build.sh scripts/upstream.sha /build-input/
COPY patches/bot-api-trace.patch patches/tdlib-trace.patch /build-input/
RUN sh /build-input/build.sh

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libssl3 zlib1g libstdc++6 libatomic1 python3 tini \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /out/telegram-bot-api /usr/local/bin/telegram-bot-api
COPY --from=build /out/upstream-versions.txt /app/upstream-versions.txt
WORKDIR /app
COPY bot/ /app/bot/
COPY scripts/start.py /app/scripts/start.py
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["/usr/bin/tini","--"]
CMD ["python3","/app/scripts/start.py"]
