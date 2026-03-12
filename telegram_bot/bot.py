"""
bot.py - Bot de Telegram principal para TechHome Assistant.

Permite a los usuarios interactuar con el asistente de soporte técnico de
electrodomésticos mediante voz o texto a través de Telegram.

Flujo de mensaje de voz:
    1. Usuario envía nota de voz
    2. Bot descarga el archivo .oga de Telegram
    3. Whisper STT transcribe el audio a texto
    4. Bot envía eco de la transcripción al usuario
    5. Dialogflow ES detecta el intent y genera respuesta (via webhook RAG)
    6. pyttsx3 TTS convierte la respuesta a audio
    7. Bot envía el audio de respuesta al usuario

Flujo de mensaje de texto:
    1. Usuario escribe un mensaje
    2. Dialogflow ES detecta el intent y genera respuesta
    3. Bot envía la respuesta como texto

Arranque:
    python -m telegram_bot.bot
"""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from pathlib import Path

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from backend.config import settings
from telegram_bot.dialogflow_client import DialogflowClient
from telegram_bot import voice_handler

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Instancia global del cliente Dialogflow (inicializada en main())
# ---------------------------------------------------------------------------

_dialogflow_client: DialogflowClient | None = None

# ---------------------------------------------------------------------------
# Mensajes del bot en español
# ---------------------------------------------------------------------------

_MSG_START = (
    "👋 ¡Hola! Soy el asistente de TechHome, aquí para ayudarte con tus electrodomésticos.\n\n"
    "Puedes escribirme o enviarme una nota de voz para:\n"
    "• 🔧 Resolver averías y problemas técnicos\n"
    "• 📋 Consultar características de productos\n"
    "• 📖 Buscar información en los manuales\n"
    "• 🛡️ Gestionar garantías y devoluciones\n\n"
    "¿En qué puedo ayudarte hoy?"
)

_MSG_HELP = (
    "ℹ️ *Cómo usar TechHome Assistant:*\n\n"
    "🎤 *Mensaje de voz*: Pulsa el micrófono y habla directamente\n"
    "✍️ *Mensaje de texto*: Escribe tu consulta en el chat\n\n"
    "*Comandos disponibles:*\n"
    "/start — Iniciar la conversación\n"
    "/help — Mostrar esta ayuda\n\n"
    "Ejemplos de consultas:\n"
    "• \"Mi lavadora no enciende\"\n"
    "• \"Código de error E3 en mi lavavajillas\"\n"
    "• \"¿Cuál es la garantía de mi frigorífico?\"\n"
    "• \"Manual de la lavadora Samsung\""
)

_MSG_VOICE_EMPTY = (
    "No he podido entender el audio. ¿Puedes repetirlo más despacio o escribir tu consulta?"
)

_MSG_ERROR = (
    "Ha ocurrido un error inesperado. Por favor, inténtalo de nuevo o escribe tu consulta."
)

_MSG_AUDIO_DOWNLOAD_ERROR = (
    "No he podido descargar el audio. Por favor, inténtalo de nuevo."
)


# ---------------------------------------------------------------------------
# Validación de configuración
# ---------------------------------------------------------------------------


def _validate_config() -> None:
    """
    Verifica que todas las variables de entorno requeridas están configuradas.

    Raises:
        ValueError: Con mensaje descriptivo para cada variable faltante.
    """
    missing = []

    if not settings.telegram_bot_token:
        missing.append("TELEGRAM_BOT_TOKEN — obtén uno hablando con @BotFather en Telegram")
    if not settings.google_credentials_path:
        missing.append(
            "GOOGLE_APPLICATION_CREDENTIALS — ruta al JSON de cuenta de servicio de Google Cloud"
        )
    if not settings.dialogflow_project_id:
        missing.append(
            "DIALOGFLOW_PROJECT_ID — ID del proyecto en Google Cloud / Dialogflow ES"
        )

    if missing:
        msg = "Faltan las siguientes variables de entorno en el .env:\n"
        msg += "\n".join(f"  • {v}" for v in missing)
        raise ValueError(msg)


# ---------------------------------------------------------------------------
# Configuración de logging
# ---------------------------------------------------------------------------


