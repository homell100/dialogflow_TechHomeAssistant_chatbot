"""
webhook.py - Servidor FastAPI para el webhook de Dialogflow ES.

Recibe peticiones de Dialogflow, las procesa con el pipeline RAG y devuelve
la respuesta en el formato que Dialogflow espera.

Arquitectura:
    Dialogflow ES → POST /webhook → rag.generate() → DialogflowResponse

Endpoints:
    GET  /health   - Health check (comprueba conexión a ChromaDB)
    POST /webhook  - Endpoint principal para Dialogflow

Uso:
    python -m backend.webhook
    uvicorn backend.webhook:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend import rag
from backend import llm_client
from backend.models import DialogflowRequest, DialogflowResponse, extract_intent_name

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Mensajes de fallback (en español, cortos para TTS)
# ---------------------------------------------------------------------------

_FALLBACK_TIMEOUT = (
    "Lo siento, la consulta está tardando demasiado. "
    "Por favor, inténtalo de nuevo en unos segundos."
)

_FALLBACK_ERROR = (
    "Ha ocurrido un error interno. "
    "Por favor, contacta con el servicio técnico de TechHome."
)

# Tiempo máximo en segundos para el pipeline RAG
# Dialogflow tiene timeout de 5s pero podemos responder más tarde si usamos
# la respuesta estática de Dialogflow como fallback — aumentamos a 15s
_RAG_TIMEOUT_SECONDS = 15.0

# Intents que NO deben pasar por RAG — Dialogflow ya tiene respuestas estáticas
# configuradas para ellos. Si el webhook devuelve fulfillmentText vacío,
# Dialogflow usa su propia respuesta del intent.
_PASSTHROUGH_INTENTS = {
    "default welcome intent",
    "bienvenida",
    "default fallback intent",
    "despedida",
    "ayuda",
    "saludo",
    "cambiar.tema",
}


# ---------------------------------------------------------------------------
# Lifespan: startup y shutdown del servidor
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestiona el ciclo de vida de la aplicación FastAPI.

    En el startup pre-carga el modelo de embeddings (~90 MB) y abre la
    conexión a ChromaDB para que la primera petición no sufra latencia extra.
    """
    logger.info("=" * 60)
    logger.info("Iniciando TechHome Assistant Webhook...")
    logger.info("Pre-cargando modelo de embeddings...")
    try:
        rag._get_model()
        logger.info("Modelo de embeddings listo.")
    except Exception as exc:
        logger.error("Error al cargar modelo de embeddings: %s", exc)

    logger.info("Conectando a ChromaDB...")
    try:
        rag._get_collection()
        logger.info("ChromaDB listo.")
    except Exception as exc:
        logger.error("Error al conectar a ChromaDB: %s", exc)

    logger.info("Pre-cargando cliente OpenAI...")
    try:
        llm_client._get_client()
        logger.info("Cliente OpenAI listo.")
    except Exception as exc:
        logger.error("Error al inicializar cliente OpenAI: %s", exc)

    logger.info("Webhook listo para recibir peticiones.")
    logger.info("=" * 60)

    yield  # El servidor está en ejecución

    logger.info("Cerrando TechHome Assistant Webhook...")


# ---------------------------------------------------------------------------
# Aplicación FastAPI
# ---------------------------------------------------------------------------

