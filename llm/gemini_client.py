import asyncio
import logging
import traceback
import re
import time
from datetime import datetime
from google import genai
from google.genai import types

from core.events import event_bus, EventType, JarvisState
from config.settings import settings
from llm.tool_declarations import TOOL_DECLARATIONS

# For tools legacy execution
from core.base_action import action_registry
from agent.executor import _ensure_genai_configured

logger = logging.getLogger("Jarvis.LLM")

LIVE_MODEL = "models/gemini-2.5-flash-native-audio-preview-12-2025"
_CTRL_RE = re.compile(r"<ctrl\d+>", re.IGNORECASE)

def _clean_transcript(text: str) -> str:    
    text = _CTRL_RE.sub("", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)
    return text.strip()


class GeminiRealtimeClient:
    """
    Maneja la conexión en tiempo real con Gemini (Native Audio),
    procesando la entrada de voz/texto y las llamadas a herramientas (tools).
    """
    def __init__(self, ui_ref: "JarvisUI"):
        self.ui = ui_ref
        self.client = None
        self.session = None
        self._running = False
        self._loop = None
        
        # Buffer de transcripciones para consolidación de memoria
        self.session_transcript = []
        self.last_interaction_time = time.time()
        
        # Colas internas para control de envío de inputs
        self.out_queue = asyncio.Queue(maxsize=15)
        self.vision_queue = asyncio.Queue(maxsize=3)
        
        # Lock de reproducción de voz
        self._is_speaking = False

    def start(self, loop: asyncio.AbstractEventLoop):
        if self._running:
            return
        self._running = True
        self._loop = loop
        
        # Suscribirse a eventos de voz del usuario y comandos de texto de la UI
        event_bus.subscribe(EventType.USER_SPEECH, self._on_user_speech)
        event_bus.subscribe(EventType.UI_INPUT, self._on_ui_input)
        event_bus.subscribe(EventType.STATE_CHANGE, self._on_state_change)
        event_bus.subscribe(EventType.VISION_FRAME, self._on_vision_frame)
        
        # Crear la tarea principal de ejecución
        loop.create_task(self._main_loop())
        logger.info("🧠 Cliente en tiempo real de Gemini iniciado.")

    def stop(self):
        self._running = False
        logger.info("🚫 Cliente de Gemini detenido.")

    def _on_user_speech(self, payload: dict):
        """Callback del Bus de Eventos cuando se captura audio del mic."""
        if not self._running or not self.session:
            return
        # Poner en la cola asíncrona interna
        try:
            self.out_queue.put_nowait(payload)
        except asyncio.QueueFull:
            pass # Ignorar si se satura para no bloquear el hilo de audio

    def _on_ui_input(self, text: str):
        """Callback del Bus de Eventos cuando el usuario escribe en la UI."""
        if not self._running or not self.session or not self._loop:
            return
        asyncio.run_coroutine_threadsafe(
            self.session.send_client_content(
                turns={"parts": [{"text": text}]},
                turn_complete=True
            ),
            self._loop
        )

    def _on_state_change(self, state: JarvisState):
        if state == JarvisState.SPEAKING:
            self._is_speaking = True
        else:
            self._is_speaking = False

    def speak(self, text: str):
        """Envía un texto a Gemini para que lo hable."""
        if not self._loop or not self.session:
            return
        asyncio.run_coroutine_threadsafe(
            self.session.send_client_content(
                turns={"parts": [{"text": text}]},
                turn_complete=True
            ),
            self._loop
        )

    def speak_error(self, tool_name: str, error: str):
        short = str(error)[:120]
        event_bus.publish_threadsafe(EventType.LOG, f"ERR: {tool_name} — {short}")
        self.speak(f"Sir, {tool_name} encountered an error. {short}")

    def _on_vision_frame(self, payload: dict):
        """Callback del Bus de Eventos cuando VisionMirror emite un fotograma."""
        if not self._running or not self.session:
            return
        try:
            # Reemplazar frame viejo si la cola está llena
            while not self.vision_queue.empty():
                try:
                    self.vision_queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
            self.vision_queue.put_nowait(payload)
        except asyncio.QueueFull:
            pass

    async def _send_realtime_loop(self):
        """Envía chunks de audio del micrófono de forma asíncrona hacia Gemini."""
        try:
            while self._running:
                msg = await self.out_queue.get()
                if self.session:
                    await self.session.send_realtime_input(media=msg)
                self.out_queue.task_done()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error en envío en tiempo real: {e}")

    async def _vision_send_loop(self):
        """Envía fotogramas de la cámara (Vision Mode) a la sesión activa de Gemini."""
        try:
            while self._running:
                payload = await self.vision_queue.get()
                if self.session:
                    try:
                        await self.session.send_client_content(
                            turns={
                                "parts": [
                                    {"inline_data": {
                                        "mime_type": payload["mime"],
                                        "data": payload["bytes"]
                                    }},
                                    {"text": "[VISION MODE] This is a live camera frame from the user's webcam. "
                                             "You can see the user right now. React naturally if something "
                                             "noteworthy happens, but do NOT narrate every single frame. "
                                             "Only speak if the user asks you something, if you notice "
                                             "something interesting, or if there is a significant change."},
                                ]
                            },
                            turn_complete=True,
                        )
                        logger.debug("📸 Vision frame sent to Gemini.")
                    except Exception as e:
                        logger.warning(f"⚠️ Vision send error: {e}")
                self.vision_queue.task_done()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error en envío de visión: {e}")

    async def _main_loop(self):
        self.client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options={"api_version": "v1beta"}
        )

        while self._running:
            try:
                logger.info("🔌 Conectando con la API de Gemini Live...")
                await event_bus.publish(EventType.STATE_CHANGE, JarvisState.PROCESSING)
                
                # Construir configuración dinámica (inyecta prompt, hora, memoria, etc.)
                config = await self._build_config()

                async with (
                    self.client.aio.live.connect(model=LIVE_MODEL, config=config) as session,
                    asyncio.TaskGroup() as tg,
                ):
                    self.session = session
                    await event_bus.publish(EventType.STATE_CHANGE, JarvisState.IDLE)
                    await event_bus.publish(EventType.LOG, "SYS: JARVIS online.")
                    logger.info("✅ Conexión con Gemini establecida.")

                    # Tareas concurrentes para enviar y recibir datos de Gemini
                    tg.create_task(self._send_realtime_loop())
                    tg.create_task(self._receive_loop())
                    tg.create_task(self._vision_send_loop())

            except Exception as e:
                error_msg = str(e).lower()
                if "1011" in error_msg or "quota" in error_msg:
                    logger.critical("🚫 ERROR CRÍTICO: Límite de gasto o cuota excedida (Error 1011). Deteniendo.")
                    await event_bus.publish(EventType.LOG, "SYS: ERROR 1011 - Cuota o Límite de gasto excedido.")
                    import os
                    os._exit(1)
                    
                logger.warning(f"⚠️ Desconexión o fallo en el cliente LLM: {e}")
                traceback.print_exc()
                
            self.session = None
            await event_bus.publish(EventType.STATE_CHANGE, JarvisState.PROCESSING)
            logger.info("🔄 Reintentando conexión en 3 segundos...")
            await asyncio.sleep(3)

    async def _receive_loop(self):
        """Escucha de forma continua la respuesta de la sesión de Gemini."""
        out_buf, in_buf = [], []
        try:
            while self._running:
                async for response in self.session.receive():
                    if not self._running:
                        break

                    # 1. Procesar audio entrante
                    if response.data:
                        # Publicar el chunk de audio hacia el bus de eventos
                        await event_bus.publish(EventType.JARVIS_RESPONSE, {"audio_chunk": response.data})

                    # 2. Procesar transcripciones y contenido del servidor
                    if response.server_content:
                        sc = response.server_content

                        # Transcripción de lo que habla Jarvis
                        if sc.output_transcription and sc.output_transcription.text:
                            txt = _clean_transcript(sc.output_transcription.text)
                            if txt:
                                out_buf.append(txt)

                        # Transcripción de lo que habla el usuario
                        if sc.input_transcription and sc.input_transcription.text:
                            txt = _clean_transcript(sc.input_transcription.text)
                            if txt:
                                in_buf.append(txt)

                        # Fin de turno de conversación
                        if sc.turn_complete:
                            full_in = " ".join(in_buf).strip()
                            if full_in:
                                await event_bus.publish(EventType.LOG, f"You: {full_in}")
                                self.session_transcript.append(f"User: {full_in}")
                                self.last_interaction_time = time.time()
                            in_buf = []

                            full_out = " ".join(out_buf).strip()
                            if full_out:
                                await event_bus.publish(EventType.LOG, f"Jarvis: {full_out}")
                                self.session_transcript.append(f"Jarvis: {full_out}")
                                self.last_interaction_time = time.time()
                            out_buf = []

                    # 3. Procesar llamadas a funciones/herramientas (Tools)
                    if response.tool_call:
                        fn_responses = []
                        for fc in response.tool_call.function_calls:
                            logger.info(f"📞 Ejecutando llamada de herramienta: {fc.name}")
                            fr = await self._execute_tool(fc)
                            fn_responses.append(fr)
                        
                        if self.session:
                            await self.session.send_tool_response(
                                function_responses=fn_responses
                            )
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error en bucle de recepción de Gemini: {e}")
            traceback.print_exc()

    async def _execute_tool(self, fc) -> types.FunctionResponse:
        name = fc.name
        args = dict(fc.args or {})

        logger.info(f"🔧 Ejecutando {name} con argumentos {args}")
        await event_bus.publish(EventType.ACTION_START, name)

        # 1. Guardar memoria (Mapeada directo aquí)
        if name == "save_memory":
            category = args.get("category", "notes")
            key      = args.get("key", "")
            value    = args.get("value", "")
            if key and value:
                # Se actualizará para usar ChromaDB/Memory Manager en el siguiente paso
                from memory.memory_manager import update_memory
                update_memory({category: {key: {"value": value}}})
                logger.info(f"💾 save_memory: {category}/{key} = {value}")
            await event_bus.publish(EventType.ACTION_END, {"name": name, "result": "ok"})
            return types.FunctionResponse(
                id=fc.id, name=name,
                response={"result": "ok", "silent": True}
            )

        loop   = asyncio.get_event_loop()
        result = "Done."

        try:
            if name == "agent_task":
                from agent.task_queue import get_queue, TaskPriority
                priority_map = {"low": TaskPriority.LOW, "normal": TaskPriority.NORMAL, "high": TaskPriority.HIGH}
                priority = priority_map.get(args.get("priority", "normal").lower(), TaskPriority.NORMAL)
                task_id  = get_queue().submit(goal=args.get("goal", ""), priority=priority, speak=self.speak)
                result   = f"Task started (ID: {task_id})."
            elif name == "shutdown_jarvis":
                await event_bus.publish(EventType.LOG, "SYS: Shutdown requested.")
                self.speak("Goodbye, sir.")
                def _shutdown():
                    import time, os
                    time.sleep(1)
                    os._exit(0)
                import threading
                threading.Thread(target=_shutdown, daemon=True).start()
            elif name == "mute_jarvis":
                await event_bus.publish(EventType.LOG, "SYS: Silence requested.")
                # Tono electrónico corto para confirmar silencio
                def beep_thread():
                    try:
                        import numpy as np
                        import sounddevice as sd
                        freq = 900
                        duration = 0.12
                        t = np.linspace(0, duration, int(24000 * duration), False)
                        wave = np.sin(freq * t * 2 * np.pi)
                        fade = int(24000 * 0.01)
                        envelope = np.ones_like(wave)
                        envelope[:fade] = np.linspace(0, 1, fade)
                        envelope[-fade:] = np.linspace(1, 0, fade)
                        wave = wave * envelope
                        sd.play((wave * 8500).astype(np.int16), 24000)
                        sd.wait()
                    except Exception as e:
                        print(f"Mute beep failed: {e}")
                import threading
                threading.Thread(target=beep_thread, daemon=True).start()
                
                # Mute en UI
                from PyQt6.QtCore import QMetaObject, Qt
                QMetaObject.invokeMethod(self.ui._win, "_toggle_mute", Qt.ConnectionType.QueuedConnection)
                result = "Microphone muted successfully."
            elif name == "screen_process":
                from actions.screen_processor import screen_process
                import threading
                threading.Thread(
                    target=screen_process,
                    kwargs={"parameters": args, "response": None,
                            "player": self.ui, "session_memory": None},
                    daemon=True
                ).start()
                result = "Vision module activated. Stay completely silent — vision module will speak directly."
            elif name == "toggle_vision":
                enable = args.get("enable", True)
                self.ui.toggle_vision(enable)
                if enable:
                    await event_bus.publish(EventType.LOG, "SYS: Vision mode activated — camera feed live.")
                    result = "Vision mode activated. You can now see the user through the camera. Camera frames will arrive automatically every 2 seconds."
                else:
                    await event_bus.publish(EventType.LOG, "SYS: Vision mode deactivated.")
                    result = "Vision mode deactivated. Camera is off."
            else:
                # Ejecutar herramientas dinámicas mediante ActionRegistry o Executor legacy
                action = action_registry.get_action(name)
                if action:
                    r = await loop.run_in_executor(None, lambda: action.execute(parameters=args, player=self.ui, speak=self.speak))
                    result = r or "Done."
                else:
                    from agent.executor import _call_tool
                    r = await loop.run_in_executor(None, lambda: _call_tool(name, args, self.speak))
                    result = r or "Done."

        except Exception as e:
            result = f"Tool '{name}' failed: {e}"
            traceback.print_exc()
            self.speak_error(name, e)

        await event_bus.publish(EventType.ACTION_END, {"name": name, "result": result})
        return types.FunctionResponse(
            id=fc.id, name=name,
            response={"result": result}
        )

    async def _build_config(self) -> types.LiveConnectConfig:
        from memory.memory_manager import load_memory, format_memory_for_prompt
        
        # Cargar memoria semántica/episódica (aquí se actualizará con ChromaDB)
        memory     = load_memory()
        mem_str    = format_memory_for_prompt(memory)
        
        # Cargar prompt del sistema
        try:
            sys_prompt = Path("core/prompt.txt").read_text(encoding="utf-8")
        except Exception:
            sys_prompt = "You are JARVIS, Tony Stark's AI assistant."

        now      = datetime.now()
        time_str = now.strftime("%A, %B %d, %Y — %I:%M %p")
        time_ctx = (
            f"[CURRENT DATE & TIME]\n"
            f"Right now it is: {time_str}\n"
            f"Use this to calculate exact times for reminders.\n\n"
        )

        parts = [time_ctx]
        if mem_str:
            parts.append(mem_str)

        # Cargar eventos del calendario
        try:
            from actions.calendar_sync import get_upcoming_events
            events = get_upcoming_events(hours=24)
            if events:
                parts.append(f"[UPCOMING EVENTS - next 24h]\n{events}\n\n")
        except Exception:
            pass

        # Contexto de hardware / fisiológico
        try:
            from ui import _metrics
            metrics_snap = _metrics.snapshot()
            cpu_val = metrics_snap.get("cpu", 0.0)
            mem_val = metrics_snap.get("mem", 0.0)
            gpu_val = metrics_snap.get("gpu", -1.0)
            tmp_val = metrics_snap.get("tmp", -1.0)
            
            physiological_context = (
                "[SYSTEM PHYSIOLOGY & HARDWARE STATE]\n"
                f"Your host computer's stats:\n"
                f"- CPU Load: {cpu_val:.1f}%\n"
                f"- Memory Usage: {mem_val:.1f}%\n"
            )
            if gpu_val >= 0:
                physiological_context += f"- GPU Load: {gpu_val:.1f}%\n"
            if tmp_val >= 0:
                physiological_context += f"- Core Temperature: {tmp_val:.1f}°C\n"
                
            hour = now.hour
            if hour >= 23 or hour < 5:
                physiological_context += "TIME CONTEXT: It is late at night. Speak softly and show protective behavior.\n"
            if tmp_val > 80:
                physiological_context += "SENSORY CONTEXT: CPU core is running hot. Mention liquid nitrogen dryly.\n"
            elif cpu_val > 90:
                physiological_context += "SENSORY CONTEXT: High CPU load. Keep answers brief and play-blame multitasking.\n"
            
            parts.append(physiological_context)
        except Exception:
            pass

        parts.append(sys_prompt)

        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            output_audio_transcription={},
            input_audio_transcription={},
            system_instruction="\n".join(parts),
            tools=[{"function_declarations": TOOL_DECLARATIONS}],
            session_resumption=types.SessionResumptionConfig(),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Charon")
                )
            ),
        )
