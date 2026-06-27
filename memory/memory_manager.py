import json
from datetime import datetime
from threading import Lock
from pathlib import Path
import sys

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR         = get_base_dir()
MEMORY_PATH      = BASE_DIR / "memory" / "long_term.json"
_lock            = Lock()
MAX_VALUE_LENGTH = 380
MEMORY_MAX_CHARS = 2200

# Instancia global de ChromaDB cargada de forma perezosa
_chroma_db_instance = None

def _get_chroma_db():
    """Carga perezosamente ChromaDB para evitar retardar las importaciones iniciales de módulos."""
    global _chroma_db_instance
    if _chroma_db_instance is None:
        try:
            from memory.chroma_memory import ChromaMemoryDB
            _chroma_db_instance = ChromaMemoryDB()
        except Exception as e:
            print(f"[Memory] ⚠️ No se pudo inicializar ChromaDB: {e}")
    return _chroma_db_instance

def _empty_memory() -> dict:
    return {
        "identity":      {},
        "preferences":   {},
        "projects":      {},
        "relationships": {},
        "wishes":        {},
        "notes":         {},
        "episodes":      {},
        "knowledge":     {},      # NEW: documentos indexados
        "calendar_context": {}, # NEW: eventos próximos
        "email_context": {},    # NEW: emails importantes
    }

