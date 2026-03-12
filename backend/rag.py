"""
rag.py - Pipeline RAG (Retrieval-Augmented Generation) para TechHome Assistant.

Combina búsqueda semántica en ChromaDB con generación de texto via GPT-4o Mini
para responder consultas sobre electrodomésticos basándose en los manuales indexados.

Flujo:
    1. _build_query() → construye query semántica según el intent de Dialogflow
    2. retrieve()     → busca chunks relevantes en ChromaDB por similitud coseno
    3. generate()     → orquesta todo y llama al LLM con el contexto encontrado

Uso:
    from backend import rag

    respuesta = rag.generate(
        intent_name="resolver.averia",
        parameters={"tipo-producto": "lavadora", "sintoma": "no enciende"},
        query_text="mi lavadora no enciende",
    )
"""

from __future__ import annotations

import logging
from typing import Any

import chromadb
from sentence_transformers import SentenceTransformer

from backend import llm_client
from backend.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Nombre de la colección en ChromaDB — debe coincidir con ingesta.py (línea 358)
COLLECTION_NAME = "techhome_manuals"

# Umbral mínimo de similitud coseno para considerar un chunk relevante.
# similitud = 1.0 - distancia_coseno (ChromaDB devuelve distancia, no similitud)
# 0.3 significa "al menos algo relacionado con el tema"
_RELEVANCE_THRESHOLD = 0.3

# ---------------------------------------------------------------------------
# Lazy singletons — se crean la primera vez que se necesitan, no al importar
# ---------------------------------------------------------------------------

_model: SentenceTransformer | None = None
_collection: chromadb.Collection | None = None


def _get_model() -> SentenceTransformer:
    """
    Devuelve el modelo de embeddings, cargándolo en la primera llamada.

    IMPORTANTE: Debe ser el MISMO modelo usado en ingesta.py para que los
    vectores almacenados en ChromaDB sean comparables con las queries.
    Modelo: all-MiniLM-L6-v2 (configurado en settings.embedding_model)

    Returns:
        Instancia de SentenceTransformer lista para usar.
    """
    global _model
    if _model is None:
        logger.info("Cargando modelo de embeddings '%s'...", settings.embedding_model)
        _model = SentenceTransformer(settings.embedding_model)
        logger.info("Modelo de embeddings cargado correctamente.")
    return _model


def _get_collection() -> chromadb.Collection:
    """
    Devuelve la colección ChromaDB, abriendo la conexión en la primera llamada.

    Returns:
        Colección ChromaDB con los chunks de los manuales indexados.

    Raises:
        Exception: Si ChromaDB no puede abrir el directorio o la colección
            no existe (hay que ejecutar ingesta.py primero).
    """
    global _collection
    if _collection is None:
        logger.info("Conectando a ChromaDB en '%s'...", settings.chromadb_path)
        client = chromadb.PersistentClient(path=str(settings.chromadb_path))
        _collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        count = _collection.count()
        logger.info(
            "Colección '%s' conectada. Chunks almacenados: %d", COLLECTION_NAME, count
        )
    return _collection


# ---------------------------------------------------------------------------
# Construcción de queries semánticas
# ---------------------------------------------------------------------------


