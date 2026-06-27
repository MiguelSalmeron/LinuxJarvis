# 🏗️ J.A.R.V.I.S — MARK XXXIX · Arquitectura Técnica

> **Plataforma objetivo:** Linux Mint (Cinnamon Desktop)
> **Lenguaje:** Python 3.11+ · **GUI:** PyQt6 · **IA:** Google Gemini Native Audio (Live API)
> **Autor:** JARVIS M3 Contributors

---

## 📁 Estructura del Proyecto

```
Jarvis M3/
├── main.py                    # Punto de entrada — orquesta UI, audio, LLM y servicios
├── ui.py                      # Interfaz gráfica completa (PyQt6)
├── requirements.txt           # Dependencias pip
├── setup.py                   # CLI de instalación en escritorio Linux
├── jarvis.desktop             # Lanzador .desktop para Linux Mint
├── face.png                   # Avatar del HUD
│
├── config/
│   ├── settings.py            # Configuración centralizada (Pydantic + .env + JSON fallback)
│   └── api_keys.json          # API key de Gemini (generado en setup)
│
├── core/
│   ├── events.py              # Bus de Eventos asíncrono (pub/sub desacoplado)
│   ├── base_action.py         # Clase base abstracta + ActionRegistry (patrón plugin)
│   ├── proactive.py           # Servicio proactivo (batería, RAM, temperatura, memoria episódica)
│   └── prompt.txt             # System instruction de personalidad de Jarvis
│
├── llm/
│   ├── gemini_client.py       # Cliente Gemini Live (Native Audio bidireccional)
│   └── tool_declarations.py   # Declaraciones de herramientas para function calling
│
├── audio/
│   └── engine.py              # AudioInputManager (mic) + AudioOutputManager (speaker)
│
├── agent/
│   ├── planner.py             # Generador de planes multi-paso con Gemini
│   ├── executor.py            # Ejecutor de planes (retry, replan, error recovery)
│   ├── error_handler.py       # Análisis de errores y decisiones (retry/skip/abort/fix)
│   └── task_queue.py          # Cola de tareas con prioridad para agent_task
│
├── memory/
│   ├── memory_manager.py      # Carga/guarda memoria en JSON + formatea para prompt
│   ├── chroma_memory.py       # Integración ChromaDB para búsqueda semántica (RAG)
│   └── long_term.json         # Almacén persistente de memoria del usuario
│
├── actions/                   # 24 módulos de herramientas (ver sección Herramientas)
│   ├── screen_processor.py    # Visión: captura pantalla/cámara + sesión Gemini Live dedicada
│   ├── file_processor.py      # Procesamiento universal de archivos con Gemini
│   ├── browser_control.py     # Automatización web (Playwright)
│   ├── computer_control.py    # Control directo del OS (PyAutoGUI)
│   ├── dock_manager.py        # Gestión del dock Plank (Linux Mint)
│   └── ... (19 módulos más)
│
├── data/                      # Datos persistentes (ChromaDB, caché)
├── desktop/                   # Assets de integración de escritorio
└── docs/                      # Documentación técnica (este directorio)
```

---

## 🔄 Flujo de Ejecución Principal

```mermaid
graph TD
    A["main.py"] --> B["JarvisUI (PyQt6)"]
    A --> C["asyncio event loop (hilo secundario)"]
    C --> D["AudioInputManager"]
    C --> E["AudioOutputManager"]
    C --> F["GeminiRealtimeClient"]
    C --> G["ProactiveService"]

    D -->|"USER_SPEECH"| H["EventBus"]
    H -->|"audio bytes"| F
    F -->|"JARVIS_RESPONSE"| H
    H -->|"audio chunks"| E
    F -->|"tool_call"| I["_execute_tool()"]
    I -->|"ActionRegistry / Legacy"| J["actions/*"]
    F -->|"LOG"| H
    H -->|"text"| B
    G -->|"batería/RAM/temp"| F
```

### Arranque (`main.py`)

