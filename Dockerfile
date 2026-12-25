FROM python:3.12-slim
# deno solves YouTube's JS challenges for yt-dlp audio downloads; ffmpeg converts and chunks audio
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
ARG EXTRAS=server
RUN pip install --no-cache-dir ".[${EXTRAS}]"
RUN useradd -m -u 10001 tapx && mkdir -p /data && chown tapx /data
USER tapx
ENV TAPX_CACHE_DIR=/data
EXPOSE 3012
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:3012/health')"
CMD ["tapx", "serve", "--host", "0.0.0.0", "--port", "3012"]
