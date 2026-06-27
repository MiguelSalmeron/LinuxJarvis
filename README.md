# 🤖 J.A.R.V.I.S — MARK XXXIX (39)
### Asistente de IA Personal Autónomo en Tiempo Real

> **Plataforma:** Linux Mint · **Motor:** Google Gemini Native Audio (Live API) · **GUI:** PyQt6

Un asistente de IA de escritorio con voz bidireccional en tiempo real que puede escuchar, ver, entender y controlar tu computadora. Ejecución local. Cero suscripciones. Diseñado para autonomía total.

---

## ✨ Características Principales

| Característica | Descripción |
|---|---|
| 🎙️ Voz en Tiempo Real | Conversación bidireccional de ultra baja latencia en cualquier idioma |
| 🖥️ Control del Sistema | Lanzar apps, gestionar archivos, ejecutar comandos de terminal |
| 🧩 Tareas Autónomas | Planificación inteligente para objetivos complejos multi-paso |
| 👁️ Modo Visión (Live) | Webcam en tiempo real — Jarvis te puede ver continuamente |
| 🔍 Visión de Pantalla | Captura y analiza lo que hay en tu monitor |
| 📂 Procesador de Archivos | Analiza PDFs, imágenes, código, datos, audio y video |
| 🧠 Memoria Persistente | Recuerda tu nombre, proyectos, preferencias y contexto personal |
| ⌨️ Entrada Híbrida | Cambia entre voz y teclado sin interrupciones |
| 🌐 Automatización Web | Control completo de navegadores con Playwright |
| 📧 Email y Calendario | Gmail y Google Calendar integrados |
| 🎮 Gaming | Instalar/actualizar juegos en Steam y Epic Games |
| 🐧 Integración Linux Mint | Dock Plank, lanzador .desktop, autostart nativo |

---

## 🆕 Funcionalidades Recientes

### 🔮 Modo Visión Continua (Vision Mode)
Jarvis puede encender tu webcam y verte en tiempo real a través de una ventana flotante tipo espejo. Cada 2 segundos envía un fotograma a su cerebro para análisis contextual.

- **Activar:** *"Jarvis, mírame"* / *"Activa la cámara"* / Tecla **F3**
- **Desactivar:** *"Deja de mirarme"* / *"Apaga la cámara"* / Tecla **F3**
- **Espejo:** Ventana flotante sin bordes, arrastrable, always-on-top
- **Resolución IA:** 1280×720 JPEG 85% — suficiente para leer texto y reconocer objetos

### 📂 Procesamiento Universal de Archivos
Arrastra cualquier archivo a la interfaz o hazle click a la barra de archivo y Jarvis lo analiza:
- **Imágenes:** Describir, OCR, redimensionar, comprimir, convertir
- **PDFs:** Resumir, extraer texto, convertir a Word
- **Código:** Explicar, revisar, corregir, optimizar, ejecutar, documentar
- **Datos (CSV/Excel):** Estadísticas, filtrar, ordenar, convertir
- **Audio/Video:** Transcribir, recortar, extraer, comprimir

### 🧠 Memoria Episódica Automática
Después de 3 minutos de silencio, Jarvis resume automáticamente la conversación y la guarda como un episodio diary-style en memoria persistente (JSON + ChromaDB).

### ⚡ Servicio Proactivo
Monitoreo continuo en segundo plano:
- **Batería < 20%** → Aviso de conectar cargador
- **Temperatura > 85°C** → Alerta de sobrecalentamiento
- **RAM > 92%** → Recomendación de cerrar apps
- **3+ horas continuas** → Sugerencia de descanso (estilo Stark)

---

## 🎨 Interfaz Gráfica (GUI) Amigable e Inteligente

J.A.R.V.I.S. cuenta con una interfaz de escritorio **futurista, interactiva y de ultra-bajo consumo** diseñada en **PyQt6** con estilo Stark Tech. Está pensada para ser sumamente intuitiva, combinando voz, texto, visión y monitoreo de hardware de un solo vistazo.

### 🛸 Componentes Clave de la Interfaz

#### 1. ⚛️ El Núcleo de Estado (Estilo Arc Reactor)
En el centro de la interfaz se muestra un **núcleo animado interactivo** que cambia de color, rota, emite pulsos y expande su resplandor (*glow effect*) según lo que J.A.R.V.I.S. está haciendo en tiempo real:
*   **🟢 Verde Neón (`LISTENING`)**: J.A.R.V.I.S. te escucha activamente a través de tu micrófono. Puedes hablar libremente.
*   **🔵 Cian Neón (`SPEAKING`)**: El asistente te está respondiendo mediante su sintetizador de voz nativo de ultra-baja latencia.
*   **🟡 Amarillo Neón (`THINKING` / `PROCESSING`)**: J.A.R.V.I.S. está procesando tu petición, razonando planes de acción de múltiples pasos, o ejecutando comandos.
*   **🔴 Rojo/Rosa (`MUTED`)**: Tu micrófono está silenciado para mayor privacidad.

#### 2. 📊 Consola de Telemetría (Métricas de Sistema)
En el panel lateral dispones de barras de rendimiento dinámicas que te informan del estado de salud de tu computadora en tiempo real:
*   **💻 CPU**: Porcentaje de uso global del procesador.
*   **🧠 RAM**: Consumo de memoria del sistema.
*   **🌡️ TEMP**: Temperatura del núcleo del procesador para prevenir sobrecalentamientos.
*   **🎮 GPU**: Carga de procesamiento gráfico (soporta NVIDIA, AMD e Intel en Linux).
*   **🌐 NET**: Tráfico de red en Mbps (velocidad de subida + bajada combinada).

