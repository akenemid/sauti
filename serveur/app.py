"""Sauti — moteur vocal privé.

Transcrit la parole (Omnilingual ASR, plus de 1 600 langues, sans indiquer la langue),
reconnaît la langue du texte obtenu et, si un modèle de traduction local est installé,
traduit. Aucun son ni aucun texte n'est écrit sur le disque.

Lancement :  SAUTI_TOKEN=... uvicorn app:app --host 0.0.0.0 --port 7860
"""
from __future__ import annotations

import collections
import hmac
import io
import logging
import os
import secrets
import threading
import time
import wave

import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

import sherpa_onnx

from sauti_lid import LanguageId

VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.environ.get("SAUTI_MODELS", "/models")
ASR_DIR = os.environ.get("SAUTI_ASR_DIR", os.path.join(MODELS, "asr"))
MT_DIR = os.environ.get("SAUTI_MT_DIR", os.path.join(MODELS, "mt"))
THREADS = int(os.environ.get("SAUTI_THREADS", os.cpu_count() or 2))
MAX_SECONDS = float(os.environ.get("SAUTI_MAX_SECONDS", "40"))
MAX_BYTES = int(MAX_SECONDS * 16000 * 2 * 2.2) + 4096
MAX_CHARS = 1200
RATE = int(os.environ.get("SAUTI_RATE", "120"))            # requêtes par minute et par appelant
MAX_WAITING = int(os.environ.get("SAUTI_MAX_WAITING", "6"))
ORIGINS = [o.strip() for o in os.environ.get("SAUTI_ORIGINS", "*").split(",") if o.strip()]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("sauti")

TOKEN = os.environ.get("SAUTI_TOKEN", "").strip()
if not TOKEN:
    TOKEN = secrets.token_urlsafe(24)
    log.warning("SAUTI_TOKEN absent : jeton provisoire pour cette session -> %s", TOKEN)


# ---------------------------------------------------------------- moteurs
class Engines:
    def __init__(self):
        t0 = time.time()
        model = os.path.join(ASR_DIR, "model.int8.onnx")
        if not os.path.exists(model):
            raise RuntimeError(f"Modèle vocal introuvable : {model} (lancez fetch_models.py)")
        self.asr = sherpa_onnx.OfflineRecognizer.from_omnilingual_asr_ctc(
            model=model, tokens=os.path.join(ASR_DIR, "tokens.txt"), num_threads=THREADS)
        self.asr_name = os.environ.get("SAUTI_ASR_NAME") or self._read(ASR_DIR, "omnilingual-asr-ctc")
        self.asr_lock = threading.Semaphore(1)
        self.lid = LanguageId(os.path.join(HERE, "sauti_lid.npz"))
        self.mt = None
        self.mt_name = None
        self.mt_lock = threading.Semaphore(1)
        if os.path.exists(os.path.join(MT_DIR, "model.bin")):
            from sauti_mt import LocalTranslator
            self.mt = LocalTranslator(MT_DIR, threads=THREADS)
            self.mt_name = os.environ.get("SAUTI_MT_NAME") or self._read(MT_DIR, "nllb-200")
        self.waiting = 0
        self.gate = threading.Lock()
        log.info("moteurs prêts en %.1f s — voix : %s ; traduction locale : %s ; %d fils",
                 time.time() - t0, self.asr_name, self.mt_name or "non installée", THREADS)

    @staticmethod
    def _read(folder: str, default: str) -> str:
        try:
            with open(os.path.join(folder, "NAME"), encoding="utf-8") as f:
                return f.read().strip() or default
        except OSError:
            return default

    def enter(self):
        with self.gate:
            if self.waiting >= MAX_WAITING:
                raise HTTPException(503, detail={"code": "busy", "message": "Serveur occupé, réessayez."})
            self.waiting += 1

    def leave(self):
        with self.gate:
            self.waiting -= 1


ENG: Engines | None = None
app = FastAPI(title="Sauti — moteur vocal privé", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
# allow_private_network : autorise une page publique (https) à joindre un serveur du réseau local (Chrome).
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST", "OPTIONS"],
                   allow_headers=["Authorization", "Content-Type"], max_age=86400, allow_private_network=True)


@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.on_event("startup")
def startup():
    global ENG
    ENG = Engines()


# ---------------------------------------------------------------- accès
_hits: dict[str, collections.deque] = {}
_hits_lock = threading.Lock()


