import asyncio
import logging
import sounddevice as sd
from typing import Optional, Any
from core.events import event_bus, EventType, JarvisState

logger = logging.getLogger("Jarvis.Audio")

SEND_SAMPLE_RATE = 16000
RECEIVE_SAMPLE_RATE = 24000
CHANNELS = 1
CHUNK_SIZE = 1024

class AudioInputManager:
    """
    Maneja la captura de audio del micrófono utilizando sounddevice.
    Publica eventos USER_SPEECH con los bytes capturados.
    """
    def __init__(self):
        self.stream: Optional[sd.InputStream] = None
        self._running = False
        self._is_speaking = False
        self._muted = False
        self._loop = None

    def start(self, loop: asyncio.AbstractEventLoop):
        if self._running:
            return
        self._running = True
        self._loop = loop
        
        # Suscribirse a cambios de estado para saber si Jarvis está hablando o si está silenciado
        event_bus.subscribe(EventType.STATE_CHANGE, self._on_state_change)
        
        # Hilo/tarea para ejecutar el loop del stream
        self._task = asyncio.run_coroutine_threadsafe(self._run_stream(), loop)
        logger.info("🎙️ Motor de entrada de audio iniciado.")

    def stop(self):
        self._running = False
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                logger.error(f"Error al detener stream de entrada: {e}")
        logger.info("🚫 Motor de entrada de audio detenido.")

    def set_muted(self, muted: bool):
        self._muted = muted
        logger.info(f"🎙️ Micrófono {'silenciado' if muted else 'activado'}")

    def _on_state_change(self, state: JarvisState):
        if state == JarvisState.SPEAKING:
            self._is_speaking = True
        else:
            self._is_speaking = False

    async def _run_stream(self):
        def callback(indata, frames, time_info, status):
            if status:
                logger.warning(f"Status de audio: {status}")
            if not self._is_speaking and not self._muted and self._running:
                data = indata.tobytes()
                # Publicar evento de forma segura hacia el hilo del event loop
                event_bus.publish_threadsafe(
                    EventType.USER_SPEECH, 
                    {"data": data, "mime_type": "audio/pcm"}
                )

        try:
            self.stream = sd.InputStream(
                samplerate=SEND_SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=CHUNK_SIZE,
                callback=callback,
            )
            self.stream.start()
            while self._running:
                await asyncio.sleep(0.1)
        except Exception as e:
            logger.error(f"Error en InputStream de audio: {e}")
            self._running = False


class AudioOutputManager:
    """
    Maneja la reproducción de audio utilizando sounddevice RawOutputStream.
    Mantiene una cola asíncrona interna para reproducir los chunks secuencialmente.
    """
    def __init__(self):
        self.stream: Optional[sd.RawOutputStream] = None
        self.queue = asyncio.Queue()
        self._running = False
        self._play_task: Optional[asyncio.Task] = None
        self._speaking_state = False

    def start(self, loop: asyncio.AbstractEventLoop):
        if self._running:
            return
        self._running = True
        
        # Suscribirse a respuestas de audio de Jarvis
        event_bus.subscribe(EventType.JARVIS_RESPONSE, self._on_jarvis_response)
        
        # Iniciar la tarea de reproducción en el loop asíncrono
        self._play_task = loop.create_task(self._play_loop())
        logger.info("🔊 Motor de salida de audio iniciado.")

    def stop(self):
        self._running = False
        if self._play_task:
            self._play_task.cancel()
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                logger.error(f"Error al detener stream de salida: {e}")
        logger.info("🚫 Motor de salida de audio detenido.")

    def _on_jarvis_response(self, data: Any):
        # Si recibimos un chunk de audio directo de la sesión
        if isinstance(data, dict) and "audio_chunk" in data:
            self.queue.put_nowait(data["audio_chunk"])

    async def _play_loop(self):
        self.stream = sd.RawOutputStream(
            samplerate=RECEIVE_SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            blocksize=CHUNK_SIZE,
        )
        self.stream.start()

        consecutive_timeouts = 0
        try:
            while self._running:
                try:
                    # Esperar por un chunk de audio con timeout corto para manejar fin de turno
                    chunk = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                    consecutive_timeouts = 0
                    
                    if not self._speaking_state:
                        self._speaking_state = True
                        await event_bus.publish(EventType.STATE_CHANGE, JarvisState.SPEAKING)
                    
                    # Escribir al stream en un hilo secundario para no bloquear el event loop
                    await asyncio.to_thread(self.stream.write, chunk)
                    self.queue.task_done()
                    
                except asyncio.TimeoutError:
                    consecutive_timeouts += 1
                    # Si no hay más chunks y estábamos hablando, regresamos al estado IDLE
                    if self._speaking_state and self.queue.empty() and consecutive_timeouts > 2:
                        self._speaking_state = False
                        await event_bus.publish(EventType.STATE_CHANGE, JarvisState.IDLE)
                        
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"Error en RawOutputStream de audio: {e}")
        finally:
            if self._speaking_state:
                self._speaking_state = False
                await event_bus.publish(EventType.STATE_CHANGE, JarvisState.IDLE)
            if self.stream:
                self.stream.stop()
                self.stream.close()
