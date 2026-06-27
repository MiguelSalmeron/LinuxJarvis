import argparse
import asyncio
import logging
import sys
import threading
import socket
from pathlib import Path

from ui import JarvisUI
from core.events import event_bus, EventType, JarvisState
from audio.engine import AudioInputManager, AudioOutputManager
from llm.gemini_client import GeminiRealtimeClient
from core.proactive import ProactiveService

# Configurar el sistema de logging global de Jarvis M3
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("Jarvis.Main")

_CMD_ARGS = argparse.Namespace(hidden=False)

def _parse_args():
    global _CMD_ARGS
    p = argparse.ArgumentParser(description="J.A.R.V.I.S — MARK XL (M3)")
    p.add_argument("--hidden", "-H", action="store_true",
                   help="Start hidden in system tray (background daemon mode)")
    _CMD_ARGS, _ = p.parse_known_args()

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent

async def async_main(ui: JarvisUI):
    loop = asyncio.get_running_loop()
    event_bus.set_loop(loop)

    # 1. Instanciación de componentes modulares y desacoplados
    logger.info("Iniciando módulos de Jarvis M3...")
    audio_in = AudioInputManager()
    audio_out = AudioOutputManager()
    llm_client = GeminiRealtimeClient(ui)
    proactive = ProactiveService(llm_client)

    # 2. Suscripción y enrutamiento de eventos mediante el Bus de Eventos
    # Cambiar el estado visual de la UI cuando el estado interno cambia
    event_bus.subscribe(EventType.STATE_CHANGE, lambda state: ui.set_state(state.value))
    
    # Escribir registros en la UI
    event_bus.subscribe(EventType.LOG, lambda text: ui.write_log(text))
    
    # Notificar inicio y fin de ejecución de herramientas
    event_bus.subscribe(EventType.ACTION_START, lambda name: ui.write_log(f"SYS: Running tool '{name}'..."))
    event_bus.subscribe(EventType.ACTION_END, lambda data: ui.write_log(f"SYS: Tool '{data['name']}' returned context."))

    # Vincular entrada de texto desde la caja de texto de la UI al cliente LLM
    ui.on_text_command = lambda text: event_bus.publish_threadsafe(EventType.UI_INPUT, text)

    # 3. Arranque de los servicios modulares
    logger.info("Activando servicios...")
    audio_in.start(loop)
    audio_out.start(loop)
    llm_client.start(loop)
    proactive.start(loop)

    # Mantener el bucle asíncrono corriendo
    try:
        while True:
            await asyncio.sleep(1)
    except asyncio.CancelledError:
        logger.info("Deteniendo servicios de Jarvis...")
    finally:
        audio_in.stop()
        audio_out.stop()
        llm_client.stop()
        proactive.stop()

def main():
    _parse_args()

    # Bloqueo de instancia única mediante socket local (original de JARVIS M3)
    try:
        global _lock_socket
        _lock_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        _lock_socket.bind(("127.0.0.1", 47321))
    except socket.error:
        print("[JARVIS] Jarvis is already running. Exiting.")
        sys.exit(0)

    # Inicializar interfaz gráfica Tkinter/PyQt
    ui = JarvisUI("face.png", start_hidden=_CMD_ARGS.hidden)

    # Correr el bucle asíncrono en un hilo secundario para no bloquear el loop de la UI de Tkinter
    def runner():
        ui.wait_for_api_key()
        try:
            asyncio.run(async_main(ui))
        except KeyboardInterrupt:
            print("\n🔴 Deteniendo Jarvis...")

    threading.Thread(target=runner, daemon=True).start()
    
    # Arrancar el mainloop de la UI en el hilo principal
    ui.root.mainloop()

if __name__ == "__main__":
    main()
