"""
dialogflow_client.py - Cliente Dialogflow ES para TechHome Assistant.

Encapsula el SDK de google-cloud-dialogflow para enviar texto al agente
Dialogflow ES y recibir la respuesta de fulfillment.

Cada usuario de Telegram tiene su propio session_id (su user_id como string),
lo que permite a Dialogflow ES mantener el contexto de conversación y el
slot-filling de forma independiente por usuario.

Uso:
    from telegram_bot.dialogflow_client import DialogflowClient

    client = DialogflowClient()
    respuesta = client.detect_intent(user_id=123456, text="mi lavadora no enciende")
    print(respuesta)
"""

from __future__ import annotations

import logging
from typing import Any

import google.cloud.dialogflow_v2 as dialogflow
from google.api_core.exceptions import GoogleAPIError

from backend.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Mensajes de fallback en español
# ---------------------------------------------------------------------------

_FALLBACK_TIMEOUT = (
    "Lo siento, no he podido conectar con el asistente en este momento. "
    "Por favor, inténtalo de nuevo en unos segundos."
)

_FALLBACK_ERROR = (
    "Ha ocurrido un error al procesar tu consulta. "
    "Por favor, inténtalo de nuevo o contacta con el servicio técnico de TechHome."
)

_FALLBACK_EMPTY = (
    "No he entendido bien tu consulta. "
    "¿Puedes reformularla o indicarme en qué puedo ayudarte?"
)


# ---------------------------------------------------------------------------
# Cliente Dialogflow
# ---------------------------------------------------------------------------


