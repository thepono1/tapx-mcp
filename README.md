# tapx

Any video URL in, an accurate transcript out. Built for agents.

- **Captions first.** Most YouTube videos already have a transcript. tapx fetches it in about 1.5 seconds at no cost.
- **Speech-to-text fallback.** No captions (TikTok, Instagram, X, Vimeo, podcasts)? tapx downloads the audio and walks a chain: Deepgram nova-3, then Groq Whisper, then OpenAI Whisper, then a local Whisper model. The first one that works wins, and every failure is reported.
- **Names spelled right.** Proper nouns from the title and description are passed to the transcriber as hints, which reduces the usual Whisper mangling of unusual names.
- **Cached.** Every URL form of the same YouTube video shares one cache entry, so a repeat request is instant.

Works on any site yt-dlp supports.

## Quickest: use the hosted version

No install and no speech-to-text key. Add a card and your first 10 videos (up to 10 minutes of speech) are free. If you ask for an 11th, the card is charged $5 once, for 50 more videos and 2 hours of speech. It never renews.

- **Claude:** Connectors, Add, Add custom connector, paste `https://tapx.glideops.co.uk/mcp`, then sign in. [Step by step](https://tapx.glideops.co.uk/guides/claude)
- **ChatGPT:** Plugins, Add, Add custom MCP server, paste the same address, then sign in. [Step by step](https://tapx.glideops.co.uk/guides/chatgpt)
- **Claude Code:** `claude mcp add --transport http tapx https://tapx.glideops.co.uk/mcp`, then run `/mcp` to sign in.
- **Your own code:** [the API](https://tapx.glideops.co.uk/guides/api)

[Prices](https://tapx.glideops.co.uk/#pricing) start at $5. It is not sold in the European Union yet. Everything below is the free version, which you run yourself.

<!-- mcp-name: io.github.thepono1/tapx -->

## Run it yourself in the Claude app

1. Download [tapx-mcp.mcpb](https://github.com/thepono1/tapx-mcp/releases/latest/download/tapx-mcp.mcpb).
2. Double-click it and choose Install.
3. Ask: "transcribe https://youtu.be/PSdjaUhuhyo".

## Use it from Claude Code or another MCP client

Needs [uv](https://docs.astral.sh/uv/).

```bash
claude mcp add tapx -- uvx --from git+https://github.com/thepono1/tapx-mcp tapx-mcp
```

Then ask: "transcribe https://youtu.be/PSdjaUhuhyo". It runs on your machine. Captioned videos need no key.
For the rest, set a speech-to-text key from the table below.

## Run it yourself for ChatGPT or claude.ai

These need a web address. Run tapx on a machine you control and put an HTTPS tunnel in front of it:

```bash
TAPX_MCP_PATH="/$(openssl rand -hex 24)" tapx-mcp    # serves on 127.0.0.1:3013 (TAPX_MCP_PORT to change)
```

Add `https://<your tunnel><that path>` as a custom connector with no authentication. Keep the address private:
anyone who has it can use your server and your speech-to-text keys.

## Use it from the command line or Python

```bash
uv tool install "tapx[server] @ git+https://github.com/thepono1/tapx-mcp"   # [server,local] adds offline Whisper on CPU
tapx "https://youtu.be/PSdjaUhuhyo"    # prints the transcript
tapx --lang es "<url>"                 # spoken language, default en
tapx --json --stt "<url>"              # full result, force speech-to-text
```

Speech-to-text needs [ffmpeg](https://ffmpeg.org), and YouTube audio also needs [deno](https://deno.com).

```python
from tapx import transcribe
r = transcribe("https://youtu.be/PSdjaUhuhyo")
print(r["method"], r["text"])
```

## Self-host (free)

```bash
cp .env.example .env    # add any STT keys you have; none are needed for captioned videos
docker compose up -d
curl -s localhost:3012/v1/transcribe -H 'content-type: application/json' \
  -d '{"url":"https://youtu.be/PSdjaUhuhyo"}'
```

`GET /health` lists which backends are active.

| Env | Purpose |
|---|---|
| `DEEPGRAM_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY` | Enable each speech-to-text backend |
| `TAPX_LOCAL=0` | Disable the local Whisper fallback |
| `TAPX_LOCAL_MODEL` | faster-whisper model name (default `large-v3-turbo`; ignored when `mlx_whisper` is installed) |
| `TAPX_API_KEYS` | Comma-separated keys. When set, requests need `Authorization: Bearer <key>` |
| `TAPX_PROXY` | Proxy for all YouTube traffic (YouTube rate-limits datacenter IPs) |
| `TAPX_COOKIES_FILE` | cookies.txt for yt-dlp |
| `TAPX_CACHE_DIR` | Cache location (default `~/.cache/tapx`) |

## Privacy and terms

tapx collects no usage data. When a speech-to-text key is set, the audio and name hints from the title and description go to that provider.
You are responsible for having the right to transcribe a video and for following its site's terms.

## License

AGPL-3.0. You can self-host and modify it freely. If you offer a modified version as a network service, you must publish your changes.