def setup_logging(level: int = logging.INFO) -> None:
    """
    Configura el sistema de logging con el mismo formato que el backend.

    Solo debe llamarse desde __main__ para no interferir con otros loggers.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _temp_audio_path(user_id: int, suffix: str) -> Path:
    """
    Genera una ruta temporal única para archivos de audio.

    Args:
        user_id: ID del usuario de Telegram.
        suffix: Extensión del archivo (.oga, .wav).

    Returns:
        Path en el directorio temporal del sistema.
    """
    ts = int(time.time() * 1000)
    filename = f"techhome_{user_id}_{ts}{suffix}"
    return Path(tempfile.gettempdir()) / filename


async def _send_response_with_tts(
    update: Update,
    response_text: str,
    user_id: int,
) -> None:
    """
    Sintetiza una respuesta de texto a audio y la envía al usuario.

    Si la síntesis TTS falla, envía la respuesta como mensaje de texto.
    Siempre limpia el archivo de audio temporal tras el envío.

    Args:
        update: Objeto Update de python-telegram-bot.
        response_text: Texto de respuesta en español a sintetizar y enviar.
        user_id: ID del usuario (para nombrar el archivo temporal).
    """
    audio_path = _temp_audio_path(user_id, ".wav")

    try:
        tts_ok = await voice_handler.synthesize_speech(response_text, audio_path)

        if tts_ok and audio_path.exists():
            with open(audio_path, "rb") as audio_file:
                await update.message.reply_voice(voice=audio_file)
            logger.info(
                "Respuesta de voz enviada | user_id=%d | bytes=%d",
                user_id,
                audio_path.stat().st_size,
            )
        else:
            # Fallback a texto si TTS no funciona
            logger.warning(
                "TTS falló, enviando respuesta como texto | user_id=%d", user_id
            )
            await update.message.reply_text(response_text)

    except Exception as exc:
        logger.error(
            "Error al enviar respuesta | user_id=%d | error=%s", user_id, exc, exc_info=True
        )
        # Último fallback: intentar enviar el texto
        try:
            await update.message.reply_text(response_text)
        except Exception:
            pass

    finally:
        # Limpiar archivo temporal siempre
        if audio_path.exists():
            try:
                audio_path.unlink()
            except Exception as exc:
                logger.debug("No se pudo eliminar archivo temporal %s: %s", audio_path, exc)


# ---------------------------------------------------------------------------
# Handlers de comandos
# ---------------------------------------------------------------------------


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handler para el comando /start.

    Envía el mensaje de bienvenida con instrucciones de uso.
    """
    user = update.effective_user
    logger.info(
        "Comando /start | user_id=%d username='%s'",
        user.id,
        user.username or "N/A",
    )
    await update.message.reply_text(_MSG_START)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handler para el comando /help.

    Muestra los comandos disponibles y ejemplos de uso.
    """
    user = update.effective_user
    logger.info("Comando /help | user_id=%d", user.id)
    await update.message.reply_text(_MSG_HELP, parse_mode="Markdown")


# ---------------------------------------------------------------------------
# Handlers de mensajes
# ---------------------------------------------------------------------------


async def handle_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handler para mensajes de texto del usuario.

    Envía el texto a Dialogflow ES y responde con texto.

    Args:
        update: Update de Telegram con el mensaje de texto.
        context: Contexto del handler.
    """
    user = update.effective_user
    user_text = update.message.text.strip()

    logger.info("Texto recibido | user_id=%d | texto=%r", user.id, user_text[:100])

    # Indicar al usuario que estamos procesando
    await update.message.reply_chat_action(ChatAction.TYPING)

    start_time = time.perf_counter()

    # Consultar Dialogflow
    response_text = _dialogflow_client.detect_intent(user.id, user_text)

    elapsed_ms = (time.perf_counter() - start_time) * 1000
    logger.info(
        "Respuesta obtenida en %.0f ms | user_id=%d | respuesta=%r",
        elapsed_ms,
        user.id,
        response_text[:80] + "..." if len(response_text) > 80 else response_text,
    )

    # Responder con texto
    await update.message.reply_text(response_text)