def _build_query(
    intent_name: str,
    parameters: dict[str, Any],
    query_text: str,
) -> str:
    """
    Construye una query semántica optimizada según el intent detectado por Dialogflow.

    En lugar de buscar el texto literal del usuario, construimos frases descriptivas
    que el modelo de embeddings puede comparar mejor con el contenido de los manuales.
    Por ejemplo: "lavadora ruido solución reparación" recupera mejor los pasos de
    reparación que solo "mi lavadora hace ruido".

    Args:
        intent_name: displayName del intent en minúsculas, ej: "resolver.averia".
        parameters: Parámetros extraídos por Dialogflow, ej: {"tipo-producto": "lavadora"}.
        query_text: Texto original del usuario como fallback.

    Returns:
        String de query listo para convertir en embedding.
    """
    # Extraer parámetros comunes (pueden ser string vacío si no se rellenaron)
    tipo_producto = str(parameters.get("tipo-producto") or parameters.get("tipo_producto", "")).strip()
    sintoma = str(parameters.get("sintoma", "")).strip()
    funcion = str(parameters.get("funcion", "")).strip()
    codigo_error = str(parameters.get("codigo-error") or parameters.get("codigo_error", "")).strip()

    # Expansión de sinónimos para mejorar la recuperación semántica
    _SYNONYMS: dict[str, str] = {
        "nevera": "nevera frigorífico",
        "frigorifico": "nevera frigorífico",
        "frigorífico": "nevera frigorífico",
        "frig": "nevera frigorífico",
    }
    tipo_producto = _SYNONYMS.get(tipo_producto.lower(), tipo_producto)

    query: str = ""

    if intent_name == "resolver.averia":
        parts = [p for p in [tipo_producto, sintoma, "solución reparación"] if p]
        query = " ".join(parts)

    elif intent_name == "consultar.caracteristicas":
        modelo = str(parameters.get("modelo", "")).strip()
        parts = [p for p in [tipo_producto, modelo, "características especificaciones técnicas"] if p]
        query = " ".join(parts)

    elif intent_name == "consultar.manual":
        parts = [p for p in [tipo_producto, funcion, "instrucciones manual"] if p]
        query = " ".join(parts)

    elif intent_name in ("resolver.averia - codigo.error", "resolver.averia-codigo.error"):
        parts = [p for p in ["código error", codigo_error, "solución"] if p]
        query = " ".join(parts)

    elif intent_name in ("garantia.consultar", "garantia.consultar - numero.serie"):
        parts = [p for p in [tipo_producto, "garantía cobertura años piezas mano de obra"] if p]
        query = " ".join(parts)

    elif intent_name == "devolucion.solicitar":
        motivo = str(parameters.get("motivo", "")).strip()
        parts = [p for p in [tipo_producto, "devolución plazo política devolver reembolso", motivo] if p]
        query = " ".join(parts)

    elif intent_name == "garantia.reclamacion":
        numero_serie = str(parameters.get("numero_serie", "")).strip()
        parts = [p for p in [tipo_producto, "garantía reclamación número serie proceso gestión", numero_serie] if p]
        query = " ".join(parts)

    elif intent_name == "comparar.productos":
        producto1 = str(parameters.get("producto1", "")).strip()
        producto2 = str(parameters.get("producto2", "")).strip()
        parts = [p for p in [producto1, producto2, "características especificaciones técnicas comparar"] if p]
        query = " ".join(parts)

    # Si ningún intent coincide o la query quedó vacía, usar el texto original
    if not query.strip():
        query = query_text

    logger.debug("Intent '%s' → query semántica: %r", intent_name, query)
    return query


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------


