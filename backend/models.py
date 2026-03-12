"""
models.py - Modelos Pydantic v2 para el contrato JSON de Dialogflow ES.

Representan la estructura exacta del request que Dialogflow envía al webhook
y la respuesta que el webhook devuelve a Dialogflow.

Uso:
    from backend.models import DialogflowRequest, DialogflowResponse, extract_intent_name
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class IntentInfo(BaseModel):
    """
    Información del intent detectado por Dialogflow.

    Attributes:
        displayName: Nombre legible del intent, ej: "resolver.averia".
            Es el que usamos para enrutar la lógica RAG.
        name: ID interno de Google Cloud, ej: "projects/.../intents/abc123".
            Raramente necesario en el webhook.
    """

    model_config = ConfigDict(extra="ignore")

    displayName: str = ""
    name: str = ""


class QueryResult(BaseModel):
    """
    Resultado del análisis NLU que Dialogflow realizó sobre el mensaje del usuario.

    Attributes:
        queryText: Texto original del usuario, ej: "mi lavadora no enciende".
        action: Nombre de la acción configurada en Dialogflow (similar a displayName).
        parameters: Entidades extraídas del texto, ej: {"tipo-producto": "lavadora"}.
            Es dict[str, Any] porque los valores pueden ser strings, números o dicts
            según cómo estén configuradas las entidades en Dialogflow.
        intent: Intent detectado con su nombre y displayName.
        intentDetectionConfidence: Confianza de la detección, entre 0.0 y 1.0.
        outputContexts: Contextos de conversación activos para slot-filling.
            Dialogflow los usa para recordar parámetros ya recopilados en turnos
            anteriores de una conversación multi-turno.
    """

    model_config = ConfigDict(extra="ignore")

    queryText: str = ""
    action: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    intent: IntentInfo = Field(default_factory=IntentInfo)
    intentDetectionConfidence: float = 0.0
    outputContexts: list[Any] = Field(default_factory=list)


class DialogflowRequest(BaseModel):
    """
    Request completo que Dialogflow envía al webhook vía HTTP POST.

    Dialogflow incluye muchos campos adicionales (languageCode, fulfillmentMessages,
    etc.) que son ignorados gracias a extra="ignore" en cada modelo.

    Attributes:
        responseId: ID único de esta interacción.
        queryResult: Resultado del análisis NLU (ver QueryResult).
        session: Ruta del recurso de sesión, identifica la conversación.
    """

    model_config = ConfigDict(extra="ignore")

    responseId: str = ""
    queryResult: QueryResult = Field(default_factory=QueryResult)
    session: str = ""


class DialogflowResponse(BaseModel):
    """
    Respuesta que el webhook devuelve a Dialogflow.

    Dialogflow mostrará fulfillmentText como respuesta al usuario.
    El bot de Telegram también lo convertirá a voz via TTS.

    Attributes:
        fulfillmentText: Texto de respuesta en español, máx ~4 oraciones
            para que sea cómodo de escuchar por voz.
    """

    fulfillmentText: str


def extract_intent_name(request: DialogflowRequest) -> str:
    """
    Extrae y normaliza el nombre del intent detectado por Dialogflow.

    Centraliza la normalización (strip + lower) para que el resto del código
    pueda comparar strings de intent de forma consistente sin preocuparse
    por mayúsculas o espacios extra.

    Args:
        request: Request completo de Dialogflow.

    Returns:
        displayName del intent en minúsculas sin espacios iniciales/finales,
        ej: "resolver.averia". Devuelve "" si no hay intent.
    """
    return request.queryResult.intent.displayName.strip().lower()
