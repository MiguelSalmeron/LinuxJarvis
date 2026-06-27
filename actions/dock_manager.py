"""
Dock Manager for Plank
Gestiona el dock Plank en Linux Mint: añadir, quitar, listar aplicaciones
Utiliza AppDatabase para buscar apps y crear ficheros .dockitem
"""

import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple, Dict, Any
import os

from actions.app_database import AppDatabase, AppInfo
from core.base_action import BaseAction, action_registry


class DockManagerAction(BaseAction):
    """
    Herramienta para gestionar el dock Plank
    """

    @property
    def name(self) -> str:
        return "dock_manager"

    @property
    def description(self) -> str:
        return (
            "Gestiona el dock Plank: añade, quita, lista y busca aplicaciones. "
            "Usar para comandos de voz: 'añade X al dock', 'quita X del dock', "
            "'qué hay en mi dock', 'busca apps de X', 'muéstrame aplicaciones instaladas'."
        )

    def execute(self, parameters: Dict[str, Any], player=None, speak=None, **kwargs) -> str:
        """Ejecuta acción del dock manager"""
        params = parameters or {}
        action = params.get("action", "")

        if not action:
            return "No se especificó una acción. Usa: add, remove, list, search, search_dock"

        # Asegurar que AppDatabase está cargada
        db = AppDatabase()
        if not db.apps:
            db.scan()

        if action == "add":
            return self._add_app(params, db, player, speak)
        elif action == "remove":
            return self._remove_app(params, db, player, speak)
        elif action == "list":
            return self._list_dock(params, db, player, speak)
        elif action == "search":
            return self._search_apps(params, db, player, speak)
        elif action == "search_dock":
            return self._search_dock(params, db, player, speak)
        else:
            return f"Acción desconocida: '{action}'. Usa: add, remove, list, search, search_dock"

    def _get_plank_launchers_dir(self) -> Path:
        """Obtiene directorio donde Plank guarda launchers"""
        plank_dir = Path.home() / ".config" / "plank" / "dock1" / "launchers"
        plank_dir.mkdir(parents=True, exist_ok=True)
        return plank_dir

    def _is_plank_installed(self) -> bool:
        """Verifica si Plank está instalado en el sistema"""
        return shutil.which("plank") is not None

    def _app_to_dockitem_filename(self, app_name: str) -> str:
        """Genera nombre de archivo .dockitem a partir de nombre de app"""
        # Limpiar nombre: reemplazar espacios y caracteres especiales
        clean_name = app_name.lower().replace(" ", "_").replace("-", "_")
        # Limitar longitud
        if len(clean_name) > 50:
            clean_name = clean_name[:50]
        return f"{clean_name}.dockitem"

    def _create_dockitem_content(self, desktop_file_path: str) -> str:
        """
        Crea contenido del archivo .dockitem para Plank
        Args:
            desktop_file_path: Ruta completa al archivo .desktop
        Returns:
            String con formato ini para Plank
        """
        # Asegurar que la ruta sea absoluta y en formato file://
        absolute_path = Path(desktop_file_path).resolve()
        file_uri = f"file://{absolute_path}"

        return f"""[PlankItemsDockletPreferences]
Launcher={file_uri}
"""

    def _app_is_in_dock(self, app: AppInfo) -> bool:
        """Verifica si una app ya está en el dock"""
        launchers_dir = self._get_plank_launchers_dir()
        dockitem_filename = self._app_to_dockitem_filename(app.name)
        return (launchers_dir / dockitem_filename).exists()

    def _add_app(self, params: Dict[str, Any], db: AppDatabase, player=None, speak=None) -> str:
        """Añade una aplicación al dock"""
        app_name = params.get("app_name", "").strip()

        if not app_name:
            return "No se especificó el nombre de la aplicación. Ej: 'añade Firefox al dock'"

        if not self._is_plank_installed():
            return "Plank no está instalado en el sistema. Instálalo con: sudo apt install plank"

        # Buscar app
        app = db.find_exact(app_name)
        if not app:
            # Intentar búsqueda fuzzy
            search_results = db.search(app_name, limit=5)
            if search_results:
                suggestions = [f"  • {a.name}" for a in search_results[:3]]
                return (
                    f"No se encontró una aplicación exacta llamada '{app_name}'.\n\n"
                    f"¿Quizás quisiste decir:\n" + "\n".join(suggestions)
                )
            return f"No se encontró ninguna aplicación llamada '{app_name}'."

        # Verificar si ya está en el dock
        if self._app_is_in_dock(app):
            return f"'{app.name}' ya está en el dock."

        # Crear archivo .dockitem
        launchers_dir = self._get_plank_launchers_dir()
        dockitem_filename = self._app_to_dockitem_filename(app.name)
        dockitem_path = launchers_dir / dockitem_filename

        try:
            content = self._create_dockitem_content(app.desktop_path)
            dockitem_path.write_text(content, encoding="utf-8")
        except Exception as e:
            print(f"[DockManager] Error creando {dockitem_path}: {e}")
            return f"Error al añadir '{app.name}' al dock: {e}"

        # Verificar que Plank la recogió (esperar un momento)
        if dockitem_path.exists():
            return f"✅ '{app.name}' ha sido añadido al dock."
        else:
            return f"❌ Error: no se pudo crear el launcher para '{app.name}'."

    def _remove_app(self, params: Dict[str, Any], db: AppDatabase, player=None, speak=None) -> str:
        """Quita una aplicación del dock"""
        app_name = params.get("app_name", "").strip()

        if not app_name:
            return "No se especificó el nombre de la aplicación. Ej: 'quita Firefox del dock'"

        if not self._is_plank_installed():
            return "Plank no está instalado en el sistema."

        launchers_dir = self._get_plank_launchers_dir()
        if not launchers_dir.exists():
            return "No hay apps en el dock."

        # Buscar apps candidatas por nombre fuzzy
        candidates: List[Tuple[Path, AppInfo]] = []
        for dockitem_file in launchers_dir.glob("*.dockitem"):
            try:
                content = dockitem_file.read_text(encoding="utf-8")
                # Extraer el nombre de la app del archivo .desktop referenciado
                if "Launcher=" in content:
                    # Buscar en AppDatabase
                    for app in db.apps:
                        if app.desktop_path in content:
                            name_ratio = self._fuzzy_match(app.name, app_name)
                            if name_ratio > 0.6:
                                candidates.append((dockitem_file, app))
            except Exception:
                continue

        if not candidates:
            return f"No se encontró '{app_name}' en el dock."

        if len(candidates) == 1:
            dockitem_file, app = candidates[0]
            try:
                dockitem_file.unlink()
                return f"✅ '{app.name}' ha sido removido del dock."
            except Exception as e:
                return f"Error al remover '{app.name}': {e}"
        else:
            # Múltiples coincidencias
            names = [f"  • {app.name}" for _, app in candidates[:3]]
            return (
                f"Hay {len(candidates)} aplicaciones similares:\n" + "\n".join(names) +
                "\n\nPor favor sé más específico."
            )

    def _list_dock(self, params: Dict[str, Any], db: AppDatabase, player=None, speak=None) -> str:
        """Lista aplicaciones en el dock"""
        if not self._is_plank_installed():
            return "Plank no está instalado."

        launchers_dir = self._get_plank_launchers_dir()
        if not launchers_dir.exists():
            return "El dock está vacío."

        dock_items: List[Tuple[str, str]] = []  # (name, desktop_path)
        for dockitem_file in launchers_dir.glob("*.dockitem"):
            try:
                content = dockitem_file.read_text(encoding="utf-8")
                # Extraer ruta al .desktop
                for line in content.splitlines():
                    if line.startswith("Launcher=file://"):
                        desktop_path = line.replace("Launcher=file://", "").strip()
                        # Buscar en AppDatabase
                        app = db.find_exact_by_desktop(desktop_path)
                        if app:
                            dock_items.append((app.name, app.desktop_path))
                        else:
                            # Si no está en DB, usar nombre del archivo
                            name = dockitem_file.stem.replace("_", " ").title()
                            dock_items.append((name, desktop_path))
                        break
            except Exception as e:
                print(f"[DockManager] Error leyendo {dockitem_file}: {e}")
                continue

        if not dock_items:
            return "El dock está vacío."

        # Formatear respuesta
        lines = [f"📱 Aplicaciones en el dock ({len(dock_items)}):"]
        for i, (name, _) in enumerate(sorted(dock_items, key=lambda x: x[0].lower()), 1):
            lines.append(f"  {i}. {name}")

        return "\n".join(lines)

    def _search_apps(self, params: Dict[str, Any], db: AppDatabase, player=None, speak=None) -> str:
        """Busca aplicaciones instaladas en todo el sistema"""
        query = params.get("query", "").strip()
        category = params.get("category", "").strip()

        if category:
            results = db.search_by_category(category)
            if not results:
                return f"No se encontraron aplicaciones en categoría '{category}'."
        elif query:
            results = db.search(query, limit=15)
            if not results:
                return f"No se encontraron aplicaciones con '{query}'."
        else:
            return "Especifica 'query' o 'category' para buscar aplicaciones."

        # Formatear respuesta
        lines = [f"🔍 Resultados ({len(results)}):"]
        for app in results[:10]:
            categories = ", ".join(app.categories[:2])
            lines.append(f"  • {app.name} ({categories})")

        if len(results) > 10:
            lines.append(f"  ... y {len(results) - 10} más")

        return "\n".join(lines)

    def _search_dock(self, params: Dict[str, Any], db: AppDatabase, player=None, speak=None) -> str:
        """Busca dentro de las aplicaciones que están en el dock"""
        query = params.get("query", "").strip()

        if not query:
            return "No se especificó término de búsqueda."

        if not self._is_plank_installed():
            return "Plank no está instalado."

        launchers_dir = self._get_plank_launchers_dir()
        if not launchers_dir.exists():
            return "El dock está vacío."

        matches: List[AppInfo] = []
        for dockitem_file in launchers_dir.glob("*.dockitem"):
            try:
                content = dockitem_file.read_text(encoding="utf-8")
                for line in content.splitlines():
                    if line.startswith("Launcher=file://"):
                        desktop_path = line.replace("Launcher=file://", "").strip()
                        app = db.find_exact_by_desktop(desktop_path)
                        if app and self._fuzzy_match(app.name, query) > 0.6:
                            matches.append(app)
            except Exception:
                continue

        if not matches:
            return f"No se encontró '{query}' en el dock."

        lines = [f"🔍 Apps en el dock con '{query}' ({len(matches)}):"]
        for app in matches:
            lines.append(f"  • {app.name}")

        return "\n".join(lines)

    @staticmethod
    def _fuzzy_match(text1: str, text2: str) -> float:
        """Ratio de similitud entre dos strings (0-1)"""
        from difflib import SequenceMatcher
        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()

    @staticmethod
    def _fuzzy_match_list(query: str, items: List[str]) -> List[Tuple[float, str]]:
        """Busca coincidencias fuzzy y las ordena por score"""
        from difflib import SequenceMatcher
        results = []
        for item in items:
            score = SequenceMatcher(None, query.lower(), item.lower()).ratio()
            if score > 0.4:
                results.append((score, item))
        results.sort(key=lambda x: x[0], reverse=True)
        return results