def load_memory() -> dict:
    if not MEMORY_PATH.exists():
        return _empty_memory()
    with _lock:
        try:
            data = json.loads(MEMORY_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                base = _empty_memory()
                for key in base:
                    if key not in data:
                        data[key] = {}
                return data
            return _empty_memory()
        except Exception as e:
            print(f"[Memory] ⚠️ Load error: {e}")
            return _empty_memory()

def _all_entries(memory: dict) -> list[tuple]:
    entries = []
    for cat, items in memory.items():
        if not isinstance(items, dict):
            continue
        for key, entry in items.items():
            if isinstance(entry, dict) and "value" in entry:
                entries.append((cat, key, entry))
    return entries

def _trim_to_limit(memory: dict) -> dict:
    if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
        return memory
    entries = _all_entries(memory)
    entries.sort(key=lambda t: t[2].get("updated", "0000-00-00"))
    for cat, key, _ in entries:
        # No recortar la identidad ni las preferencias fundamentales, recortar notas/episodios antiguos
        if cat in ["identity", "preferences"]:
            continue
        if len(json.dumps(memory, ensure_ascii=False)) <= MEMORY_MAX_CHARS:
            break
        del memory[cat][key]
        print(f"[Memory] 🗑️  Trimmed legacy json {cat}/{key}")
    return memory

def save_memory(memory: dict) -> None:
    if not isinstance(memory, dict):
        return
    memory = _trim_to_limit(memory)
    MEMORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        MEMORY_PATH.write_text(
            json.dumps(memory, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

def _truncate_value(val: str) -> str:
    if isinstance(val, str) and len(val) > MAX_VALUE_LENGTH:
        return val[:MAX_VALUE_LENGTH].rstrip() + "…"
    return val

def _recursive_update(target: dict, updates: dict, parent_cat: str = None) -> bool:
    changed = False
    for key, value in updates.items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
            
        current_cat = parent_cat or key
        
        if isinstance(value, dict) and "value" not in value:
            if key not in target or not isinstance(target[key], dict):
                target[key] = {}
                changed = True
            if _recursive_update(target[key], value, current_cat):
                changed = True
        else:
            new_val  = _truncate_value(str(value["value"] if isinstance(value, dict) else value))
            entry    = {"value": new_val, "updated": datetime.now().strftime("%Y-%m-%d")}
            existing = target.get(key, {})
            if not isinstance(existing, dict) or existing.get("value") != new_val:
                target[key] = entry
                changed = True
                
                # Sincronizar dinámicamente con ChromaDB
                chroma = _get_chroma_db()
                if chroma and current_cat not in ["calendar_context", "email_context"]:
                    chroma.upsert_memory(
                        text=new_val,
                        category=current_cat,
                        key=key
                    )
    return changed

def update_memory(memory_update: dict) -> dict:
    if not isinstance(memory_update, dict) or not memory_update:
        return load_memory()
    memory = load_memory()
    if _recursive_update(memory, memory_update):
        save_memory(memory)
        print(f"[Memory] 💾 Saved: {list(memory_update.keys())}")
    return memory

def get_semantic_context(query_text: str, limit: int = 5) -> str:
    """
    Consulta ChromaDB para obtener memorias semánticamente relevantes para la conversación.
    Formatea las memorias encontradas de forma ideal para inyectar en las instrucciones del sistema.
    """
    chroma = _get_chroma_db()
    if not chroma:
        return ""
        
    logger_results = chroma.query_semantic_memories(query_text, n_results=limit)
    if not logger_results:
        # Fallback a memorias recientes si no hay coincidencias directas
        logger_results = chroma.peek_recent_memories(limit=limit)
        
    if not logger_results:
        return ""
        
    lines = []
    lines.append("[SEMANTIC MEMORY CONTEXT - RELEVANT CONVERSATIONS & NOTES]")
    for r in logger_results:
        category_name = r["category"].replace("_", " ").title()
        lines.append(f"- ({category_name}) {r['text']}")
        
    return "\\n".join(lines) + "\\n\\n"

def format_memory_for_prompt(memory: dict | None) -> str:
    if not memory:
        return ""

    lines = []

    identity  = memory.get("identity", {})
    id_fields = ["name", "age", "birthday", "city", "job", "language", "school", "nationality"]
    for field in id_fields:
        entry = identity.get(field)
        if entry:
            val = entry.get("value") if isinstance(entry, dict) else entry
            if val:
                lines.append(f"{field.title()}: {val}")
    for key, entry in identity.items():
        if key in id_fields:
            continue
        val = entry.get("value") if isinstance(entry, dict) else entry
        if val:
            lines.append(f"{key.replace('_', ' ').title()}: {val}")

    prefs = memory.get("preferences", {})
    if prefs:
        lines.append("")
        lines.append("Preferences:")
        for key, entry in list(prefs.items())[:15]:
            val = entry.get("value") if isinstance(entry, dict) else entry
            if val:
                lines.append(f"  - {key.replace('_', ' ').title()}: {val}")

    projects = memory.get("projects", {})
    if projects:
        lines.append("")
        lines.append("Active Projects / Goals:")
        for key, entry in list(projects.items())[:5]:
            val = entry.get("value") if isinstance(entry, dict) else entry
            if val:
                lines.append(f"  - {key.replace('_', ' ').title()}: {val}")

    rels = memory.get("relationships", {})
    if rels:
        lines.append("")
        lines.append("People in their life:")
        for key, entry in list(rels.items())[:6]:
            val = entry.get("value") if isinstance(entry, dict) else entry
            if val:
                lines.append(f"  - {key.replace('_', ' ').title()}: {val}")

    # Los episodios, notas y wishes ahora se manejan idealmente vía consulta semántica ChromaDB.
    # Conservamos un fallback ligero aquí para asegurar que siempre haya algún dato si Chroma no está listo.
    notes = memory.get("notes", {})
    if notes and len(lines) < 30:
        lines.append("")
        lines.append("Notes:")
        for key, entry in list(notes.items())[:4]:
            val = entry.get("value") if isinstance(entry, dict) else entry
            if val:
                lines.append(f"  - {key}: {val}")

    if not lines:
        return ""

    header = "[CORE IDENTITY & PREFERENCES — use naturally, never recite like a list]\\n"
    result = header + "\\n".join(lines)
    if len(result) > 1500:
        result = result[:1497] + "…"

    return result + "\\n"

def remember(key: str, value: str, category: str = "notes") -> str:
    valid = {"identity", "preferences", "projects", "relationships", "wishes", "notes", "episodes", "knowledge", "calendar_context", "email_context"}
    if category not in valid:
        category = "notes"
    update_memory({category: {key: {"value": value}}})
    return f"Remembered: {category}/{key} = {value}"

def forget(key: str, category: str = "notes") -> str:
    memory = load_memory()
    cat    = memory.get(category, {})
    if key in cat:
        del cat[key]
        memory[category] = cat
        save_memory(memory)
        
        # Eliminar también de ChromaDB
        chroma = _get_chroma_db()
        if chroma:
            chroma.delete_memory(category, key)
            
        return f"Forgotten: {category}/{key}"
    return f"Not found: {category}/{key}"

forget_memory = forget
