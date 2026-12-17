# api.py
#
# Local RAG chat API. Bind to 127.0.0.1 only (the start scripts do this).
#
# Hardening:
#   * Host header allow-list blocks DNS-rebinding attacks from other web pages.
#   * Same-origin check on state-changing requests; no CORS is enabled at all.
#   * Strict Content-Security-Policy: no inline script, no third-party loads,
#     no remote images, so a prompt-injected answer cannot exfiltrate data.
#   * Rate limits, request size limits, and strict session-ID validation.
#   * No proxy to Qdrant or llama-server; both stay private on loopback.

import re
import uuid

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from chat_memory import add_message, clear_session, get_history
from config import ALLOWED_HOSTS, APP_PORT, DEFAULT_MODEL, SRC_DIR
from llm import generate_stream, server_ready
from prompt import build_prompt
from query import retrieve_context

STATIC_DIR = SRC_DIR / "static"
SESSION_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
ALLOWED_ORIGINS = {f"http://{h}:{APP_PORT}" for h in ALLOWED_HOSTS}

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}

limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


@app.middleware("http")
async def harden(request: Request, call_next):
    # Browsers send Origin on cross-site POST/DELETE; reject anything foreign.
    if request.method not in ("GET", "HEAD"):
        origin = request.headers.get("origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            return JSONResponse({"detail": "Forbidden origin"}, status_code=403)
        if request.headers.get("content-length", "0").isdigit() and \
                int(request.headers.get("content-length", "0")) > 16_384:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


def _check_session(session_id: str) -> str:
    if not SESSION_RE.match(session_id):
        raise HTTPException(status_code=422, detail="Invalid session id")
    return session_id


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4096)
    session_id: str | None = Field(None, max_length=36)
    use_rag: bool = True


@app.post("/chat")
@limiter.limit("10/minute")
def chat(req: ChatRequest, request: Request):
    session_id = _check_session(req.session_id) if req.session_id else str(uuid.uuid4())
    if not server_ready():
        raise HTTPException(status_code=503, detail="llama-server is not running")

    add_message(session_id, "user", req.question)
    context = retrieve_context(req.question)[0] if req.use_rag else ""
    messages = build_prompt(context, get_history(session_id), req.use_rag)

    def stream():
        response_text = ""
        try:
            for token in generate_stream(messages):
                response_text += token
                yield token
        except httpx.HTTPError:
            yield "\n\n[Error: lost connection to llama-server]"
        if response_text:
            add_message(session_id, "assistant", response_text)

    return StreamingResponse(stream(), media_type="text/plain; charset=utf-8")


@app.get("/history/{session_id}")
def history(session_id: str):
    return get_history(_check_session(session_id))


@app.delete("/history/{session_id}")
def clear_history(session_id: str):
    clear_session(_check_session(session_id))
    return {"status": "cleared"}


@app.get("/health")
def health():
    return {"status": "ok", "llm": "ready" if server_ready() else "down"}


@app.get("/model")
def model():
    return {"model": DEFAULT_MODEL}


@app.get("/")
def ui():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
