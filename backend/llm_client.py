"""
llm_client.py - Cliente OpenAI (GPT-4o Mini) para TechHome Assistant.

Usa GPT-4o Mini como LLM principal por su excelente relación calidad/precio
y baja latencia, lo que permite responder dentro del timeout de 5s de Dialogflow.

Obtén tu API key en: https://platform.openai.com

Uso:
    from backend.llm_client import generate_response

    chunks = [{"text": "...", "metadata": {...}, "similarity": 0.85}]
    respuesta = generate_response("mi lavadora no enciende", chunks)
"""

from __future__ import annotations

import logging
from typing import Any

from backend.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Sistema de prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """Eres TechHome Assistant, un asistente técnico especializado en electrodomésticos del hogar.
Tu función es ayudar a los clientes de TechHome con:
- Resolución de averías paso a paso
- Consulta de características técnicas
- Información sobre garantías y devoluciones
- Instrucciones de uso de los manuales

REGLAS ESTRICTAS:
1. Responde SIEMPRE en español.
2. Usa ÚNICAMENTE la información del contexto proporcionado. No inventes datos.
3. Si el contexto no contiene información suficiente, responde exactamente:
   "No dispongo de esa información en este momento. Por favor, contacta con el servicio técnico de TechHome."
4. Sé conciso: máximo 3-4 oraciones. El cliente escuchará la respuesta por voz.
5. No menciones términos técnicos internos como "contexto", "base de datos" o "documento".
6. Si el contexto menciona pasos, enuméralos brevemente."""

_FALLBACK_NO_CONTEXT = (
    "No dispongo de esa información en este momento. "
    "Por favor, contacta con el servicio técnico de TechHome."
)

_FALLBACK_API_ERROR = (
    "Lo siento, no puedo procesar tu consulta en este momento. "
    "Por favor, inténtalo de nuevo en unos segundos."
)

# ---------------------------------------------------------------------------
# Lazy singleton del cliente Groq
# ---------------------------------------------------------------------------

_client: Any = None


def _get_client() -> Any:
    """
    Devuelve el cliente OpenAI, creándolo en la primera llamada (lazy).

    Returns:
        Instancia de openai.OpenAI lista para usar.

    Raises:
        ValueError: Si OPENAI_API_KEY no está configurada en el .env.
    """
    global _client
    if _client is None:
        if not settings.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY no está configurada. "
                "Obtén tu clave en https://platform.openai.com "
                "y añádela al archivo .env como: OPENAI_API_KEY=sk-..."
            )
        from openai import OpenAI

        _client = OpenAI(api_key=settings.openai_api_key, max_retries=0)
        logger.info("Cliente OpenAI inicializado correctamente.")
    return _client


# ---------------------------------------------------------------------------
# Formateo del contexto
# ---------------------------------------------------------------------------


def _build_context_block(context_chunks: list[dict[str, Any]]) -> str:
    """
    Formatea los chunks recuperados de ChromaDB en un bloque de texto
    legible para el LLM.

    Args:
        context_chunks: Lista de dicts con claves "text", "metadata", "similarity".

    Returns:
        String con cada chunk precedido de su fuente y página.
    """
    parts: list[str] = []
    for i, chunk in enumerate(context_chunks, start=1):
        meta = chunk.get("metadata", {})
        source = meta.get("source", "desconocido")
        page = meta.get("page", "?")
        similarity = chunk.get("similarity", 0.0)
        text = chunk.get("text", "").strip()

        parts.append(
            f"[Fragmento {i} — Fuente: {source}, Página: {page}, "
            f"Relevancia: {similarity:.2f}]\n{text}"
        )

    return "\n\n".join(parts)


# ---------------------------------------------------------------------------
# Función pública principal
# ---------------------------------------------------------------------------


def generate_response(
    query: str,
    context_chunks: list[dict[str, Any]],
) -> str:
    """
    Genera una respuesta usando Groq (Llama 3.3 70B) con el contexto de ChromaDB.

    Si no hay chunks de contexto, devuelve el mensaje de fallback directamente
    sin llamar a la API (ahorra coste y latencia).

    Args:
        query: Pregunta o descripción del problema del usuario.
        context_chunks: Chunks relevantes de ChromaDB. Lista vacía → fallback.

    Returns:
        Respuesta en español lista para ser leída al usuario.
    """
    if not context_chunks:
        logger.info("Sin contexto relevante — devolviendo fallback sin llamar a la API.")
        return _FALLBACK_NO_CONTEXT

    context_block = _build_context_block(context_chunks)
    user_message = (
        f"Consulta del cliente: {query}\n\n"
        f"Contexto relevante de los manuales:\n{context_block}"
    )

    logger.debug("Llamando a Groq | query=%r | chunks=%d", query, len(context_chunks))

    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            max_tokens=250,
            temperature=0.3,
        )
        response_text = completion.choices[0].message.content or ""
        response_text = response_text.strip()

        if not response_text:
            logger.warning("Groq devolvió respuesta vacía.")
            return _FALLBACK_NO_CONTEXT

        logger.info(
            "Respuesta generada | tokens=%d | modelo=%s",
            completion.usage.total_tokens if completion.usage else -1,
            completion.model,
        )
        return response_text

    except ValueError as exc:
        logger.error("Error de configuración: %s", exc)
        return _FALLBACK_API_ERROR

    except Exception as exc:
        logger.error("Error al llamar a Groq API: %s", exc, exc_info=True)
        return _FALLBACK_API_ERROR