def guard(request: Request):
    auth = request.headers.get("authorization", "")
    given = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not given or not hmac.compare_digest(given.encode(), TOKEN.encode()):
        raise HTTPException(401, detail={"code": "unauthorized", "message": "Jeton d'accès absent ou incorrect."})
    who = (request.client.host if request.client else "?")
    now = time.time()
    with _hits_lock:
        q = _hits.setdefault(who, collections.deque())
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= RATE:
            raise HTTPException(429, detail={"code": "rate_limited", "message": "Trop de requêtes, patientez une minute."})
        q.append(now)
        if len(_hits) > 5000:
            _hits.clear()


@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
    return JSONResponse({"error": detail}, status_code=exc.status_code)


# ---------------------------------------------------------------- audio
def decode_audio(body: bytes, content_type: str) -> np.ndarray:
    """Renvoie un signal mono 16 kHz en float32 à partir d'un WAV PCM ou de PCM 16 bits brut."""
    if not body:
        raise HTTPException(400, detail={"code": "empty", "message": "Aucun son reçu."})
    ct = (content_type or "").lower()
    if body[:4] == b"RIFF" or "wav" in ct:
        try:
            with wave.open(io.BytesIO(body)) as w:
                rate, width, chans = w.getframerate(), w.getsampwidth(), w.getnchannels()
                raw = w.readframes(w.getnframes())
        except (wave.Error, EOFError) as e:
            raise HTTPException(415, detail={"code": "bad_audio", "message": f"WAV illisible (PCM attendu) : {e}"})
        if width == 2:
            x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        elif width == 1:
            x = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        elif width == 4:
            x = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
        elif width == 3:
            b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
            x = (np.where(v >= 1 << 23, v - (1 << 24), v)).astype(np.float32) / 8388608.0
        else:
            raise HTTPException(415, detail={"code": "bad_audio", "message": "Format PCM non pris en charge."})
        if chans > 1:
            x = x[: len(x) - len(x) % chans].reshape(-1, chans).mean(axis=1)
    else:
        rate = 16000
        x = np.frombuffer(body[: len(body) - len(body) % 2], dtype="<i2").astype(np.float32) / 32768.0
    if rate != 16000 and len(x):
        n = int(round(len(x) * 16000 / rate))
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
    return np.ascontiguousarray(x, dtype=np.float32)


# ---------------------------------------------------------------- routes
@app.get("/", response_class=PlainTextResponse)
def root():
    return "Sauti — moteur vocal privé. Interface : /v1 (jeton requis)."


@app.get("/healthz", response_class=PlainTextResponse)
def healthz():
    return "ok" if ENG else "starting"


@app.get("/v1/health", dependencies=[Depends(guard)])
def health():
    from sauti_mt import NLLB
    return {
        "ok": True, "name": "sauti", "version": VERSION, "threads": THREADS,
        "asr": {"model": ENG.asr_name, "max_seconds": MAX_SECONDS},
        "lid": {"languages": sorted(set(ENG.lid.sauti))},
        "mt": ({"model": ENG.mt_name, "languages": sorted(NLLB)} if ENG.mt else None),
    }


@app.post("/v1/transcribe", dependencies=[Depends(guard)])
async def transcribe(request: Request):
    declared = int(request.headers.get("content-length") or 0)
    if declared > MAX_BYTES:
        raise HTTPException(413, detail={"code": "too_long", "message": f"Extrait trop long (maximum {MAX_SECONDS:.0f} s)."})
    body = await request.body()
    if len(body) > MAX_BYTES:
        raise HTTPException(413, detail={"code": "too_long", "message": f"Extrait trop long (maximum {MAX_SECONDS:.0f} s)."})
    x = decode_audio(body, request.headers.get("content-type", ""))
    seconds = len(x) / 16000.0
    if seconds > MAX_SECONDS:
        raise HTTPException(413, detail={"code": "too_long", "message": f"Extrait trop long (maximum {MAX_SECONDS:.0f} s)."})
    if seconds < 0.25:
        return {"text": "", "seconds": round(seconds, 2), "ms": 0, "queue_ms": 0}

    def work():
        t_in = time.time()
        ENG.enter()
        try:
            with ENG.asr_lock:
                t0 = time.time()
                st = ENG.asr.create_stream()
                st.accept_waveform(16000, x)
                ENG.asr.decode_stream(st)
                return st.result.text.strip(), time.time() - t0, t0 - t_in
        finally:
            ENG.leave()

    import anyio
    text, dt, waited = await anyio.to_thread.run_sync(work)
    log.info("transcribe %.1f s audio -> %d car. en %.0f ms (attente %.0f ms)", seconds, len(text), dt * 1000, waited * 1000)
    q = request.query_params
    codes = lambda k: [c for c in (q.get(k) or "").split(",") if c][:40]
    cands = identify(text, codes("prefer"), (q.get("previous") or None), codes("among")) if text else []
    quality, fit = judge(text, cands) if text else ("ok", None)
    return {"text": text, "candidates": cands, "quality": quality, "fit": fit, "seconds": round(seconds, 2), "ms": round(dt * 1000),
            "queue_ms": round(waited * 1000), "rtf": round(dt / seconds, 3)}


