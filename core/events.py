import asyncio
import logging
from typing import Any, Callable, Dict, Set, Union
from enum import Enum

logger = logging.getLogger("Jarvis.Events")

class JarvisState(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    DISABLED = "disabled"

class EventType(Enum):
    USER_SPEECH = "user_speech"          # El usuario habló, contiene texto o datos de audio
    JARVIS_RESPONSE = "jarvis_response"  # Respuesta de Jarvis (texto)
    CLAP_DETECTED = "clap_detected"      # Aplausos detectados
    STATE_CHANGE = "state_change"        # Cambio de estado de Jarvis (JarvisState)
    LOG = "log"                          # Logs para mostrar en la interfaz
    UI_INPUT = "ui_input"                # Entrada de texto desde la interfaz
    ACTION_START = "action_start"        # Inicio de ejecución de una herramienta (nombre de la herramienta)
    ACTION_END = "action_end"            # Fin de ejecución de una herramienta (resultado)
    WAKE_UP = "wake_up"                  # Despertar asistente
    SHUTDOWN = "shutdown"                # Apagar asistente
    VISION_FRAME = "vision_frame"        # Fotograma de cámara (bytes, mime_type)
    VISION_TOGGLE = "vision_toggle"      # Encender/apagar modo visión (bool)

class EventBus:
    """
    Un Bus de Eventos asíncrono y seguro para hilos (thread-safe).
    Permite la comunicación desacoplada entre la UI, el Motor de Audio,
    el Motor LLM y los Agentes.
    """
    def __init__(self, loop: asyncio.AbstractEventLoop = None):
        self._loop = loop
        self._listeners: Dict[EventType, Set[Union[Callable, Callable]]] = {}

    def set_loop(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop

    def subscribe(self, event_type: EventType, callback: Callable):
        """Suscribe una función callback (síncrona o asíncrona) a un tipo de evento."""
        if event_type not in self._listeners:
            self._listeners[event_type] = set()
        self._listeners[event_type].add(callback)
        logger.debug(f"Suscrito a {event_type.name}: {callback.__name__ if hasattr(callback, '__name__') else str(callback)}")

    def unsubscribe(self, event_type: EventType, callback: Callable):
        """Desprende una suscripción."""
        if event_type in self._listeners and callback in self._listeners[event_type]:
            self._listeners[event_type].remove(callback)
            logger.debug(f"Desuscrito de {event_type.name}: {callback.__name__ if hasattr(callback, '__name__') else str(callback)}")

    async def publish(self, event_type: EventType, data: Any = None):
        """Publica un evento para todos los suscriptores en el bucle de eventos actual."""
        if event_type not in self._listeners:
            return
        
        callbacks = list(self._listeners[event_type])
        for callback in callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    # Ejecutar corrutina
                    asyncio.create_task(callback(data))
                else:
                    # Ejecutar función síncrona
                    if self._loop and self._loop.is_running():
                        self._loop.call_soon_threadsafe(callback, data)
                    else:
                        callback(data)
            except Exception as e:
                logger.error(f"Error ejecutando callback {callback} para {event_type.name}: {e}")

    def publish_threadsafe(self, event_type: EventType, data: Any = None):
        """Publica un evento de forma segura desde otro hilo (ej. Hilo de PyQt/Audio)."""
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self.publish(event_type, data), self._loop)
        else:
            # Fallback si el loop no está corriendo
            logger.warning(f"Loop de eventos no corriendo. Ejecutando síncronos directamente.")
            if event_type in self._listeners:
                for callback in list(self._listeners[event_type]):
                    if not asyncio.iscoroutinefunction(callback):
                        try:
                            callback(data)
                        except Exception as e:
                            logger.error(f"Error en fallback callback: {e}")

# Instancia global del Bus de Eventos para inyección de dependencias
event_bus = EventBus()
