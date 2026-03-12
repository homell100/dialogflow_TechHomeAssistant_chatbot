# TechHome Assistant

Chatbot de soporte técnico para electrodomésticos del hogar. Funciona por Telegram, acepta mensajes de texto y de voz, y responde usando los manuales y fichas técnicas que le cargues.

La arquitectura es la siguiente: el usuario escribe o habla en Telegram → el bot convierte la voz a texto (Whisper) → Dialogflow interpreta la intención → el webhook busca en los manuales (RAG con ChromaDB) → el LLM genera la respuesta → el bot la envía como texto.

---

## Requisitos previos

Antes de empezar necesitas tener instalado:

- **Python 3.10 o superior**
- **Tesseract OCR** — para extraer texto de PDFs escaneados
  - Windows: descárgalo desde [github.com/UB-Mannheim/tesseract](https://github.com/UB-Mannheim/tesseract/wiki) e instálalo. Añade la carpeta de instalación al PATH del sistema.
  - Linux: `sudo apt install tesseract-ocr`
  - Mac: `brew install tesseract`
  - Verifica que funciona: `tesseract --version`
- **ffmpeg** — necesario para que Whisper decodifique los audios de voz
  - Windows: descárgalo desde [ffmpeg.org](https://ffmpeg.org/download.html) y añádelo al PATH
  - Linux: `sudo apt install ffmpeg`
  - Mac: `brew install ffmpeg`
  - Verifica: `ffmpeg -version`

Y vas a necesitar cuentas en estos servicios (todos gratuitos o con plan gratuito):

| Servicio | Para qué | Dónde registrarse |
|---|---|---|
| OpenAI | LLM (GPT-4o Mini) y STT (Whisper) | [platform.openai.com](https://platform.openai.com) |
| Telegram | Bot de mensajería | Habla con [@BotFather](https://t.me/BotFather) en Telegram |
| Google Cloud | Dialogflow ES para entender las preguntas | [console.cloud.google.com](https://console.cloud.google.com) |
| ngrok | Exponer el webhook a internet durante desarrollo | [ngrok.com](https://ngrok.com) |

---

## Instalación

Clona el repositorio y crea un entorno virtual:

```bash
git clone <url-del-repo>
cd techhome-assistant

python -m venv venv
source venv/bin/activate        # Linux/Mac
venv\Scripts\activate           # Windows

pip install -r requirements.txt
```

La primera vez que arranques el sistema, `sentence-transformers` descargará el modelo `all-MiniLM-L6-v2` (~80 MB). Es normal que tarde un momento.

---

## Configuración

### 1. Variables de entorno

Copia el archivo de ejemplo y rellena tus claves:

```bash
cp .env.example .env
```

Abre `.env` y configura lo siguiente:

```env
# OpenAI — obtén tu clave en platform.openai.com
OPENAI_API_KEY=sk-...

# Telegram — el token que te da @BotFather al crear el bot
TELEGRAM_BOT_TOKEN=123456789:AAF...

# Dialogflow ES
GOOGLE_APPLICATION_CREDENTIALS=./credentials.json
DIALOGFLOW_PROJECT_ID=nombre-de-tu-proyecto-en-gcloud
DIALOGFLOW_LANGUAGE_CODE=es

# Rutas (opcional — estos son los valores por defecto)
DOCUMENTS_PATH=./documentos
CHROMADB_PATH=./chromadb_storage
```

### 2. Credenciales de Google Cloud

1. En la [consola de Google Cloud](https://console.cloud.google.com), crea un proyecto o selecciona uno existente
2. Activa la API **Dialogflow ES**
3. Crea una cuenta de servicio con el rol `Dialogflow API Client`
4. Descarga el JSON de credenciales y guárdalo como `credentials.json` en la raíz del proyecto

> `credentials.json` está en el `.gitignore` para que nunca se suba accidentalmente al repositorio.

### 3. Importar el agente de Dialogflow

El agente ya está preconfigurado con todos los intents y entidades necesarios. Solo hay que importarlo:

1. Ve a [dialogflow.cloud.google.com](https://dialogflow.cloud.google.com)
2. Selecciona tu proyecto
3. Abre la rueda de ajustes del agente → **Export and Import** → **Restore from zip**
4. Sube el archivo `TechHomeAsistente.zip` que está en la raíz del repositorio

### 4. Añadir documentos

La carpeta `documentos/` ya incluye un conjunto de PDFs de ejemplo (manuales de lavadora, lavavajillas, nevera, políticas de garantía y devoluciones). Puedes añadir los tuyos propios: el sistema detecta automáticamente si un PDF tiene texto nativo o está escaneado y aplica OCR según haga falta.

---

## Uso paso a paso

### Paso 1 — Indexar los documentos

Este script lee los PDFs de `documentos/`, los divide en fragmentos y los guarda en ChromaDB. Solo hay que ejecutarlo una vez, o cada vez que añadas documentos nuevos.

```bash
python -m backend.ingesta
```

Al terminar verás cuántos chunks se han indexado. La carpeta `chromadb_storage/` se crea automáticamente.

### Paso 2 — Arrancar el servidor webhook

```bash
uvicorn backend.webhook:app --host 0.0.0.0 --port 8000
```

Para que Dialogflow pueda llamarlo, el servidor necesita ser accesible desde internet. En desarrollo usa ngrok:

```bash
ngrok http 8000
```

ngrok te dará una URL pública del tipo `https://xxxx.ngrok.io`. Cópiala y configúrala en Dialogflow:

1. En la consola de Dialogflow → **Fulfillment**
2. Activa **Webhook** y pega la URL con `/webhook` al final: `https://xxxx.ngrok.io/webhook`
3. Guarda

Puedes verificar que el servidor responde correctamente:

```bash
curl http://localhost:8000/health
```

### Paso 3 — Arrancar el bot de Telegram

```bash
python -m telegram_bot.bot
```

Busca tu bot en Telegram y envía `/start`. A partir de ahí puedes enviar mensajes de texto o notas de voz y el bot responderá.

---

## Modelos utilizados

| Componente | Modelo por defecto | Cómo cambiarlo |
|---|---|---|
| LLM (generación de respuestas) | `gpt-4o-mini` (OpenAI) | Edita `backend/llm_client.py`, variable `model` en `client.chat.completions.create()` |
| Embeddings (búsqueda semántica) | `all-MiniLM-L6-v2` (sentence-transformers) | Variable `EMBEDDING_MODEL` en `.env` — **importante**: si lo cambias, vuelve a ejecutar `ingesta.py` |
| STT (voz a texto) | `base` de Whisper (OpenAI) | Edita `telegram_bot/voice_handler.py`, función `transcribe_audio()` |

**Nota sobre los embeddings**: el modelo de embeddings debe ser el mismo en la ingesta y en las consultas. Si cambias `EMBEDDING_MODEL`, borra la carpeta `chromadb_storage/` y vuelve a indexar.

---

## Añadir más documentos

1. Copia los PDFs a la carpeta `documentos/`
2. Vuelve a ejecutar la ingesta:
   ```bash
   python -m backend.ingesta
   ```
   El script detecta automáticamente si ya había documentos indexados y no duplica los que ya están.

---

## Solución de problemas habituales

**`TesseractNotFoundError`** — Tesseract no está instalado o no está en el PATH. En Windows, instálalo desde el instalador oficial y añade la ruta de instalación (ej. `C:\Program Files\Tesseract-OCR`) a las variables de entorno del sistema.

**`google.auth.exceptions.DefaultCredentialsError`** — El archivo `credentials.json` no existe o la variable `GOOGLE_APPLICATION_CREDENTIALS` del `.env` no apunta a él correctamente. Verifica que la ruta es relativa a la raíz del proyecto.

**Dialogflow devuelve la respuesta estática en lugar de la del webhook** — Comprueba que el fulfillment está activado en los intents que deben usar RAG, y que ngrok sigue corriendo. La URL de ngrok cambia cada vez que se reinicia en el plan gratuito, así que hay que actualizarla en Dialogflow.

**El bot no responde a mensajes de voz** — Verifica que `ffmpeg` está instalado y accesible desde el PATH (`ffmpeg -version`). Whisper lo necesita para decodificar el audio.
