import json
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from openai import APITimeoutError
from pydantic import BaseModel, Field

from app.config import Settings
from app.extract import ExtractionError, extract_log
from app.llm import build_client, chat_complete, stream_chat
from app.logging import reset_request_id, set_request_id, setup_logging
from app.schemas import ExtractRequest, ExtractResponse

settings = Settings()
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = build_client(settings)
    yield


app = FastAPI(title="Travel Agent Lab", lifespan=lifespan)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    rid = uuid.uuid4().hex[:8]
    token = set_request_id(rid)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        reset_request_id(token)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    model: str = settings.llm_model
    stream: bool = False


class ChatResponse(BaseModel):
    reply: str
    model: str
    latency_ms: int


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    t0 = time.perf_counter()
    messages = [
        {"role": "system", "content": "你是一个简洁的助手。"},
        {"role": "user", "content": req.message},
    ]
    try:
        reply = chat_complete(
            messages, client=app.state.client, model=req.model, max_attempts=settings.max_retries,
        )
    except APITimeoutError as err:
        logger.warning(
            "chat upstream timeout",
            extra={"model": req.model, "status": 504, "error_type": type(err).__name__},
        )
        raise HTTPException(status_code=504, detail="upstream timeout")
    except Exception as err:
        logger.warning(
            "chat upstream error",
            extra={"model": req.model, "status": 502, "error_type": type(err).__name__},
        )
        raise HTTPException(status_code=502, detail="upstream error")
    latency_ms = round((time.perf_counter() - t0) * 1000)
    logger.info(
        "chat completed",
        extra={"model": req.model, "latency_ms": latency_ms, "status": 200},
    )
    return ChatResponse(reply=reply, model=req.model, latency_ms=latency_ms)


@app.post("/extract", response_model=ExtractResponse)
def extract(req: ExtractRequest):
    t0 = time.perf_counter()
    try:
        entry = extract_log(
            req.log, client=app.state.client, model=settings.llm_model, max_attempts=settings.max_retries,
        )
    except ExtractionError as err:
        logger.warning(
            "extract model output invalid",
            extra={
                "status": 502,
                "error_type": "ExtractionError",
                "log_length": len(req.log),
                "validation_errors": [f"{e['loc']}: {e['type']}" for e in err.errors],
            },
        )
        raise HTTPException(status_code=502, detail="model output invalid")
    except APITimeoutError as err:
        logger.warning(
            "extract upstream timeout",
            extra={"status": 504, "error_type": type(err).__name__, "log_length": len(req.log)},
        )
        raise HTTPException(status_code=504, detail="upstream timeout")
    except Exception as err:
        logger.warning(
            "extract upstream error",
            extra={"status": 502, "error_type": type(err).__name__, "log_length": len(req.log)},
        )
        raise HTTPException(status_code=502, detail="upstream error")
    latency_ms = round((time.perf_counter() - t0) * 1000)
    logger.info(
        "extract completed",
        extra={"model": settings.llm_model, "latency_ms": latency_ms, "status": 200, "log_length": len(req.log)},
    )
    return ExtractResponse(entry=entry, model=settings.llm_model, latency_ms=latency_ms)


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    t0 = time.perf_counter()
    messages = [
        {"role": "system", "content": "你是一个简洁的助手。"},
        {"role": "user", "content": req.message},
    ]

    def events():
        try:
            for event, payload in stream_chat(
                messages, client=app.state.client, model=req.model, max_attempts=settings.max_retries,
            ):
                if event == "delta":
                    yield f"data: {json.dumps({'text': payload}, ensure_ascii=False)}\n\n"
            logger.info(
                "chat stream completed",
                extra={"model": req.model, "latency_ms": round((time.perf_counter() - t0) * 1000), "status": 200},
            )
        except Exception as err:
            logger.warning(
                "chat stream failed",
                extra={"model": req.model, "status": 502, "error_type": type(err).__name__},
            )
            yield f"data: {json.dumps({'error': 'upstream error'}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