1. **Instancia única** — Se bloquea el puerto `127.0.0.1:47321` para evitar duplicados.
2. **UI en hilo principal** — PyQt6 ejecuta su event loop en el hilo principal del proceso.
3. **Async en hilo secundario** — `asyncio.run()` corre en un `threading.Thread(daemon=True)`.
4. **Suscripciones al EventBus** — Conecta UI ↔ Audio ↔ LLM ↔ Acciones.
5. **Servicios modulares** — `AudioIn`, `AudioOut`, `GeminiRealtimeClient`, `ProactiveService`.

---

## 🧠 Motor de IA — `llm/gemini_client.py`

### Conexión en Tiempo Real (Gemini Live / Native Audio)

- **Modelo:** `gemini-2.5-flash-native-audio-preview-12-2025`
- **Modalidad:** Audio bidireccional — el usuario habla, Gemini responde con audio sintético.
- **Voz:** `Charon` (voz grave, estilo Jarvis).
- **3 tareas concurrentes** dentro de un `asyncio.TaskGroup`:

| Tarea | Función |
|-------|---------|
| `_send_realtime_loop` | Envía chunks de audio del micrófono a Gemini |
| `_receive_loop` | Recibe audio de respuesta + transcripciones + tool calls |
| `_vision_send_loop` | Envía fotogramas de cámara cuando Vision Mode está activo |

### Configuración Dinámica (`_build_config`)

Cada vez que se reconecta, el system instruction se reconstruye con:
- **Hora actual** — Para cálculos de recordatorios
- **Memoria persistente** — Datos del usuario (nombre, preferencias, proyectos)
- **Eventos de calendario** — Próximas 24 horas de Google Calendar
- **Fisiología del sistema** — CPU%, RAM%, GPU%, temperatura, hora nocturna
- **Prompt de personalidad** — Desde `core/prompt.txt`

### Ejecución de Herramientas (Function Calling)

Cuando Gemini devuelve un `tool_call`:
1. Herramientas internas rápidas (`save_memory`, `shutdown_jarvis`, `mute_jarvis`, `toggle_vision`, `screen_process`) se ejecutan inline.
2. Herramientas registradas en `ActionRegistry` se buscan primero.
3. Fallback legacy en `agent/executor.py::_call_tool()`.

---

## 🖥️ Interfaz Gráfica — `ui.py`

### Componentes Principales

| Componente | Descripción |
|------------|-------------|
| `MainWindow` | Ventana principal con header, footer, view stack |
| `HudCanvas` | Canvas personalizado: avatar animado, arco reactor, métricas del sistema |
| `ChatModeWidget` | Vista de chat con burbujas, zona de archivos, campo de texto |
| `LogPanel` | Panel de logs del sistema en tiempo real |
| `VisionMirror` | Ventana flotante de webcam (Modo Visión) |
| `ModeToggleButton` | Botón flotante para cambiar entre HUD y Chat |
| `SetupOverlay` | Diálogo de configuración inicial (API key + OS) |
| `NotificationWidget` | Notificaciones animadas tipo toast |

### Modos de Vista

- **Modo HUD (F1):** Panel izquierdo (shortcuts) + Avatar animado central + Panel derecho (logs + métricas)
- **Modo Chat (F2):** Interfaz de chat con burbujas, zona de drag-and-drop de archivos
- **Transición:** Animación de fade de opacidad (120ms) entre modos

### VisionMirror (Modo Visión)

- **Activación:** Voz ("Jarvis, mírame") o F3 o herramienta `toggle_vision`
- **Widget:** `QWidget` frameless, always-on-top, arrastrable, fondo translúcido
- **Display:** 30 FPS via OpenCV → QPixmap (espejo horizontal natural)
- **IA:** Cada 2 segundos extrae un frame JPEG 1280×720 al 85% y lo publica via `EventBus.VISION_FRAME`
- **Gemini:** `_vision_send_loop` lo recibe y lo inyecta como `inline_data` en la sesión Live

