"""
ingesta.py - Pipeline offline de ingesta OCR → ChromaDB para TechHome Assistant.

Lee PDFs de la carpeta documentos/, extrae el texto (nativo o con OCR si la
página está escaneada), divide en chunks, genera embeddings y los almacena
en ChromaDB con metadata estructurada.

Uso:
    python -m backend.ingesta
    python backend/ingesta.py
"""

import hashlib
import logging
import re
import sys
from pathlib import Path
from typing import Any

import chromadb
import fitz  # PyMuPDF
import pytesseract
from langchain_text_splitters import RecursiveCharacterTextSplitter
from PIL import Image
from sentence_transformers import SentenceTransformer
from tqdm import tqdm

from backend.config import settings

# Logger del módulo de forma individual
logger = logging.getLogger(__name__)

# Números de serie: 2-4 letras, guión opcional, 4-8 dígitos, sufijo alfanumérico
_SERIAL_PATTERN = re.compile(r"\b[A-Z]{2,4}-?\d{4,8}-?[A-Z0-9]{0,4}\b")

# Códigos de error: E/F seguido de 2-4 dígitos, o la palabra ERROR + número
_ERROR_CODE_PATTERN = re.compile(
    r"\b[EF]\d{2,4}\b|\bERROR\s+\d{2,4}\b", re.IGNORECASE
)

# Modelos de producto: 2-6 letras, espacio/guión opcional, 3-6 dígitos con sufijo
_MODEL_PATTERN = re.compile(r"\b[A-Z]{2,6}\s*-?\s*\d{3,6}[A-Z]{0,3}\b")


## Configuración de logging 