def find_exact_by_desktop(self, desktop_path: str) -> Optional[AppInfo]:
    """Helper para buscar app por ruta exacta del .desktop"""
    for app in self.apps:
        if app.desktop_path == desktop_path:
            return app
    return None


# Agregar método a AppDatabase
AppDatabase.find_exact_by_desktop = find_exact_by_desktop


def test_dock_manager():
    """Test rápido del dock manager"""
    print("\n========== DOCK MANAGER TEST ==========\n")

    db = AppDatabase()
    db.scan()

    dock = DockManagerAction()

    # Status
    print("\n1. Status del sistema:")
    print(f"   Plank instalado: {dock._is_plank_installed()}")
    print(f"   Directorio launchers: {dock._get_plank_launchers_dir()}")

    # Listar dock
    print("\n2. Apps en el dock:")
    result = dock.execute({"action": "list"})
    print(result)

    # Buscar una app
    print("\n3. Buscar 'firefox':")
    result = dock.execute({"action": "search", "query": "firefox"})
    print(result)

    # Buscar desarrollo
    print("\n4. Buscar apps de desarrollo:")
    result = dock.execute({"action": "search", "category": "Development"})
    print(result)

    print("\n========== TEST COMPLETO ==========\n")


# Registrar el action
action_registry.register(DockManagerAction)


# Legacy function para compatibilidad hacia atrás
def dock_manager(parameters=None, response=None, player=None, session_memory=None, speak=None):
    """Legacy wrapper para backward compatibility."""
    return DockManagerAction().execute(parameters or {}, player=player, speak=speak)


if __name__ == "__main__":
    test_dock_manager()