def retrieve(
    query: str,
    top_k: int | None = None,
) -> list[dict[str, Any]]:
    """
    Busca los chunks más relevantes en ChromaDB usando similitud semántica.

    Convierte la query en un embedding y busca los vectores más cercanos
    en la base de datos. Solo devuelve chunks con similitud >= _RELEVANCE_THRESHOLD
    para evitar pasar contexto irrelevante al LLM.

    Nota sobre distancia vs similitud coseno:
        ChromaDB con hnsw:space=cosine devuelve DISTANCIA (0=idéntico, 2=opuesto).
        Convertimos a similitud: similitud = 1.0 - distancia.

    Args:
        query: Texto de búsqueda en lenguaje natural.
        top_k: Número máximo de chunks a recuperar. Por defecto: settings.rag_top_k (3).

    Returns:
        Lista de dicts con claves:
            - "text": contenido del chunk
            - "metadata": dict con source, page, producto, etc.
            - "similarity": float entre 0.0 y 1.0 (mayor = más relevante)
        Lista vacía si no hay chunks con similitud suficiente.
    """
    if top_k is None:
        top_k = settings.rag_top_k

    model = _get_model()
    collection = _get_collection()

    # Generar embedding de la query (numpy array → list para ChromaDB)
    embedding = model.encode(query, convert_to_numpy=True)
    query_embedding: list[float] = embedding.tolist()

    # Buscar en ChromaDB
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    # ChromaDB devuelve listas de listas (una por cada query enviada)
    documents: list[str] = results["documents"][0]
    metadatas: list[dict] = results["metadatas"][0]
    distances: list[float] = results["distances"][0]

    # Filtrar por umbral de relevancia y construir resultado
    chunks: list[dict[str, Any]] = []
    for text, meta, dist in zip(documents, metadatas, distances):
        similarity = 1.0 - dist  # convertir distancia coseno a similitud
        if similarity >= _RELEVANCE_THRESHOLD:
            chunks.append({"text": text, "metadata": meta, "similarity": similarity})
            logger.debug(
                "Chunk relevante: source=%s page=%s similarity=%.3f",
                meta.get("source", "?"),
                meta.get("page", "?"),
                similarity,
            )
        else:
            logger.debug(
                "Chunk descartado por baja similitud: %.3f < %.3f (source=%s)",
                similarity,
                _RELEVANCE_THRESHOLD,
                meta.get("source", "?"),
            )

    if not chunks:
        logger.warning(
            "No se encontraron chunks relevantes para la query: %r "
            "(threshold=%.2f, candidatos evaluados=%d)",
            query,
            _RELEVANCE_THRESHOLD,
            len(documents),
        )

    return chunks


# ---------------------------------------------------------------------------
# Orquestación principal
# ---------------------------------------------------------------------------


def generate(
    intent_name: str,
    parameters: dict[str, Any],
    query_text: str,
) -> str:
    """
    Pipeline RAG completo: construye query → recupera chunks → genera respuesta.

    Punto de entrada principal para el webhook. Combina _build_query(),
    retrieve() y llm_client.generate_response() en una sola llamada.

    Args:
        intent_name: displayName del intent en minúsculas, ej: "resolver.averia".
        parameters: Parámetros extraídos por Dialogflow.
        query_text: Texto original del usuario (para logs y fallback).

    Returns:
        Respuesta en español lista para enviar a Dialogflow.
        Nunca lanza excepciones — devuelve mensaje de error amigable en su lugar.
    """
    try:
        # 1. Construir query semántica según el intent
        semantic_query = _build_query(intent_name, parameters, query_text)

        # 2. Recuperar chunks relevantes de ChromaDB
        chunks = retrieve(semantic_query)

        logger.info(
            "RAG | intent='%s' | query=%r | chunks_relevantes=%d",
            intent_name,
            semantic_query,
            len(chunks),
        )

        # 3. Generar respuesta con el LLM
        # Si chunks está vacío, llm_client devuelve fallback sin llamar a la API
        # Usamos semantic_query (expandida con sinónimos) en lugar de query_text
        # para que el LLM conecte mejor con el contenido de los chunks

        # Para devoluciones sin contexto RAG, usamos respuesta de política estática
        if not chunks and intent_name == "devolucion.solicitar":
            motivo = str(parameters.get("motivo", "")).strip()
            motivo_text = f" por el motivo '{motivo}'" if motivo else ""
            return (
                f"Para gestionar tu solicitud de devolución{motivo_text}, "
                "debes contactar con nuestro servicio de atención al cliente en los primeros 30 días desde la compra. "
                "Puedes llamarnos al 900 123 456 o enviarnos un correo a soporte@techhome.es. "
                "Ten a mano el ticket de compra y el número de serie del producto."
            )

        effective_query = semantic_query if semantic_query.strip() else query_text
        return llm_client.generate_response(effective_query, chunks)

    except Exception as exc:
        logger.error(
            "Error en pipeline RAG | intent='%s' | error=%s",
            intent_name,
            exc,
            exc_info=True,
        )
        return (
            "Ha ocurrido un error interno procesando tu consulta. "
            "Por favor, contacta con el servicio técnico de TechHome."
        )