def setup_logging(level: int = logging.INFO) -> None:
    """
    Configura el sistema de logging para mostrar mensajes en la terminal.

    Formato: '2025-01-10 10:23:01 INFO  [ingesta] Mensaje aquí'

    Args:
        level: Nivel mínimo de logging (por defecto INFO).
               Usar logging.DEBUG para ver más detalles.
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-5s [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


## Extracción de texto
def is_page_native_text(page: fitz.Page, min_length: int) -> bool:
    """
    Determina si una página PDF tiene texto nativo suficiente.

    Extrae el texto con PyMuPDF. Si tiene menos de `min_length` caracteres
    (por defecto 50), la página se considera escaneada y necesita OCR.

    Args:
        page: Objeto página de PyMuPDF.
        min_length: Mínimo de caracteres para considerar texto "real".

    Returns:
        True si la página tiene texto nativo, False si necesita OCR.
    """
    text = page.get_text("text").strip()
    return len(text) >= min_length


def extract_text_native(page: fitz.Page) -> str:
    """
    Extrae texto de una página PDF con texto nativo (no escaneada).

    Usa page.get_text("text") de PyMuPDF, que preserva el orden de lectura.

    Args:
        page: Objeto página de PyMuPDF.

    Returns:
        Texto extraído, sin espacios iniciales ni finales.
    """
    return page.get_text("text").strip()


def extract_text_with_ocr(page: fitz.Page, dpi: int = 300) -> str:
    """
    Extrae texto de una página escaneada usando Tesseract OCR.

    Proceso:
        1. Renderiza la página a una imagen PNG a 300 DPI con PyMuPDF.
           (300 DPI es el estándar para OCR fiable en documentos técnicos)
        2. Convierte el pixmap a una imagen PIL.
        3. Pasa la imagen a Tesseract para extraer el texto en español.

    Nunca lanza excepción: si OCR falla, loguea WARNING y devuelve "".

    Args:
        page: Objeto página de PyMuPDF (la "hoja" del PDF a procesar).
        dpi: Resolución de renderizado. 300 DPI = calidad óptima para OCR.

    Returns:
        Texto extraído por OCR, o "" si el proceso falló.
    """
    try:
        # Calcular la matriz de transformación para el DPI deseado
        # PyMuPDF usa 72 DPI por defecto; multiplicamos para escalar
        zoom = dpi / 72
        matrix = fitz.Matrix(zoom, zoom)

        # Renderizar la página PDF como imagen de alta resolución
        pixmap = page.get_pixmap(matrix=matrix)

        # Convertir pixmap de PyMuPDF a imagen PIL que entiende Tesseract
        img = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)

        # Aplicar OCR en español
        text = pytesseract.image_to_string(img, lang="spa")
        return text.strip()

    except pytesseract.TesseractNotFoundError:
        logger.error(
            "Tesseract no encontrado. Instálalo: https://tesseract-ocr.github.io/"
        )
        return ""
    except Exception as e:
        logger.warning("OCR falló en página %d: %s", page.number, e)
        return ""


def extract_page_text(
    page: fitz.Page, min_ocr_length: int
) -> tuple[str, bool]:
    """
    Auto-detecta si una página necesita OCR y extrae su texto.

    Args:
        page: Objeto página de PyMuPDF (una hoja del PDF).
        min_ocr_length: Umbral de caracteres para decidir si activar OCR.

    Returns:
        Tupla (texto, used_ocr):
            - texto: string con el contenido extraído (puede ser "")
            - used_ocr: True si se usó Tesseract, False si fue texto nativo
    """
    if is_page_native_text(page, min_ocr_length):
        return extract_text_native(page), False
    else:
        logger.debug(
            "Página %d: texto nativo insuficiente → activando OCR", page.number
        )
        return extract_text_with_ocr(page), True


## Metadata
def extract_product_from_filename(filepath: Path) -> str:
    """
    Deriva un nombre de producto legible a partir del nombre del archivo PDF.

    Elimina prefijos comunes como "manual_" o "codigos_error_" y aplica
    formato de título.

    Ejemplos:
        "manual_lavadora_ejemplo.pdf"  → "Lavadora Ejemplo"
        "codigos_error_ejemplo.pdf"    → "Ejemplo"
        "manual_nevera_ejemplo.pdf"    → "Nevera Ejemplo"

    Args:
        filepath: Path al archivo PDF.

    Returns:
        Nombre del producto en formato título.
    """
    stem = filepath.stem  # nombre sin extensión
    # Eliminar prefijos conocidos
    stem = re.sub(r"^(manual|codigos_error|guia|instrucciones)_?", "", stem, flags=re.IGNORECASE)
    # Reemplazar separadores por espacios y aplicar título
    return stem.replace("_", " ").replace("-", " ").title().strip()


def extract_metadata_from_text(text: str) -> dict[str, str]:
    """
    Aplica regex al texto de un chunk para extraer entidades estructuradas.

    Detecta:
        - serial_numbers: números de serie tipo "AB-12345678"
        - error_codes: códigos de error tipo "E01", "F12", "ERROR 24"
        - model_references: modelos tipo "WM-6500A", "NV900X"

    Los resultados se serializan como strings separados por comas porque
    ChromaDB no admite listas como valores de metadata (solo str, int, float, bool).

    Args:
        text: Texto del chunk a analizar.

    Returns:
        Diccionario con claves "serial_numbers", "error_codes", "model_references".
        Valores son strings CSV, o "" si no se encontró nada.
    """
    serials = list(dict.fromkeys(_SERIAL_PATTERN.findall(text)))
    errors = list(dict.fromkeys(_ERROR_CODE_PATTERN.findall(text)))
    models = list(dict.fromkeys(_MODEL_PATTERN.findall(text)))

    return {
        "serial_numbers": ",".join(serials),
        "error_codes": ",".join(errors),
        "model_references": ",".join(models),
    }


## Deduplicación 

def generate_chunk_id(
    source_path: Path, page_num: int, chunk_index: int, text: str
) -> str:
    """
    Genera un ID único y determinístico para un chunk usando SHA-256.

    El ID se construye a partir de: nombre de archivo + número de página +
    índice del chunk + primeros 100 caracteres del texto. Esto garantiza que:
        - El mismo chunk siempre produce el mismo ID (determinístico)
        - Si se re-ejecuta el script, ChromaDB actualiza en lugar de duplicar
        - El ID es legible (incluye el nombre del producto como prefijo)

    Formato: "{nombre_producto}_{16_chars_hex}"
    Ejemplo: "lavadora_ejemplo_a3f7c891d2e45b01"

    Args:
        source_path: Path al archivo PDF de origen.
        page_num: Número de página (0-based).
        chunk_index: Índice del chunk dentro de la página (0-based).
        text: Texto del chunk (se usan los primeros 100 chars en el hash).

    Returns:
        ID único como string.
    """
    fingerprint = f"{source_path.name}|page={page_num}|chunk={chunk_index}|{text[:100]}"
    hash_prefix = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:16]
    product_slug = source_path.stem.lower().replace(" ", "_")
    return f"{product_slug}_{hash_prefix}"


## Procesamiento de PDFs 

def process_pdf(
    filepath: Path,
    text_splitter: RecursiveCharacterTextSplitter,
    min_ocr_length: int,
) -> list[dict[str, Any]]:
    """
    Procesa un archivo PDF completo y devuelve una lista de chunks con metadata.

    Para cada página del PDF:
        1. Extrae texto (nativo o con OCR si la página está escaneada)
        2. Divide el texto en chunks con el text_splitter
        3. Extrae metadata con regex (series, errores, modelos)
        4. Genera un ID determinístico para cada chunk

    El chunking se hace por página (no por documento completo) para preservar
    el número de página exacto en la metadata, útil para citar fuentes.

    Args:
        filepath: Path absoluto al archivo PDF.
        text_splitter: Instancia configurada de RecursiveCharacterTextSplitter.
        min_ocr_length: Umbral para activar OCR (de settings.ocr_min_text_length).

    Returns:
        Lista de dicts, cada uno con:
            {
                "id": str,              # ID único SHA-256
                "text": str,            # Texto del chunk
                "metadata": {
                    "source": str,      # Nombre del archivo (sin path)
                    "page": int,        # Número de página (1-based para legibilidad)
                    "producto": str,    # Nombre derivado del filename
                    "used_ocr": bool,   # True si alguna página usó Tesseract
                    "serial_numbers": str,
                    "error_codes": str,
                    "model_references": str,
                }
            }
        Devuelve [] si el archivo está corrupto o no se puede leer.
    """
    chunks: list[dict[str, Any]] = []
    producto = extract_product_from_filename(filepath)

    try:
        doc = fitz.open(str(filepath))
    except fitz.FileDataError as e:
        logger.error("PDF corrupto, se omite '%s': %s", filepath.name, e)
        return []
    except Exception as e:
        logger.error("Error abriendo '%s': %s", filepath.name, e)
        return []

    logger.info("Procesando: %s (%d páginas)", filepath.name, len(doc))

    for page in doc:
        page_num = page.number  # 0-based internamente
        text, used_ocr = extract_page_text(page, min_ocr_length)

        if not text:
            logger.warning(
                "Sin texto en página %d de '%s' — se omite",
                page_num + 1,
                filepath.name,
            )
            continue

        # Dividir el texto de esta página en chunks
        page_chunks = text_splitter.split_text(text)

        for chunk_index, chunk_text in enumerate(page_chunks):
            if not chunk_text.strip():
                continue

            chunk_id = generate_chunk_id(filepath, page_num, chunk_index, chunk_text)
            meta = extract_metadata_from_text(chunk_text)

            chunks.append({
                "id": chunk_id,
                "text": chunk_text,
                "metadata": {
                    "source": filepath.name,
                    "page": page_num + 1,   # 1-based para que sea legible
                    "producto": producto,
                    "used_ocr": used_ocr,
                    **meta,
                },
            })

    num_pages = len(doc)
    doc.close()
    logger.debug(
        "'%s': %d chunks generados desde %d páginas",
        filepath.name,
        len(chunks),
        num_pages,
    )
    return chunks


## ChromaDB
def get_or_create_collection(
    chroma_path: Path,
    collection_name: str = "techhome_manuals",
) -> chromadb.Collection:
    """
    Inicializa ChromaDB con persistencia en disco y devuelve la colección.

    PersistentClient guarda todos los vectores en un archivo SQLite en
    `chroma_path`. Los datos sobreviven entre ejecuciones del script.

    Si la colección ya existe (de una ejecución anterior), la recupera.
    Si no existe, la crea nueva.

    Args:
        chroma_path: Directorio donde ChromaDB almacena su base de datos.
        collection_name: Nombre de la colección vectorial.

    Returns:
        Objeto Collection de ChromaDB listo para usar.
    """
    chroma_path.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_path))
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},  # cosine distance para sentence-transformers
    )
    logger.info(
        "ChromaDB inicializado en '%s'. Colección '%s': %d chunks existentes",
        chroma_path,
        collection_name,
        collection.count(),
    )
    return collection


def ingest_chunks_to_chromadb(
    collection: chromadb.Collection,
    chunks: list[dict[str, Any]],
    embedding_model: SentenceTransformer,
    batch_size: int = 64,
) -> int:
    """
    Genera embeddings para los chunks y los inserta en ChromaDB en lotes.

    Usa collection.upsert() en lugar de add() para ser idempotente:
        - Si el chunk (por su ID) ya existe → se actualiza
        - Si es nuevo → se inserta
    Esto permite re-ejecutar el script sin crear duplicados.

    Los embeddings se generan en lotes de `batch_size` para equilibrar
    uso de memoria (~250 MB para all-MiniLM-L6-v2) y velocidad.

    Args:
        collection: Colección ChromaDB destino.
        chunks: Lista de chunks de process_pdf().
        embedding_model: Modelo SentenceTransformer ya cargado en memoria.
        batch_size: Chunks por lote de embedding/upsert (default 64).

    Returns:
        Número de chunks procesados correctamente.
    """
    total_upserted = 0

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        try:
            texts = [c["text"] for c in batch]
            ids = [c["id"] for c in batch]
            metadatas = [c["metadata"] for c in batch]

            # Generar embeddings para todo el lote de una vez (eficiente)
            embeddings = embedding_model.encode(
                texts, show_progress_bar=False, convert_to_numpy=True
            ).tolist()

            collection.upsert(
                ids=ids,
                documents=texts,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            total_upserted += len(batch)

        except Exception as e:
            logger.error(
                "Error en lote %d-%d: %s",
                i,
                i + len(batch),
                e,
            )

    return total_upserted


# ─── Orquestación principal ──────────────────────────────────────────────────

def main() -> None:
    """
    Punto de entrada del pipeline de ingesta.

    Flujo:
        1. Configura logging
        2. Busca PDFs en settings.documents_path
        3. Carga el modelo de embeddings
        4. Inicializa ChromaDB
        5. Procesa cada PDF con barra de progreso
        6. Muestra resumen final
        7. Sale con código 1 si algún archivo falló
    """
    setup_logging()
    logger.info("=" * 60)
    logger.info("TechHome Assistant - Pipeline de Ingesta")
    logger.info("=" * 60)
    logger.info("Directorio de documentos : %s", settings.documents_path)
    logger.info("Directorio ChromaDB      : %s", settings.chromadb_path)
    logger.info("Modelo de embeddings     : %s", settings.embedding_model)
    logger.info("Chunk size / overlap     : %d / %d chars", settings.chunk_size, settings.chunk_overlap)

    # Buscar PDFs
    pdf_files = sorted(settings.documents_path.glob("*.pdf"))
    if not pdf_files:
        logger.critical(
            "No se encontraron PDFs en '%s'. Añade archivos PDF y vuelve a ejecutar.",
            settings.documents_path,
        )
        sys.exit(1)

    logger.info("PDFs encontrados: %d", len(pdf_files))
    for f in pdf_files:
        logger.info("  - %s (%.1f KB)", f.name, f.stat().st_size / 1024)

    # Cargar modelo de embeddings (descarga automática en la primera ejecución)
    logger.info("Cargando modelo de embeddings '%s'...", settings.embedding_model)
    model = SentenceTransformer(settings.embedding_model)
    logger.info("Modelo cargado correctamente")

    # Configurar el divisor de texto
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    # Inicializar ChromaDB
    collection = get_or_create_collection(settings.chromadb_path)

    # Estadísticas globales
    files_processed = 0
    files_failed = 0
    total_chunks = 0

    # Procesar cada PDF con barra de progreso
    for filepath in tqdm(pdf_files, desc="Procesando PDFs", unit="archivo"):
        chunks = process_pdf(filepath, text_splitter, settings.ocr_min_text_length)

        if not chunks:
            files_failed += 1
            logger.warning("'%s' no generó chunks — marcado como fallido", filepath.name)
            continue

        upserted = ingest_chunks_to_chromadb(collection, chunks, model)
        total_chunks += upserted
        files_processed += 1
        logger.info(
            "'%s': %d chunks almacenados en ChromaDB",
            filepath.name,
            upserted,
        )

    # Resumen final
    logger.info("=" * 60)
    logger.info("RESUMEN FINAL")
    logger.info("  Archivos procesados : %d", files_processed)
    logger.info("  Archivos fallidos   : %d", files_failed)
    logger.info("  Chunks totales      : %d", total_chunks)
    logger.info("  Total en ChromaDB   : %d", collection.count())
    logger.info("=" * 60)

    if files_failed > 0:
        logger.warning("Algunos archivos fallaron. Revisa los logs anteriores.")
        sys.exit(1)

    logger.info("Ingesta completada con éxito.")


if __name__ == "__main__":
    main()
