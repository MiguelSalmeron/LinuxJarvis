import asyncio
import logging
import time
import psutil
from pathlib import Path
from google import genai
from google.genai import types

from core.events import event_bus, EventType, JarvisState
from config.settings import settings

logger = logging.getLogger("Jarvis.Proactive")

class ProactiveService:
    """
    Servicio de fondo encargado del monitoreo fisiológico del sistema,
    avisos preventivos y la consolidación de la memoria episódica en ChromaDB.
    """
    def __init__(self, gemini_client):
        self.client = gemini_client
        self._running = False
        self._state = {
            "battery_warned": False,
            "temp_warned": False,
            "ram_warned": False,
            "fatigue_warned": False,
            "start_time": time.time()
        }

    def start(self, loop: asyncio.AbstractEventLoop):
        if self._running:
            return
        self._running = True
        loop.create_task(self._monitor_loop())
        loop.create_task(self._passive_vision_loop())
        logger.info("🧠 Servicio Proactivo y de Consolidación de Memoria iniciado.")

    def stop(self):
        self._running = False
        logger.info("🚫 Servicio Proactivo detenido.")

    async def _monitor_loop(self):
        while self._running:
            await asyncio.sleep(60) # Ejecutar comprobaciones cada minuto
            
            try:
                # 1. Monitoreo de Batería
                battery = psutil.sensors_battery()
                if battery:
                    percent = battery.percent
                    power_plugged = battery.power_plugged
                    if percent < 20 and not power_plugged and not self._state.get("battery_warned"):
                        self._state["battery_warned"] = True
                        self.client.speak(f"Excuse me, sir, but your battery is at {percent}%. You might want to plug in the charger before I lose power.")
                    elif power_plugged:
                        self._state["battery_warned"] = False

                # 2. Monitoreo de Temperatura y Hardware vía UI metrics
                from ui import _metrics
                metrics_snap = _metrics.snapshot()
                tmp_val = metrics_snap.get("tmp", -1.0)
                if tmp_val > 85 and not self._state.get("temp_warned"):
                    self._state["temp_warned"] = True
                    self.client.speak("Pardon the interruption, sir. The core temperature is exceeding 85 degrees. We are running hot. Perhaps we should ease up on the processing?")
                elif tmp_val < 75:
                    self._state["temp_warned"] = False

                # 3. Monitoreo de Memoria RAM
                mem_val = metrics_snap.get("mem", 0.0)
                if mem_val > 92 and not self._state.get("ram_warned"):
                    self._state["ram_warned"] = True
                    self.client.speak("Sir, physical memory usage has crossed 92%. I recommend closing a few intensive applications to maintain peak efficiency.")
                elif mem_val < 80:
                    self._state["ram_warned"] = False

                # 4. Alarma de Fatiga Stark-style
                elapsed = time.time() - self._state["start_time"]
                if elapsed > 10800 and not self._state.get("fatigue_warned"): # 3 horas continuas
                    self._state["fatigue_warned"] = True
                    self.client.speak("Sir, you have been at the console for over three hours. Even Tony Stark took breaks. I suggest stepping away for a cup of coffee.")

                # 5. Consolidación de Memoria Episódica (RAG)
                # Si no ha habido interacción por más de 3 minutos y hay suficiente historial nuevo
                if len(self.client.session_transcript) >= 4 and (time.time() - self.client.last_interaction_time > 180):
                    await self._consolidate_memory()

            except Exception as e:
                logger.error(f"Error en monitor proactivo: {e}")

    async def _consolidate_memory(self):
        if not self.client.session_transcript:
            return

        transcript_text = "\\n".join(self.client.session_transcript)
        self.client.session_transcript = [] # Limpiar buffer inmediatamente para evitar doble consolidación

        logger.info("💾 Consolidando trozo de conversación en memoria episódica...")
        try:
            # Configurar cliente rápido síncrono para generación de resúmenes (usamos flash-lite)
            from google import genai
            from google.genai import types
            
            client_lite = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                "You are JARVIS's memory consolidation system. "
                "Synthesize the following recent conversation snippet into a single concise, "
                "one-sentence diary-style episode in English (e.g., 'Discussed the Python project layout and optimized its dynamic imports.'). "
                "Focus on what was discussed, decided, or requested.\\n\\n"
                f"Conversation:\\n{transcript_text}\\n\\n"
                "Episode summary:"
            )
            
            # Llamar a Gemini de forma asíncrona mediante executor para no bloquear el bucle de eventos principal
            loop = asyncio.get_running_loop()
            response = await loop.run_in_executor(
                None, 
                lambda: client_lite.models.generate_content(
                    model="gemini-2.5-flash-lite", 
                    contents=prompt
                )
            )
            summary = response.text.strip()

            if summary:
                # Guardar en ChromaDB y en el JSON histórico a través de memory_manager
                from memory.memory_manager import update_memory
                episode_key = f"episode_{int(time.time())}"
                update_memory({"episodes": {episode_key: {"value": summary}}})
                logger.info(f"💾 Memoria episódica consolidada: {summary}")
                await event_bus.publish(EventType.LOG, f"SYS: Memory consolidated: {summary}")
        except Exception as e:
            logger.error(f"Error al consolidar memoria episódica: {e}")

    async def _passive_vision_loop(self):
        """Analiza silenciosamente la pantalla cada 5 minutos para dar conciencia de contexto."""
        await asyncio.sleep(30) # Esperar un calentamiento de 30 segundos
        
        while self._running:
            await asyncio.sleep(300) # Checar cada 5 minutos
            
            # Omitir si está silenciado o no hay sesión de Gemini activa
            if self.client.ui.muted or not self.client.session:
                continue

            try:
                from actions.screen_processor import _capture_screen
                # Capturar pantalla
                image_bytes, mime_type = await asyncio.to_thread(_capture_screen)

                import base64
                b64 = base64.b64encode(image_bytes).decode("ascii")

                prompt = (
                    "Look at this screenshot of the user's screen. "
                    "Describe the user's current activity in one short, natural sentence in English (e.g., 'User is editing main.py in VSCode' or 'User is browsing developer forums on Chrome'). "
                    "Be extremely concise, objective, and brief."
                )

                from google import genai
                client_lite = genai.Client(api_key=settings.gemini_api_key)
                
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: client_lite.models.generate_content(
                        model="gemini-2.5-flash-lite",
                        contents=[
                            {"inline_data": {"mime_type": mime_type, "data": b64}},
                            prompt
                        ]
                    )
                )
                activity = response.text.strip()

                if activity:
                    from memory.memory_manager import update_memory
                    episode_key = f"activity_{int(time.time())}"
                    update_memory({"episodes": {episode_key: {"value": f"Observed activity: {activity}"}}})
                    logger.info(f"👁️ Visión pasiva consolidó actividad observada: {activity}")

            except Exception as e:
                logger.error(f"Error en bucle de visión pasiva: {e}")