### Atajos de Teclado

| Tecla | Acción |
|-------|--------|
| F1 | Modo HUD |
| F2 | Modo Chat |
| F3 | Toggle Modo Visión (cámara) |
| F4 | Toggle Mute micrófono |
| F11 | Pantalla completa |

---

## 🔌 Bus de Eventos — `core/events.py`

Sistema pub/sub asíncrono y thread-safe que desacopla todos los módulos.

| Evento | Payload | Emisor → Receptor |
|--------|---------|-------------------|
| `USER_SPEECH` | `{data, mime_type}` | AudioIn → GeminiClient |
| `JARVIS_RESPONSE` | `{audio_chunk}` | GeminiClient → AudioOut |
| `STATE_CHANGE` | `JarvisState` | Cualquiera → UI, Audio |
| `LOG` | `str` | Cualquiera → UI (LogPanel) |
| `UI_INPUT` | `str` | UI (texto) → GeminiClient |
| `ACTION_START` | `str` (nombre) | GeminiClient → UI |
| `ACTION_END` | `{name, result}` | GeminiClient → UI |
| `VISION_FRAME` | `{bytes, mime}` | VisionMirror → GeminiClient |
| `VISION_TOGGLE` | `bool` | Sistema → UI |
| `WAKE_UP` | — | ClapDetector → Sistema |
| `SHUTDOWN` | — | Sistema → Todos |

---

## 🛠️ Herramientas (27 Tools)

### Herramientas del Sistema (inline en gemini_client)

| Tool | Función |
|------|---------|
| `save_memory` | Guarda datos personales en memoria persistente |
| `shutdown_jarvis` | Cierra la aplicación completamente |
| `mute_jarvis` | Silencia el micrófono con beep de confirmación |
| `toggle_vision` | Enciende/apaga webcam en modo visión continua |
| `screen_process` | Captura pantalla o cámara (snapshot) y analiza con Gemini Live |
| `agent_task` | Encola tarea compleja multi-paso al AgentExecutor |

### Herramientas de Acción (actions/)

| Módulo | Tool | Descripción |
|--------|------|-------------|
| `open_app.py` | `open_app` | Lanza aplicaciones del sistema |
| `web_search.py` | `web_search` | Búsqueda web con DuckDuckGo |
| `weather_report.py` | `weather_report` | Reporte del clima |
| `send_message.py` | `send_message` | Envía mensajes (WhatsApp/Telegram) |
| `reminder.py` | `reminder` | Programar recordatorios |
| `youtube_video.py` | `youtube_video` | Reproducir, resumir, info de videos |
| `browser_control.py` | `browser_control` | Automatización web con Playwright |
| `file_controller.py` | `file_controller` | CRUD de archivos y carpetas |
| `file_processor.py` | `file_processor` | Análisis universal de archivos (PDF, imagen, código, datos, audio, video) |
| `code_helper.py` | `code_helper` | Escribir, editar, ejecutar código |
| `dev_agent.py` | `dev_agent` | Construir proyectos multi-archivo completos |
| `computer_settings.py` | `computer_settings` | Volumen, brillo, WiFi, shutdown, etc. |
| `computer_control.py` | `computer_control` | Click, type, hotkeys, screenshots |
| `desktop.py` | `desktop_control` | Wallpaper, organizar escritorio |
| `game_updater.py` | `game_updater` | Steam/Epic Games: instalar, actualizar |
| `flight_finder.py` | `flight_finder` | Buscar vuelos en Google Flights |
| `dock_manager.py` | `dock_manager` | Gestión del dock Plank (Linux Mint) |
| `screen_processor.py` | `screen_process` | Visión: captura + sesión Gemini Live dedicada |
| `task_manager.py` | `task_manager` | Tareas personales (CRUD) |
| `email_manager.py` | `email_manager` | Gmail: leer, buscar, enviar |
| `calendar_sync.py` | `calendar_sync` | Google Calendar: eventos CRUD |
| `knowledge_base.py` | `knowledge_base` | RAG: buscar en documentos indexados (ChromaDB) |
| `app_database.py` | — | Motor de caché de apps instaladas (freedesktop) |
| `clap_detector.py` | — | Detección de 3 aplausos rítmicos para despertar |