class DialogflowClient:
    """
    Cliente para el agente Dialogflow ES de TechHome Assistant.

    Gestiona la conexión con la API de Dialogflow y envía consultas de texto
    usando el SDK de Google Cloud. Cada usuario de Telegram tiene una sesión
    independiente identificada por su user_id, lo que permite a Dialogflow
    mantener el contexto (slot-filling) por conversación.

    Attributes:
        _sessions_client: Cliente de sesiones de Dialogflow SDK.
        _project_id: ID del proyecto en Google Cloud.
        _language_code: Código de idioma para Dialogflow (ej: "es").
    """

    def __init__(self) -> None:
        """
        Inicializa el cliente de Dialogflow.

        Valida que todas las variables de entorno necesarias estén configuradas
        y crea el cliente de sesiones del SDK.

        Raises:
            ValueError: Si falta alguna variable de entorno requerida.
        """
        # Validar variables de entorno necesarias
        if not settings.google_credentials_path:
            raise ValueError(
                "GOOGLE_APPLICATION_CREDENTIALS no está configurado en el .env. "
                "Descarga el JSON de cuenta de servicio de Google Cloud y configura la ruta."
            )
        if not settings.dialogflow_project_id:
            raise ValueError(
                "DIALOGFLOW_PROJECT_ID no está configurado en el .env. "
                "Puedes encontrarlo en la consola de Google Cloud o en Dialogflow ES."
            )

        self._project_id: str = settings.dialogflow_project_id
        self._language_code: str = settings.dialogflow_language_code

        # Crear cliente de sesiones (usa GOOGLE_APPLICATION_CREDENTIALS automáticamente)
        self._sessions_client = dialogflow.SessionsClient()

        logger.info(
            "DialogflowClient inicializado | project='%s' language='%s'",
            self._project_id,
            self._language_code,
        )

    def _get_session_path(self, user_id: int) -> str:
        """
        Construye el path de sesión de Dialogflow para un usuario.

        Cada user_id de Telegram mapea a una sesión independiente en Dialogflow,
        lo que permite mantener el estado de conversación (slot-filling, contextos)
        por usuario. Dialogflow expira sesiones automáticamente tras 20 minutos
        de inactividad.

        Args:
            user_id: ID numérico del usuario en Telegram.

        Returns:
            Path de sesión con formato: projects/{project}/agent/sessions/{session}
        """
        return self._sessions_client.session_path(self._project_id, str(user_id))

    def detect_intent(self, user_id: int, text: str) -> str:
        """
        Envía un texto al agente Dialogflow ES y devuelve la respuesta.

        El SDK de Dialogflow detecta el intent, ejecuta el webhook FastAPI si
        corresponde (pipeline RAG), y devuelve el fulfillment_text resultante.

        Args:
            user_id: ID del usuario de Telegram (usado como session_id).
            text: Texto de la consulta del usuario en español.

        Returns:
            Texto de respuesta en español del agente Dialogflow.
            En caso de error, devuelve un mensaje de fallback amigable.
        """
        if not text.strip():
            logger.warning("detect_intent llamado con texto vacío para user_id=%d", user_id)
            return _FALLBACK_EMPTY

        session_path = self._get_session_path(user_id)

        text_input = dialogflow.TextInput(
            text=text,
            language_code=self._language_code,
        )
        query_input = dialogflow.QueryInput(text=text_input)

        logger.info(
            "Dialogflow | user_id=%d | query=%r",
            user_id,
            text[:100] + "..." if len(text) > 100 else text,
        )

        try:
            response = self._sessions_client.detect_intent(
                request={
                    "session": session_path,
                    "query_input": query_input,
                }
            )

            result = response.query_result
            intent_name = result.intent.display_name
            confidence = result.intent_detection_confidence

            logger.info(
                "Dialogflow | intent='%s' confidence=%.2f | user_id=%d",
                intent_name,
                confidence,
                user_id,
            )

            # Obtener el fulfillment_text principal
            fulfillment_text = result.fulfillment_text.strip()

            # Si está vacío, intentar extraer de fulfillment_messages
            if not fulfillment_text:
                fulfillment_text = self._extract_from_messages(result)

            if not fulfillment_text:
                logger.warning(
                    "Dialogflow devolvió fulfillment vacío | intent='%s' user_id=%d",
                    intent_name,
                    user_id,
                )
                return _FALLBACK_EMPTY

            logger.debug(
                "Dialogflow respuesta | user_id=%d | respuesta=%r",
                user_id,
                fulfillment_text[:80] + "..." if len(fulfillment_text) > 80 else fulfillment_text,
            )

            return fulfillment_text

        except GoogleAPIError as exc:
            logger.error(
                "Error de API Dialogflow | user_id=%d | error=%s",
                user_id,
                exc,
                exc_info=True,
            )
            # Detectar timeout específicamente
            if "timeout" in str(exc).lower() or "deadline" in str(exc).lower():
                return _FALLBACK_TIMEOUT
            return _FALLBACK_ERROR

        except Exception as exc:
            logger.error(
                "Error inesperado en detect_intent | user_id=%d | error=%s",
                user_id,
                exc,
                exc_info=True,
            )
            return _FALLBACK_ERROR

    def _extract_from_messages(self, result: Any) -> str:
        """
        Extrae texto de fulfillment_messages cuando fulfillment_text está vacío.

        Dialogflow puede devolver el texto en los mensajes estructurados en lugar
        de en fulfillment_text cuando se usan respuestas de plataforma específicas.

        Args:
            result: QueryResult del SDK de Dialogflow.

        Returns:
            Primer texto de texto simple encontrado, o string vacío.
        """
        try:
            for message in result.fulfillment_messages:
                text_parts = message.text.text
                if text_parts:
                    return text_parts[0].strip()
        except Exception as exc:
            logger.debug("No se pudo extraer texto de fulfillment_messages: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# Test manual (ejecutar como módulo para verificar configuración)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    import logging as _logging

    _logging.basicConfig(
        level=_logging.INFO,
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    print("=== Test DialogflowClient ===")
    try:
        client = DialogflowClient()
        test_user_id = 999999999
        test_messages = [
            "hola",
            "mi lavadora no enciende",
            "¿cuál es la garantía de mis productos?",
        ]
        for msg in test_messages:
            print(f"\nUsuario: {msg}")
            respuesta = client.detect_intent(test_user_id, msg)
            print(f"Bot:     {respuesta}")
    except ValueError as e:
        print(f"Error de configuración: {e}", file=sys.stderr)
        sys.exit(1)