app = FastAPI(
    title="TechHome Assistant Webhook",
    description=(
        "Webhook FastAPI para Dialogflow ES. Recibe intents del bot de Telegram "
        "y genera respuestas usando RAG sobre manuales de electrodomésticos."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS: permitir peticiones desde cualquier origen (en producción, restringir)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@app.get("/health")
async def health_check() -> dict[str, Any]:
    """
    Health check del servidor.

    Comprueba que el servidor está activo y que ChromaDB es accesible.
    Útil para monitorización y para verificar la configuración inicial.

    Returns:
        JSON con status y estado de ChromaDB.
        Ejemplo: {"status": "ok", "chromadb": true, "chunks_indexados": 42}
    """
    chromadb_ok = False
    chunks_count = 0
    try:
        collection = rag._get_collection()
        chunks_count = collection.count()
        chromadb_ok = True
    except Exception as exc:
        logger.warning("Health check: ChromaDB no disponible — %s", exc)

    return {
        "status": "ok",
        "chromadb": chromadb_ok,
        "chunks_indexados": chunks_count,
    }


@app.post("/webhook", response_model=DialogflowResponse)
async def webhook(request: DialogflowRequest) -> DialogflowResponse:
    """
    Endpoint principal del webhook de Dialogflow ES.

    Recibe el intent detectado por Dialogflow, ejecuta el pipeline RAG
    y devuelve la respuesta en el formato que Dialogflow espera.

    El pipeline RAG se ejecuta en un thread pool para no bloquear el event
    loop de FastAPI (SentenceTransformer y ChromaDB son síncronos).
    Se aplica un timeout de 4.5s para responder siempre antes del timeout
    de Dialogflow (5s).

    Args:
        request: Request de Dialogflow parseado y validado por Pydantic.

    Returns:
        DialogflowResponse con fulfillmentText en español.
        Nunca lanza excepción — siempre devuelve respuesta amigable.
    """
    intent_name = extract_intent_name(request)
    parameters = request.queryResult.parameters
    query_text = request.queryResult.queryText
    confidence = request.queryResult.intentDetectionConfidence

    logger.info(
        "Webhook | intent='%s' confidence=%.2f | query=%r",
        intent_name,
        confidence,
        query_text,
    )

    # Intents sin RAG: dejar que Dialogflow use su respuesta estática
    if intent_name.lower() in _PASSTHROUGH_INTENTS:
        logger.info("Intent '%s' es passthrough — usando respuesta estática de Dialogflow", intent_name)
        return DialogflowResponse(fulfillmentText="")

    start_time = time.perf_counter()
    response_text: str = _FALLBACK_ERROR

    try:
        # Ejecutar RAG en thread pool (operaciones síncronas bloqueantes)
        # Compatible con Python 3.8+ (loop.run_in_executor en lugar de asyncio.to_thread)
        loop = asyncio.get_event_loop()
        future = loop.run_in_executor(
            None,  # usa el ThreadPoolExecutor por defecto
            rag.generate,
            intent_name,
            parameters,
            query_text,
        )
        response_text = await asyncio.wait_for(future, timeout=_RAG_TIMEOUT_SECONDS)

    except asyncio.TimeoutError:
        elapsed = (time.perf_counter() - start_time) * 1000
        logger.warning(
            "Timeout en pipeline RAG tras %.0f ms | intent='%s'",
            elapsed,
            intent_name,
        )
        response_text = _FALLBACK_TIMEOUT

    except Exception as exc:
        logger.error(
            "Error inesperado en webhook | intent='%s' | error=%s",
            intent_name,
            exc,
            exc_info=True,
        )
        response_text = _FALLBACK_ERROR

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    logger.info(
        "Respuesta enviada en %.0f ms | intent='%s' | respuesta=%r",
        elapsed_ms,
        intent_name,
        response_text[:80] + "..." if len(response_text) > 80 else response_text,
    )

    return DialogflowResponse(fulfillmentText=response_text)


# ---------------------------------------------------------------------------
# Manejador de errores de validación Pydantic
# ---------------------------------------------------------------------------


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Captura cualquier excepción no manejada y devuelve una respuesta válida
    para Dialogflow en lugar de un HTTP 500 que Dialogflow no entiende.
    """
    logger.error("Excepción no manejada: %s", exc, exc_info=True)
    return JSONResponse(
        content={"fulfillmentText": _FALLBACK_ERROR},
        status_code=200,  # Dialogflow necesita 200, no 500
    )


# ---------------------------------------------------------------------------
# Configuración de logging y arranque
# ---------------------------------------------------------------------------


def setup_logging(level: int = logging.INFO) -> None:
    """
    Configura el sistema de logging con el mismo formato que ingesta.py.

    Solo debe llamarse desde __main__ para no interferir con la configuración
    de logging de uvicorn cuando se arranca con uvicorn directamente.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


if __name__ == "__main__":
    setup_logging()
    logger.info("Arrancando servidor en http://0.0.0.0:8001")
    uvicorn.run(
        "backend.webhook:app",
        host="0.0.0.0",
        port=8001,
        reload=False,
        log_level="info",
    )