class TranslateIn(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS)
    target: str = Field(..., max_length=12)                     # code Sauti de la langue voulue
    alt: str | None = Field(None, max_length=12)                # cible de repli si la source EST la cible
    source: str | None = Field("auto", max_length=12)
    prefer: list[str] = Field(default_factory=list, max_length=40)
    among: list[str] = Field(default_factory=list, max_length=8)
    previous: str | None = Field(None, max_length=12)
    spoken: bool = True                                         # le texte vient d'une transcription


def identify(text: str, prefer=(), previous=None, among=()):
    cands = ENG.lid.predict(text, top=3, prefer=prefer, previous=previous, among=among)
    code = {c: s for c, s in zip(ENG.lid.labels, ENG.lid.sauti)}
    return [{"code": code[c], "p": round(p, 3)} for c, p in cands]


def judge(text: str, cands: list) -> tuple[str, float | None]:
    """Le texte transcrit ressemble-t-il à une langue ? ok, doubt (mal entendu) ou reject (bruit).

    Seuils étalonnés sur 190 transcriptions réelles : un texte net s'écarte rarement de plus de
    3,5 écarts types de sa langue ; une transcription abîmée par le bruit s'en écarte davantage
    et laisse le détecteur de langue indécis.
    """
    if not cands:
        return "doubt", None
    top = cands[0]
    fit = ENG.lid.fit(text, top["code"])
    if fit is None:
        return "ok", None
    letters = sum(ch.isalpha() for ch in text)
    if fit < -6 or (fit < -3.5 and top["p"] < 0.6):
        return "reject", round(fit, 2)
    if fit < -3.5 or top["p"] < 0.6 or (letters < 25 and top["p"] < 0.9):
        return "doubt", round(fit, 2)
    return "ok", round(fit, 2)


@app.post("/v1/identify", dependencies=[Depends(guard)])
def identify_route(body: TranslateIn):
    cands = identify(body.text, body.prefer, body.previous, body.among)
    quality, fit = judge(body.text, cands)
    return {"candidates": cands, "quality": quality, "fit": fit}


@app.post("/v1/translate", dependencies=[Depends(guard)])
def translate(body: TranslateIn):
    from sauti_mt import NLLB, dress
    text = " ".join(body.text.split())
    if not text:
        raise HTTPException(400, detail={"code": "empty", "message": "Texte vide."})
    cands, conf = [], 1.0
    src = (body.source or "auto").strip()
    if src in ("", "auto"):
        cands = identify(text, body.prefer, body.previous, body.among)
        if not cands:
            return {"source": "und", "confidence": 0.0, "candidates": [], "target": None, "text": "",
                    "engine": None, "reason": "too_short"}
        src, conf = cands[0]["code"], cands[0]["p"]
    target = body.target
    if src == target or (src == "bm" and target == "dyu") or (src == "dyu" and target == "bm"):
        if body.alt and body.alt != src:
            target = body.alt
        else:
            return {"source": src, "confidence": conf, "candidates": cands, "target": None, "text": "",
                    "engine": None, "reason": "same_language"}
    if ENG.mt is None:
        return {"source": src, "confidence": conf, "candidates": cands, "target": target, "text": "",
                "engine": None, "reason": "no_local_translation"}
    if src not in NLLB or target not in NLLB:
        bad = src if src not in NLLB else target
        return {"source": src, "confidence": conf, "candidates": cands, "target": target, "text": "",
                "engine": None, "reason": "unsupported_language", "language": bad}
    ENG.enter()
    try:
        with ENG.mt_lock:
            t0 = time.time()
            out = ENG.mt.translate(dress(text) if body.spoken else text, NLLB[src], NLLB[target])
            dt = time.time() - t0
    finally:
        ENG.leave()
    log.info("translate %s -> %s, %d car. en %.0f ms", src, target, len(text), dt * 1000)
    return {"source": src, "confidence": conf, "candidates": cands, "target": target, "text": out,
            "engine": ENG.mt_name, "ms": round(dt * 1000)}
