"""
voice_handler.py - Handlers de voz para TechHome Assistant.

Proporciona funciones asíncronas para:
- STT (Speech-to-Text): convierte archivos de audio OGG a texto usando Whisper.
- TTS (Text-to-Speech): convierte texto a audio MP3 usando pyttsx3.

Consideraciones de threading:
    - Whisper y pyttsx3 son operaciones síncronas y bloqueantes. Se ejecutan
      en ThreadPoolExecutors para no bloquear el event loop de asyncio del bot.
    - pyttsx3 en Windows usa objetos COM que NO son thread-safe entre hilos.
      Por eso se usa un executor DEDICADO con max_workers=1 para TTS.
      Todos los modelos de Whisper se cargan como lazy singletons (patrón de rag.py)
      para evitar el coste de carga (~5s) en cada mensaje de voz.

Uso:
    from telegram_bot.voice_handler import transcribe_voice, synthesize_speech
    from pathlib import Path

    texto = await transcribe_voice(Path("/tmp/audio.oga"))
    ok = await synthesize_speech("Hola, soy TechHome", Path("/tmp/respuesta.mp3"))
"""

from __future__ import annotations

import asyncio
import logging
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy singletons — se crean en la primera llamada, no al importar
# ---------------------------------------------------------------------------

_whisper_model: Any = None

# Executor dedicado con un solo hilo para pyttsx3 (restricción COM de Windows)
_tts_executor: ThreadPoolExecutor = ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="tts_worker",
)

# Número máximo de palabras a sintetizar (para mantener latencia < 500ms)
_TTS_MAX_WORDS = 80


# ---------------------------------------------------------------------------
# STT — Whisper
# ---------------------------------------------------------------------------


def _get_whisper_model() -> Any:
    """
    Devuelve el modelo Whisper, cargándolo en la primera llamada.

    Modelo "base": ~150MB, equilibrio entre velocidad y precisión para español.
    La carga inicial tarda ~5 segundos; las llamadas posteriores son inmediatas.

    Returns:
        Modelo Whisper listo para transcribir.
    """
    global _whisper_model
    if _whisper_model is None:
        import whisper  # importación tardía para no penalizar el arranque del bot
        logger.info("Cargando modelo Whisper 'base'...")
        _whisper_model = whisper.load_model("base")
        logger.info("Modelo Whisper cargado correctamente.")
    return _whisper_model


def _transcribe_blocking(ogg_file_path: Path) -> str:
    """
    Transcribe un archivo de audio a texto (función síncrona para thread pool).

    Whisper acepta archivos OGG Opus directamente (formato enviado por Telegram).
    Se fuerza el idioma español para evitar detecciones incorrectas.

    Args:
        ogg_file_path: Ruta al archivo de audio .oga/.ogg descargado de Telegram.

    Returns:
        Texto transcrito en español, o string vacío si el audio es ininteligible.

    Raises:
        Exception: Propagada al caller async para manejo de errores.
    """
    model = _get_whisper_model()
    logger.debug("Transcribiendo archivo: %s", ogg_file_path)

    result = model.transcribe(
        str(ogg_file_path),
        language="es",  # forzar español para evitar detecciones incorrectas
        fp16=False,      # fp16=False para compatibilidad con CPU
        verbose=False,
    )

    transcribed_text: str = result.get("text", "").strip()
    logger.debug("Transcripción completada: %r", transcribed_text[:100])
    return transcribed_text


async def transcribe_voice(ogg_file_path: Path) -> str:
    """
    Convierte un archivo de audio OGG a texto usando Whisper STT.

    Ejecuta la transcripción en un thread pool para no bloquear el event loop
    de asyncio del bot de Telegram.

    Args:
        ogg_file_path: Ruta al archivo .oga descargado desde Telegram.

    Returns:
        Texto transcrito en español. Devuelve string vacío si:
        - El audio contiene solo silencio
        - El archivo está corrupto o vacío
        - Whisper no puede procesar el audio
    """
    if not ogg_file_path.exists():
        logger.error("Archivo de audio no encontrado: %s", ogg_file_path)
        return ""

    file_size = ogg_file_path.stat().st_size
    if file_size == 0:
        logger.warning("Archivo de audio vacío: %s", ogg_file_path)
        return ""

    # Rechazar archivos excesivamente grandes (> 20MB)
    max_size_bytes = 20 * 1024 * 1024
    if file_size > max_size_bytes:
        logger.warning(
            "Archivo de audio demasiado grande (%d bytes > %d): %s",
            file_size,
            max_size_bytes,
            ogg_file_path,
        )
        return ""

    try:
        loop = asyncio.get_event_loop()
        text = await loop.run_in_executor(None, _transcribe_blocking, ogg_file_path)
        return text
    except Exception as exc:
        logger.error(
            "Error al transcribir audio '%s': %s",
            ogg_file_path,
            exc,
            exc_info=True,
        )
        return ""


