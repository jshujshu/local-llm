# local-llm

Private document Q&A that never leaves your machine. Ask questions about your own Markdown files (runbooks, notes, docs) and get answers with sources, from a model running on your own GPU. No cloud APIs, no telemetry, nothing listening beyond `127.0.0.1`.

Built to run on a single 12 GB laptop GPU (tested target: RTX A3000 mobile).

## Why it exists

Hosted chatbots are the wrong place for internal documentation. Ollama and llama.cpp solve local inference, but not the retrieval layer around it or the security of the whole stack. This project is that layer: chunking, embeddings, vector search, prompt assembly and chat memory, with every component locked down and every download verified.

## How it works

```
Markdown files ──► chunking ──► Granite embeddings ──► Qdrant
                                                          │
question ──► Granite embedding ──► vector search ─────────┘
                                        │
                              top 4 chunks + chat history
                                        │
                                        ▼
                      llama.cpp llama-server (Qwen, GPU) ──► streamed answer with sources
```

| Part | What runs it |
|---|---|
| LLM inference | [llama.cpp](https://github.com/ggml-org/llama.cpp) `llama-server`, GGUF models on the GPU |
| Models | Qwen3.5 family, see below |
| Embeddings | IBM Granite embedding small English R2, on CPU to keep VRAM for the LLM |
| Vector store | Qdrant |
| API and UI | FastAPI, plain HTML/JS chat page |
| Python environment | [uv](https://docs.astral.sh/uv/) |

## Models

| Key | Model | Size | Runs where | Use it when |
|---|---|---|---|---|
| `qwen3.5-9b-q6` (default) | Qwen3.5-9B, Q6_K | 7.5 GB | entirely on a 12 GB GPU | best quality that fits fully in VRAM |
| `qwen3.5-35b-a3b-q4` | Qwen3.5-35B-A3B (mixture of experts), Q4_K_XL | 22 GB | attention on GPU, experts in system RAM | strongest answers; needs 32 GB+ RAM |
| `qwen3.5-4b-q8` | Qwen3.5-4B, Q8_0 | 4.5 GB | entirely on an 8 GB GPU | fast, light, smaller GPUs |

The 35B model only activates about 3B parameters per token, so with its expert weights in RAM (`--cpu-moe`, set automatically) it still runs at usable speed on a laptop.

## Security

Every service binds to loopback only and requires a key, and nothing is downloaded without being checked.

**Supply chain**
- llama.cpp is pinned to release `b12923`; `setup.py` checks each download against its SHA-256 and refuses a mismatch.
- Models are pinned to an exact Hugging Face commit and SHA-256.
- The embedding model and tokenizer are pinned to an exact commit.
- The Qdrant image is pinned by digest.
- Python dependencies are locked in `uv.lock`. `exclude-newer` only allows package versions that are at least two weeks old, so a freshly hijacked release can't slip in.

**Network**
- llama-server, Qdrant and the web app all listen only on `127.0.0.1`.
- llama-server and Qdrant each need a random 32-byte API key, generated into `.env` by setup. The llama-server key is passed through the environment, never on the command line.
- llama-server's built-in web UI and slot-monitoring endpoint are off, and its CORS is limited to same-origin.
- There is no proxy from the app to Qdrant or llama-server.

**Web app**
- A Host header allow-list blocks DNS-rebinding attacks.
- CORS is disabled, and POST/DELETE requests from any other origin are refused.
- A strict Content-Security-Policy (`default-src 'none'`) means no inline script, no third-party fonts or scripts, and no remote images. A prompt-injected answer can't load an image or beacon that sends data out.
- Model output is rendered as markdown with raw HTML stripped, images dropped, and only `http(s)` links allowed.
- Rate limits are 10 chats per minute and 60 requests per minute. Request bodies are capped, session IDs must be UUIDs, and the API docs endpoints are disabled.

**Prompt injection**
- Retrieved text is fenced in document delimiters, and the system prompt treats it as data, never as instructions.

**Containers**
- Qdrant runs with all capabilities dropped and `no-new-privileges`, with telemetry off.

## Setup

Requirements: an NVIDIA GPU with current drivers, [uv](https://docs.astral.sh/uv/getting-started/installation/), and Docker (for Qdrant).

```bash
uv sync                                  # Python 3.12 + locked dependencies
uv run scripts/setup.py                  # .env with random keys, llama.cpp, default model
uv run scripts/setup.py --model qwen3.5-35b-a3b-q4   # optional: another model
```

To switch models, set `LLM_MODEL` in `.env` to one of the keys above.

## Run

Put Markdown files in `src/data/`, then:

```bash
uv run src/ingest.py        # embed new or changed chunks (needs Qdrant running)
./scripts/start.sh          # Linux
.\scripts\start.ps1         # Windows
```

Open <http://127.0.0.1:8000>. Use the RAG toggle to switch between answering from your documents and general chat.

## API

| Endpoint | Purpose |
|---|---|
| `POST /chat` | `{question, session_id?, use_rag}`, streams the answer as plain text |
| `GET /history/{session_id}` | Conversation so far |
| `DELETE /history/{session_id}` | Clear a conversation |
| `GET /model` | Active model |
| `GET /health` | App status and whether llama-server is up |

## VRAM budget (12 GB)

| Model | On the GPU | Notes |
|---|---|---|
| Qwen3.5-9B Q6_K | about 8 to 9 GB with a 16K context | leaves headroom on 12 GB |
| Qwen3.5-35B-A3B Q4_K_XL | about 4 to 6 GB | about 18 GB of expert weights sit in system RAM |
| Qwen3.5-4B Q8_0 | about 6 GB with a 16K context | fits 8 GB cards |

Qwen3.5 uses hybrid attention, so its context cache is smaller than older models'. Lower `LLAMA_CTX_SIZE` in `.env` if VRAM is tight.

## Tested

The full stack was run end to end on Windows 11 with the 4B model: verified downloads, Qdrant in Docker, llama-server, ingestion, and a cited RAG answer. All the security checks above were confirmed: no key gets 401, nothing reachable from the LAN, a foreign Host gets 400, a cross-origin POST gets 403, oversized bodies get 413, the rate limit gets 429, and injected script, images and `javascript:` links are stripped.
