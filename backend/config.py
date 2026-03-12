"""
config.py - Configuración centralizada para TechHome Assistant.

Carga las variables de entorno desde el archivo .env en la raíz del proyecto
y las expone como un singleton inmutable `settings` importable por todos los módulos.

Uso:
    from backend.config import settings
    print(settings.chunk_size)  # 500
"""

import os
import logging
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Raíz del proyecto: dos niveles arriba de este archivo (backend/ -> raíz)
_PROJECT_ROOT = Path(__file__).parent.parent

# Cargar .env desde la raíz del proyecto (si existe)
load_dotenv(_PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    """
    Configuración inmutable del proyecto.

    Todos los módulos comparten la misma instancia (singleton).
    """

    # --- Paths ---
    # Carpeta donde están los PDFs a indexar
    documents_path: Path
    # Carpeta donde ChromaDB guarda su base de datos en disco
    chromadb_path: Path

    # --- Modelo de embeddings ---
    # DEBE ser idéntico en ingesta.py y rag.py para que las búsquedas funcionen
    embedding_model: str

    # --- Chunking: cómo dividir el texto de cada página ---
    # Tamaño máximo de cada fragmento de texto en caracteres
    chunk_size: int
    # Cuántos caracteres se solapan entre chunks consecutivos (continuidad de contexto)
    chunk_overlap: int

    # --- OCR ---
    # Si una página tiene menos de N caracteres nativos, se activa Tesseract OCR
    ocr_min_text_length: int

    # --- RAG (usado en webhook.py - Tarea 2) ---
    # Cuántos chunks recuperar por cada búsqueda semántica
    rag_top_k: int

    # --- API Keys (opcionales para ingesta, requeridas en tareas 2 y 3) ---
    # Groq: Llama 3.1, LLM principal del webhook (rápido y gratuito)
    groq_api_key: str | None
    # OpenAI: GPT-4o Mini, alternativa si Groq no está disponible
    openai_api_key: str | None
    # Telegram: token del bot, usado en bot.py
    telegram_bot_token: str | None
    # Dialogflow: path al JSON de credenciales de Google Cloud, usado en bot.py
    google_credentials_path: str | None
    # ID del proyecto en Google Cloud donde está configurado Dialogflow ES
    dialogflow_project_id: str | None
    # Idioma de Dialogflow
    dialogflow_language_code: str


def load_settings() -> Settings:
    """
    Construye y devuelve un objeto Settings leyendo las variables de entorno.

    Las variables con valores por defecto son opcionales en el .env.
    Las API keys se cargan como None si no están definidas; cada módulo
    que las necesita es responsable de validar su presencia al arrancar.

    Returns:
        Settings: objeto de configuración inmutable.
    """
    project_root = _PROJECT_ROOT

    # Paths: se resuelven relativos a la raíz del proyecto
    documents_path = Path(
        os.getenv("DOCUMENTS_PATH", "./documentos")
    )
    if not documents_path.is_absolute():
        documents_path = project_root / documents_path

    chromadb_path = Path(
        os.getenv("CHROMADB_PATH", "./chromadb_storage")
    )
    if not chromadb_path.is_absolute():
        chromadb_path = project_root / chromadb_path

    return Settings(
        documents_path=documents_path,
        chromadb_path=chromadb_path,
        embedding_model=os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
        chunk_size=int(os.getenv("CHUNK_SIZE", "500")),
        chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "50")),
        ocr_min_text_length=int(os.getenv("OCR_MIN_TEXT_LENGTH", "50")),
        rag_top_k=int(os.getenv("RAG_TOP_K", "3")),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN"),
        google_credentials_path=os.getenv("GOOGLE_APPLICATION_CREDENTIALS"),
        dialogflow_project_id=os.getenv("DIALOGFLOW_PROJECT_ID"),
        dialogflow_language_code=os.getenv("DIALOGFLOW_LANGUAGE_CODE", "es"),
    )

settings = load_settings()