---

## 🧠 Sistema de Memoria — `memory/`

### Capa 1: JSON Persistente (`long_term.json`)
- Categorías: `identity`, `preferences`, `projects`, `relationships`, `wishes`, `notes`, `episodes`
- Se actualiza vía `save_memory` tool o consolidación automática

### Capa 2: ChromaDB Vectorial (`chroma_memory.py`)
- Colección semántica para búsquedas por similitud (RAG)
- Embeddings via `sentence-transformers`
- Usado por `knowledge_base` tool

### Consolidación Episódica (`proactive.py`)
- Tras 3 minutos de silencio con ≥4 líneas de transcripción
- Gemini flash-lite resume la conversación en una oración diary-style
- Se guarda en ambas capas (JSON + ChromaDB)

---

## 🤖 Agente Autónomo — `agent/`

Para tareas complejas que requieren múltiples herramientas:

```mermaid
graph LR
    A["Usuario: 'Investiga X y guárdalo'"] --> B["Planner"]
    B -->|"Plan JSON"| C["Executor"]
    C --> D["Step 1: web_search"]
    C --> E["Step 2: file_controller.write"]
    C --> F["Step N: ..."]
    F -->|"Error"| G["ErrorHandler"]
    G -->|"RETRY/SKIP/FIX/ABORT"| C
    C -->|"Fallo total"| H["Replan (max 2)"]
    H --> B
```

- **Planner:** Genera plan JSON con steps, tools y parámetros
- **Executor:** Ejecuta cada step con hasta 3 retries, inyección de contexto, traducción automática
- **ErrorHandler:** Analiza errores y decide retry/skip/abort/fix
- **TaskQueue:** Cola con prioridad (low/normal/high) para ejecución asíncrona

---

## 🔊 Motor de Audio — `audio/engine.py`

| Componente | Sample Rate | Formato | Función |
|------------|-------------|---------|---------|
| `AudioInputManager` | 16 kHz | int16 mono | Captura mic → `USER_SPEECH` |
| `AudioOutputManager` | 24 kHz | int16 mono | `JARVIS_RESPONSE` → speaker |

- Auto-detección de estado `SPEAKING` para evitar eco (no captura mientras Jarvis habla)
- Timeout de 0.1s en la cola de salida para detectar fin de turno

---

## 🐧 Integración Linux Mint

- **Lanzador .desktop** — `jarvis.desktop` configurado para menú de Cinnamon
- **Autostart** — Vía `~/.config/autostart/` con flag `--hidden`
- **Dock Plank** — `dock_manager.py` lee/escribe `.dockitem` files
- **Detección de apps** — `app_database.py` escanea `/usr/share/applications`, `~/.local/share/applications`, Flatpak y Snap
- **Setup CLI** — `python setup.py --full | --install-desktop | --enable-autostart | --status`
- **Instancia única** — Socket lock en puerto 47321

---

## 📦 Dependencias Principales

| Paquete | Uso |
|---------|-----|
| `google-genai` | API de Gemini (Live + Text) |
| `PyQt6` | Interfaz gráfica |
| `sounddevice` | Captura/reproducción de audio |
| `opencv-python` | Captura de cámara (Vision Mode) |
| `mss` | Captura de pantalla |
| `Pillow` | Procesamiento de imágenes |
| `playwright` | Automatización web |
| `pyautogui` | Control de mouse/teclado |
| `chromadb` | Base de datos vectorial (memoria RAG) |
| `sentence-transformers` | Embeddings para ChromaDB |
| `psutil` | Métricas del sistema (CPU, RAM, batería) |
| `pydantic-settings` | Configuración tipada |