#### 3. 📂 Zona Universal Drag & Drop (Zona de Arrastre de Archivos)
Una zona animada con bordes discontinuos en movimiento donde puedes:
*   **Arrastrar y soltar cualquier archivo** (imágenes, PDFs, código, planillas Excel, audio, videos).
*   Al soltarlo, se iluminará en **verde** y J.A.R.V.I.S. lo subirá de inmediato a su memoria de contexto para que le hagas preguntas, pidas resúmenes, solicites correcciones o lo edites.

#### 4. ⌨️ Entrada de Texto Híbrida (`Chat Mode`)
¿Estás en un café o en una oficina silenciosa? Cambia al **Chat Mode (F2)**:
*   Despliega un cuadro de entrada de texto moderno y minimalista para que interactúes con J.A.R.V.I.S. mediante el teclado sin necesidad de hablarle por micrófono, recibiendo sus respuestas escritas de forma instantánea.

---

## 🏗️ Arquitectura

```
main.py → [UI Thread (PyQt6)] + [Async Thread (asyncio)]
                                       │
                    ┌──────────────────┼──────────────────┐
                    │                  │                  │
              AudioInputMgr    GeminiRealtimeClient  ProactiveService
              (mic → events)   (Live API + tools)    (monitor + memoria)
                    │                  │
                    └────── EventBus ──┘
                           (pub/sub)
```

> 📖 Documentación técnica completa en [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## 🛠️ Herramientas Disponibles (27)

| Herramienta | Descripción |
|-------------|-------------|
| `open_app` | Lanzar cualquier aplicación |
| `web_search` | Búsqueda web (DuckDuckGo) |
| `weather_report` | Reporte del clima |
| `send_message` | WhatsApp / Telegram |
| `reminder` | Recordatorios programados |
| `youtube_video` | Reproducir, resumir, info, trending |
| `screen_process` | Captura y analiza pantalla/cámara (snapshot) |
| `toggle_vision` | Modo visión continua (webcam live) |
| `computer_settings` | Volumen, brillo, WiFi, shutdown, etc. |
| `browser_control` | Automatización web completa |
| `file_controller` | Gestión de archivos y carpetas |
| `file_processor` | Análisis universal de archivos |
| `code_helper` | Escribir, editar, ejecutar código |
| `dev_agent` | Construir proyectos completos |
| `computer_control` | Mouse, teclado, screenshots |
| `desktop_control` | Wallpaper, organizar escritorio |
| `game_updater` | Steam / Epic Games |
| `flight_finder` | Buscar vuelos |
| `dock_manager` | Gestión del dock Plank |
| `task_manager` | Tareas personales |
| `email_manager` | Gmail (leer, buscar, enviar) |
| `calendar_sync` | Google Calendar |
| `knowledge_base` | RAG sobre documentos indexados |
| `agent_task` | Tareas complejas multi-paso |
| `save_memory` | Guardar datos en memoria |
| `mute_jarvis` | Silenciar micrófono |
| `shutdown_jarvis` | Cerrar aplicación |

---

## ⌨️ Atajos de Teclado

| Tecla | Acción |
|-------|--------|
| **F1** | Modo HUD (consola) |
| **F2** | Modo Chat |
| **F3** | Toggle Modo Visión (webcam) |
| **F4** | Toggle Mute micrófono |
| **F11** | Pantalla completa |

---

## ⚡ Instalación Rápida (Linux Mint)

1. **Clonar y preparar entorno:**
   ```bash
   git clone <repo> && cd "Jarvis M3"
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt && playwright install
   ```

2. **Configurar claves y memoria:**
   ```bash
   cp config/api_keys.json.example config/api_keys.json
   cp memory/long_term.json.example memory/long_term.json
   ```
   *Abre `config/api_keys.json` y escribe tu `gemini_api_key`.

3. **Ejecutar:**
   ```bash
   python main.py
   ```

### 🖥️ Integración de Sistema
```bash
python setup.py --full     # Instalar lanzador de escritorio y autostart
python setup.py --status   # Ver estado de integración
```

### 👏 Activación por Aplausos (3-Clap)
Con `--hidden`, arranca minimizado y silenciado. Se despierta con **3 aplausos rítmicos** (ventana de 150-800ms, filtro EMA).

---

## 📋 Requisitos

| Requisito | Detalle |
|---|---|
| **OS** | Linux Mint (probado), compatible con Ubuntu/Debian |
| **Python** | 3.11 o 3.12 |
| **Micrófono** | Requerido para interacción por voz |
| **Webcam** | Requerida para Modo Visión |
| **API Key** | Gemini API key gratuita |
| **Desktop** | Cinnamon (para dock Plank y .desktop) |

---

## 📖 Documentación

| Documento | Contenido |
|-----------|-----------|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Arquitectura completa, flujos, módulos, eventos, herramientas |
| `readme.md` | Este archivo — vista general y guía de uso |

---

## 📝 Licencia

Este proyecto está licenciado bajo la Licencia **MIT**. Para más detalles, consulta el archivo [LICENSE](LICENSE).
