"""
start.py - Lanzador de TechHome Assistant (webhook + ngrok + bot en paralelo).

Arranca ambos servicios y un túnel ngrok en subprocesos independientes y
gestiona su ciclo de vida desde un único terminal. Ctrl+C detiene todo limpiamente.

Uso:
    python start.py

Requisitos:
    - ngrok instalado y disponible en el PATH (https://ngrok.com/download)
    - Opcionalmente, NGROK_AUTHTOKEN en el entorno o en el archivo .env
"""

from __future__ import annotations

import atexit
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    """Carga variables de entorno desde un archivo .env (sin dependencias externas)."""
    if not path.exists():
        return
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


# Cargar .env antes de cualquier otra operación
_load_dotenv(Path(__file__).parent / ".env")

# Puerto en el que escucha el webhook de FastAPI
WEBHOOK_PORT: int = 8001
# URL de la API local de ngrok para obtener los túneles activos
NGROK_API_URL: str = "http://localhost:4040/api/tunnels"


def _print(msg: str) -> None:
    print(f"[launcher] {msg}", flush=True)


def _get_ngrok_public_url(retries: int = 10, delay: float = 1.5) -> str | None:
    """Consulta la API local de ngrok y devuelve la URL HTTPS pública, o None si falla."""
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(NGROK_API_URL, timeout=3) as resp:
                data = json.loads(resp.read())
            for tunnel in data.get("tunnels", []):
                if tunnel.get("proto") == "https":
                    return tunnel["public_url"]
        except (urllib.error.URLError, json.JSONDecodeError, KeyError):
            pass
        _print(f"   ngrok aún no listo, reintentando ({attempt}/{retries})...")
        time.sleep(delay)
    return None


def main() -> None:
    procs: list[subprocess.Popen] = []
    proc_names: list[str] = []

    _shutting_down = False

    def shutdown(sig: int, frame: object) -> None:
        nonlocal _shutting_down
        if _shutting_down:
            return
        _shutting_down = True
        _print("Señal de parada recibida. Cerrando servicios...")
        for p in procs:
            if p.poll() is None:
                p.terminate()

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    # Garantiza limpieza aunque el proceso muera por otras causas
    atexit.register(shutdown, 0, None)

    # Inyectar ffmpeg en el PATH para que Whisper pueda encontrarlo
    _ffmpeg_bin = r"C:\Users\Usuario\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin"
    if _ffmpeg_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = _ffmpeg_bin + os.pathsep + os.environ.get("PATH", "")
        _print(f"ffmpeg añadido al PATH: {_ffmpeg_bin}")

    _print("Iniciando TechHome Assistant...")

    # -- 1. Arrancar webhook FastAPI --
    _print(">> Arrancando webhook (backend.webhook)...")
    webhook_proc = subprocess.Popen(
        [sys.executable, "-m", "backend.webhook"],
        stdout=sys.stdout,
        stderr=sys.stderr,
    )
    procs.append(webhook_proc)
    proc_names.append("webhook")

    # Pequeña pausa para que el webhook esté listo antes de lanzar ngrok
    time.sleep(2)

    # -- 2. Arrancar tunel ngrok --
    _print(f">> Arrancando ngrok (tunel HTTP -> puerto {WEBHOOK_PORT})...")

    # Si hay un authtoken disponible, pasarlo como variable de entorno
    ngrok_env = os.environ.copy()
    ngrok_token = ngrok_env.get("NGROK_AUTHTOKEN", "")
    if ngrok_token:
        _print("   NGROK_AUTHTOKEN detectado, se usará autenticación.")

    ngrok_proc = subprocess.Popen(
        ["ngrok", "http", str(WEBHOOK_PORT)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=ngrok_env,
    )
    procs.append(ngrok_proc)
    proc_names.append("ngrok")

    # Esperar a que ngrok exponga la URL pública
    public_url = _get_ngrok_public_url()
    if public_url:
        webhook_url = f"{public_url}/webhook"
        _print("=" * 60)
        _print(f"  NGROK URL PÚBLICA  : {public_url}")
        _print(f"  WEBHOOK DIALOGFLOW : {webhook_url}")
        _print("  -> Copia la URL del webhook en Dialogflow ES > Fulfillment")
        _print("=" * 60)
    else:
        _print("[!] No se pudo obtener la URL pública de ngrok.")
        _print("    Comprueba que ngrok está instalado y en el PATH.")
        _print(f"    También puedes consultarla manualmente en: {NGROK_API_URL}")

    # -- 3. Arrancar bot de Telegram --
    _print(">> Arrancando bot de Telegram (telegram_bot.bot)...")
    bot_proc = subprocess.Popen(
        [sys.executable, "-m", "telegram_bot.bot"],
        stdout=sys.stdout,
        stderr=sys.stderr,
    )
    procs.append(bot_proc)
    proc_names.append("bot")

    _print("Todos los servicios en ejecución. Presiona Ctrl+C para detener.")

    # Procesos cuya muerte no es fatal (ya reportados o ignorables)
    reported_dead: set[int] = set()

    # Esperar a que alguno termine (o a la señal de parada)
    try:
        while True:
            # Comprobar si algún proceso terminó inesperadamente
            for proc, name in zip(procs, proc_names):
                pid = proc.pid
                if pid in reported_dead:
                    continue
                ret = proc.poll()
                if ret is not None and not _shutting_down:
                    if name == "ngrok":
                        # ngrok puede terminar sin afectar al resto de servicios
                        _print(f"[!] ngrok termino con codigo {ret}. Webhook y bot siguen activos.")
                        _print(f"    Puedes consultar la URL manualmente en: {NGROK_API_URL}")
                        reported_dead.add(pid)
                    else:
                        _print(f"[!] El servicio '{name}' termino con codigo {ret}. Cerrando el resto...")
                        shutdown(0, None)
                    break
            time.sleep(1)
    except SystemExit:
        pass

    # Esperar cierre limpio (máx. 5s por proceso)
    for proc, name in zip(procs, proc_names):
        try:
            proc.wait(timeout=5)
            _print(f"[ok] '{name}' detenido.")
        except subprocess.TimeoutExpired:
            _print(f"[!!] '{name}' no respondió, forzando cierre.")
            proc.kill()

    _print("TechHome Assistant detenido.")


if __name__ == "__main__":
    main()