async def handle_voice_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handler para mensajes de voz del usuario.

    Descarga el audio, lo transcribe con Whisper, consulta Dialogflow y
    responde con audio sintetizado por pyttsx3.

    Args:
        update: Update de Telegram con el mensaje de voz.
        context: Contexto del handler.
    """
    user = update.effective_user
    logger.info(
        "Audio recibido | user_id=%d | duration=%ds",
        user.id,
        update.message.voice.duration,
    )

    await update.message.reply_chat_action(ChatAction.TYPING)

    ogg_path = _temp_audio_path(user.id, ".oga")

    try:
        # 1. Descargar archivo de audio
        try:
            voice_file = await update.message.voice.get_file()
            await voice_file.download_to_drive(ogg_path)
            logger.debug(
                "Audio descargado | user_id=%d | path=%s | bytes=%d",
                user.id,
                ogg_path,
                ogg_path.stat().st_size if ogg_path.exists() else 0,
            )
        except Exception as exc:
            logger.error(
                "Error al descargar audio | user_id=%d | error=%s", user.id, exc, exc_info=True
            )
            await update.message.reply_text(_MSG_AUDIO_DOWNLOAD_ERROR)
            return

        # 2. Transcribir con Whisper STT
        start_time = time.perf_counter()
        transcribed_text = await voice_handler.transcribe_voice(ogg_path)
        stt_ms = (time.perf_counter() - start_time) * 1000

        if not transcribed_text:
            logger.warning("Transcripción vacía | user_id=%d", user.id)
            await update.message.reply_text(_MSG_VOICE_EMPTY)
            return

        logger.info(
            "STT completado en %.0f ms | user_id=%d | texto=%r",
            stt_ms,
            user.id,
            transcribed_text[:100],
        )

        # 3. Confirmar transcripción al usuario
        await update.message.reply_text(f'🎤 Escuché: "{transcribed_text}"')

        # 4. Consultar Dialogflow con el texto transcrito
        await update.message.reply_chat_action(ChatAction.TYPING)
        df_start = time.perf_counter()
        response_text = _dialogflow_client.detect_intent(user.id, transcribed_text)
        df_ms = (time.perf_counter() - df_start) * 1000

        logger.info(
            "Dialogflow respondió en %.0f ms | user_id=%d | respuesta=%r",
            df_ms,
            user.id,
            response_text[:80] + "..." if len(response_text) > 80 else response_text,
        )

        # 5. Enviar respuesta con TTS
        await _send_response_with_tts(update, response_text, user.id)

        total_ms = (time.perf_counter() - start_time) * 1000
        logger.info(
            "Flujo de voz completo en %.0f ms | user_id=%d",
            total_ms,
            user.id,
        )

    finally:
        # Limpiar archivo OGG descargado siempre
        if ogg_path.exists():
            try:
                ogg_path.unlink()
            except Exception as exc:
                logger.debug("No se pudo eliminar .oga temporal %s: %s", ogg_path, exc)


# ---------------------------------------------------------------------------
# Handler de errores global
# ---------------------------------------------------------------------------


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Handler global de errores para el bot.

    Captura cualquier excepción no manejada, la loguea con traceback completo
    y envía un mensaje de error amigable al usuario si es posible.

    Args:
        update: Objeto Update (puede ser None en algunos errores de red).
        context: Contexto con la excepción en context.error.
    """
    logger.error(
        "Error no manejado en el bot: %s",
        context.error,
        exc_info=context.error,
    )

    # Intentar notificar al usuario si tenemos un update válido
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(_MSG_ERROR)
        except Exception as exc:
            logger.debug("No se pudo enviar mensaje de error al usuario: %s", exc)


# ---------------------------------------------------------------------------
# Punto de entrada principal
# ---------------------------------------------------------------------------


def main() -> None:
    """
    Arranca el bot de Telegram TechHome Assistant.

    Pasos de inicialización:
    1. Validar variables de entorno
    2. Inicializar cliente Dialogflow
    3. Pre-cargar modelo Whisper (evita latencia en el primer mensaje de voz)
    4. Construir la aplicación con python-telegram-bot
    5. Registrar handlers
    6. Iniciar polling (bloquea hasta Ctrl+C)
    """
    global _dialogflow_client

    setup_logging()

    logger.info("=" * 60)
    logger.info("Iniciando TechHome Assistant Bot...")

    # 1. Validar configuración
    try:
        _validate_config()
    except ValueError as exc:
        logger.error("Error de configuración:\n%s", exc)
        raise SystemExit(1)

    # 2. Inicializar cliente Dialogflow
    try:
        _dialogflow_client = DialogflowClient()
    except ValueError as exc:
        logger.error("Error al inicializar Dialogflow: %s", exc)
        raise SystemExit(1)

    # 3. Pre-cargar modelo Whisper para reducir latencia del primer mensaje de voz
    logger.info("Pre-cargando modelo Whisper...")
    try:
        voice_handler.preload_whisper()
    except Exception as exc:
        logger.warning(
            "No se pudo pre-cargar Whisper (se cargará en el primer mensaje de voz): %s", exc
        )

    # 4. Construir aplicación
    app = ApplicationBuilder().token(settings.telegram_bot_token).build()

    # 5. Registrar handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_message))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice_message))
    app.add_error_handler(error_handler)

    logger.info("Bot configurado. Iniciando polling...")
    logger.info("Presiona Ctrl+C para detener.")
    logger.info("=" * 60)

    # 6. Iniciar polling (bloqueante hasta SIGINT/SIGTERM)
    app.run_polling(allowed_updates=Update.ALL_TYPES)

    logger.info("Bot detenido.")


if __name__ == "__main__":
    main()