# ---------------------------------------------------------------------------
# TTS — pyttsx3
# ---------------------------------------------------------------------------


def _synthesize_blocking(text: str, output_path: Path) -> bool:
    """
    Convierte texto a audio y lo guarda en disco (función síncrona para thread pool).

    Debe ejecutarse SIEMPRE en el _tts_executor (single-threaded) por la
    restricción COM de pyttsx3 en Windows.

    Args:
        text: Texto en español a sintetizar (se trunca a _TTS_MAX_WORDS palabras).
        output_path: Ruta donde guardar el archivo de audio resultante.

    Returns:
        True si la síntesis fue exitosa, False en caso contrario.
    """
    try:
        import pyttsx3  # importación tardía

        # Truncar texto largo para mantener latencia aceptable
        words = text.split()
        if len(words) > _TTS_MAX_WORDS:
            text = " ".join(words[:_TTS_MAX_WORDS]) + "..."
            logger.debug("Texto truncado a %d palabras para TTS.", _TTS_MAX_WORDS)

        engine = pyttsx3.init()

        # Ajustar velocidad para claridad en español (150 wpm = velocidad natural)
        engine.setProperty("rate", 150)

        # Intentar seleccionar voz en español si está disponible
        voices = engine.getProperty("voices")
        spanish_voice = None
        for voice in voices:
            if "es" in voice.id.lower() or "spanish" in voice.name.lower():
                spanish_voice = voice
                break
        if spanish_voice:
            engine.setProperty("voice", spanish_voice.id)
            logger.debug("Voz española seleccionada: %s", spanish_voice.name)

        engine.save_to_file(text, str(output_path))
        engine.runAndWait()
        engine.stop()

        if not output_path.exists() or output_path.stat().st_size == 0:
            logger.error("pyttsx3 no generó el archivo de audio: %s", output_path)
            return False

        logger.debug(
            "TTS completado: %d bytes → %s",
            output_path.stat().st_size,
            output_path,
        )
        return True

    except Exception as exc:
        logger.error("Error en pyttsx3 TTS: %s", exc, exc_info=True)
        return False


async def synthesize_speech(text: str, output_path: Path) -> bool:
    """
    Convierte texto a audio usando pyttsx3 TTS.

    Ejecuta la síntesis en el _tts_executor (single-threaded dedicado) para
    respetar la restricción COM de pyttsx3 en Windows.

    Args:
        text: Texto en español a sintetizar.
        output_path: Ruta donde guardar el archivo de audio (.wav o .mp3 según OS).

    Returns:
        True si la síntesis fue exitosa y el archivo existe.
        False si pyttsx3 falló — el bot debe enviar texto como fallback.
    """
    if not text.strip():
        logger.warning("synthesize_speech llamado con texto vacío.")
        return False

    try:
        loop = asyncio.get_event_loop()
        success = await loop.run_in_executor(
            _tts_executor,
            _synthesize_blocking,
            text,
            output_path,
        )
        return success
    except Exception as exc:
        logger.error("Error al lanzar TTS en executor: %s", exc, exc_info=True)
        return False


def preload_whisper() -> None:
    """
    Pre-carga el modelo Whisper al arrancar el bot.

    Llamar desde main() antes de iniciar el polling para que la primera
    nota de voz no sufra latencia extra de carga del modelo (~5s).
    """
    _get_whisper_model()


# ---------------------------------------------------------------------------
# Test manual (ejecutar como módulo para verificar STT y TTS)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import logging as _logging

    _logging.basicConfig(
        level=_logging.DEBUG,
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    async def _test() -> None:
        print("=== Test voice_handler ===")

        # Test TTS
        print("\n[TTS] Sintetizando texto de prueba...")
        tmp_path = Path(tempfile.gettempdir()) / "techhome_test_tts.wav"
        ok = await synthesize_speech(
            "Hola, soy el asistente de TechHome. ¿En qué puedo ayudarte?",
            tmp_path,
        )
        if ok:
            print(f"[TTS] OK — archivo generado: {tmp_path} ({tmp_path.stat().st_size} bytes)")
        else:
            print("[TTS] FALLO — pyttsx3 no pudo generar audio.", file=sys.stderr)

        # Test STT: requiere un archivo .oga real
        test_audio = Path("test_audio.oga")
        if test_audio.exists():
            print(f"\n[STT] Transcribiendo {test_audio}...")
            text = await transcribe_voice(test_audio)
            if text:
                print(f"[STT] OK — transcripción: {text!r}")
            else:
                print("[STT] Transcripción vacía (silencio o archivo corrupto).")
        else:
            print(f"\n[STT] Skipped — coloca un archivo '{test_audio}' para probar STT.")

    asyncio.run(_test())
