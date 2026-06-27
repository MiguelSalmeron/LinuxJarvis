"""
App Database Engine
Escanea, indexa y busca aplicaciones instaladas en el sistema Linux
Usando especificación freedesktop.org y soporte para .desktop files
"""

import configparser
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Optional, Dict, Any
import hashlib


def get_base_dir() -> Path:
    """Devuelve directorio base del proyecto"""
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


@dataclass
class AppInfo:
    """Modelo de datos para una aplicación instalada"""
    name: str
    exec: str
    icon: Optional[str]
    categories: List[str]
    comment: Optional[str]
    desktop_path: str
    terminal: bool
    no_display: bool
    section: str  # "system" | "local" | "flatpak" | "snap"
    hidden: bool

    def to_dict(self) -> Dict[str, Any]:
        """Serializar para JSON"""
        return {
            "name": self.name,
            "exec": self.exec,
            "icon": self.icon,
            "categories": self.categories,
            "comment": self.comment,
            "desktop_path": self.desktop_path,
            "terminal": self.terminal,
            "no_display": self.no_display,
            "section": self.section,
            "hidden": self.hidden,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppInfo":
        """Deserializar desde JSON"""
        return cls(
            name=data["name"],
            exec=data["exec"],
            icon=data["icon"],
            categories=data["categories"],
            comment=data["comment"],
            desktop_path=data["desktop_path"],
            terminal=data["terminal"],
            no_display=data["no_display"],
            section=data["section"],
            hidden=data["hidden"],
        )


class AppDatabase:
    """
    Motor de base de datos para aplicaciones
    Escanea paths estándar de freedesktop, parsea .desktop files,
    crea caché incremental y permite búsqueda fuzzy
    """

    SCAN_PATHS = [
        ("local", "~/.local/share/applications"),
        ("system", "/usr/share/applications"),
        ("flatpak", "/var/lib/flatpak/exports/share/applications"),
        ("snap", "/var/lib/snapd/desktop/applications"),
    ]

    def __init__(self, cache_dir: Optional[Path] = None):
        """
        Inicializar AppDatabase
        Args:
            cache_dir: Directorio donde guardar caché. Por defecto: data/ del proyecto
        """
        self.base_dir = get_base_dir()
        self.cache_dir = cache_dir or (self.base_dir / "data")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_file = self.cache_dir / "app_database_cache.json"
        self.apps: List[AppInfo] = []
        self.last_scan: Optional[datetime] = None
        self._is_loaded = False

    def _should_rescan(self, force: bool = False) -> bool:
        """
        Determina si se debe hacer un rescaneo completo
        Basado en mtime de los directorios de búsqueda
        """
        if force or not self.cache_file.exists():
            return True

        try:
            cache_data = json.loads(self.cache_file.read_text(encoding="utf-8"))
            last_scan_str = cache_data.get("last_scan", "")
            if not last_scan_str:
                return True

            last_scan_time = datetime.fromisoformat(last_scan_str)

            # Verificar si algún directorio de escaneo ha sido modificado después del último scan
            for _, path_template in self.SCAN_PATHS:
                path = Path(os.path.expanduser(path_template))
                if not path.exists():
                    continue

                # Verificar mtime del propio directorio
                dir_mtime = datetime.fromtimestamp(path.stat().st_mtime)
                if dir_mtime > last_scan_time:
                    print(f"[AppDB] 📂 Cambio detectado en {path}")
                    return True

                # Verificar mtime de archivos .desktop recientes (últimos 7 días)
                for desktop_file in path.glob("*.desktop"):
                    file_mtime = datetime.fromtimestamp(desktop_file.stat().st_mtime)
                    if file_mtime > last_scan_time:
                        print(f"[AppDB] 📄 Nuevo archivo: {desktop_file.name}")
                        return True

        except Exception as e:
            print(f"[AppDB] ⚠️ Error verificando cache: {e}, haciendo rescaneo completo")
            return True

        return False

    def scan(self, force: bool = False) -> List[AppInfo]:
        """
        Escanea sistema y crea/actualiza caché
        Args:
            force: Forzar rescaneo completo sin importar cache
        """
        print(f"[AppDB] 🔍 Iniciando escaneo de aplicaciones...")

        if not self._should_rescan(force) and not force:
            print(f"[AppDB] ✅ Usando caché reciente, no se necesita escaneo")
            return self.load_cache()

        discovered: List[AppInfo] = []
        print(f"[AppDB] 📡 Escaneando {len(self.SCAN_PATHS)} directorios...")

        for section, path_template in self.SCAN_PATHS:
            path = Path(os.path.expanduser(path_template))
            if not path.exists():
                print(f"[AppDB] ⏭️  Saltando {path} (no existe)")
                continue

            print(f"[AppDB] 📂 Escaneando {path} [{section}]")
            for desktop_file in path.glob("*.desktop"):
                try:
                    app_info = self._parse_desktop_file(desktop_file, section)
                    if app_info and app_info not in discovered:
                        discovered.append(app_info)
                except Exception as e:
                    print(f"[AppDB] ⚠️ Error parseando {desktop_file}: {e}")
                    continue

        # Ordenar por nombre
        discovered.sort(key=lambda app: app.name.lower())
        self.apps = discovered
        self.last_scan = datetime.now()
        self._is_loaded = True

        print(f"[AppDB] ✅ Escaneo completo: {len(discovered)} aplicaciones encontradas")

        # Guardar caché
        self._save_cache()

        return discovered

    def _parse_desktop_file(self, file_path: Path, section: str) -> Optional[AppInfo]:
        """
        Parsea un archivo .desktop y extrae información relevante
        Args:
            file_path: Ruta al archivo .desktop
            section: Sección del sistema (local/system/flatpak/snap)
        Returns:
            AppInfo si es una aplicación válida, None si debe ignorarse
        """
        # Usar interpolation=None para evitar problemas con caracteres %
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str  # Conserva case de keys

        try:
            parser.read(file_path, encoding="utf-8")
        except Exception:
            # Intentar con latin1 como fallback
            try:
                parser.read(file_path, encoding="latin1")
            except Exception as e:
                print(f"[AppDB] ⚠️ No se pudo leer {file_path}: {e}")
                return None

        # Verificar que es una aplición y no está deshabilitada
        if not parser.has_section("Desktop Entry"):
            return None

        section_dict = dict(parser["Desktop Entry"])

        # Ignorar si Type no es Application
        if section_dict.get("Type", "").strip() != "Application":
            return None

        # Ignorar si NoDisplay=true
        if section_dict.get("NoDisplay", "false").lower().strip() == "true":
            return None

        # Ignorar si Hidden=true
        if section_dict.get("Hidden", "false").lower().strip() == "true":
            return None

        # Extraer campos necesarios
        name = section_dict.get("Name", "")
        exec_cmd = section_dict.get("Exec", "")

        if not name or not exec_cmd:
            return None

        # Limpiar Exec: remover placeholders %u %U %f %F %k %v %d %n %i %c %m
        exec_cmd_clean = exec_cmd
        for placeholder in ["%u", "%U", "%f", "%F", "%k", "%v", "%d", "%n", "%i", "%c", "%m"]:
            exec_cmd_clean = exec_cmd_clean.replace(placeholder, "")
        exec_cmd_clean = exec_cmd_clean.strip()

        icon = section_dict.get("Icon", section_dict.get("Icon", None))
        comment = section_dict.get("Comment", None)

        # Parsear Categories
        categories_str = section_dict.get("Categories", "")
        categories = [cat.strip() for cat in categories_str.split(";") if cat.strip()]

        terminal = section_dict.get("Terminal", "false").lower().strip() == "true"
        no_display = section_dict.get("NoDisplay", "false").lower().strip() == "true"
        hidden = section_dict.get("Hidden", "false").lower().strip() == "true"

        return AppInfo(
            name=name,
            exec=exec_cmd_clean,
            icon=icon,
            categories=categories,
            comment=comment,
            desktop_path=str(file_path.resolve()),
            terminal=terminal,
            no_display=no_display,
            section=section,
            hidden=hidden,
        )

    def _save_cache(self) -> None:
        """Guarda caché en disco"""
        cache_data = {
            "last_scan": self.last_scan.isoformat() if self.last_scan else None,
            "app_count": len(self.apps),
            "apps": [app.to_dict() for app in self.apps],
        }
        try:
            self.cache_file.write_text(json.dumps(cache_data, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[AppDB] 💾 Caché guardado: {self.cache_file}")
        except Exception as e:
            print(f"[AppDB] ⚠️ Error guardando caché: {e}")

    def load_cache(self) -> List[AppInfo]:
        """Cargar desde caché"""
        if not self.cache_file.exists():
            print("[AppDB] ℹ️ No existe caché, haciendo escaneo inicial")
            return self.scan(force=True)

        try:
            cache_data = json.loads(self.cache_file.read_text(encoding="utf-8"))
            self.last_scan = datetime.fromisoformat(cache_data.get("last_scan", ""))
            self.apps = [AppInfo.from_dict(app_data) for app_data in cache_data.get("apps", [])]
            self._is_loaded = True

            print(f"[AppDB] ✅ Caché cargado: {len(self.apps)} aplicaciones")
            return self.apps

        except Exception as e:
            print(f"[AppDB] ⚠️ Error cargando caché: {e}")
            return self.scan(force=True)

    def find_exact(self, name: str) -> Optional[AppInfo]:
        """
        Busca aplicación por nombre exacto (case-insensitive)
        Args:
            name: Nombre de la app
        Returns:
            AppInfo si encuentra, None si no
        """
        if not self._is_loaded:
            self.load_cache()

        name_lower = name.strip().lower()

        # Primero: intentar match exacto
        for app in self.apps:
            if app.name.lower() == name_lower:
                return app

        # Segundo: intentar con variaciones comunes
        for app in self.apps:
            test_name = app.name.lower()
            if name_lower in test_name or test_name in name_lower:
                return app

        # Tercero: buscar en exec (el nombre del binario)
        for app in self.apps:
            exec_name = os.path.basename(app.exec.split()[0]).lower()
            if name_lower == exec_name or name_lower in exec_name:
                return app

        return None

    def search(self, query: str, limit: int = 10) -> List[AppInfo]:
        """
        Búsqueda fuzzy por nombre, descripción o categorías
        Args:
            query: Término de búsqueda
            limit: Máximo resultados (default 10)
        Returns:
            Lista de AppInfo ordenada por relevancia
        """
        if not self._is_loaded:
            self.load_cache()

        query_lower = query.strip().lower()
        results: List[tuple[float, AppInfo]] = []

        for app in self.apps:
            score = 0.0

            # Nombre
            name_ratio = SequenceMatcher(None, query_lower, app.name.lower()).ratio()
            score = max(score, name_ratio * 2.0)

            # Exec (nombre del programa)
            if app.exec:
                exec_name = os.path.basename(app.exec.split()[0]).lower()
                exec_ratio = SequenceMatcher(None, query_lower, exec_name).ratio()
                score = max(score, exec_ratio * 1.8)

            # Comment
            if app.comment:
                comment_ratio = SequenceMatcher(None, query_lower, app.comment.lower()).ratio()
                score = max(score, comment_ratio * 1.2)

            # Categories
            for cat in app.categories:
                cat_ratio = SequenceMatcher(None, query_lower, cat.lower()).ratio()
                score = max(score, cat_ratio * 0.8)

            if score > 0.2:  # Umbral mínimo de relevancia
                results.append((score, app))

        # Ordenar por score
        results.sort(key=lambda x: x[0], reverse=True)

        return [app for _, app in results[:limit]]

    def search_by_category(self, category: str) -> List[AppInfo]:
        """
        Buscar apps por categoría exacta o parcial
        Args:
            category: Nombre de categoría freedesktop (ej: 'Development', 'Network')
        Returns:
            Lista de AppInfo
        """
        if not self._is_loaded:
            self.load_cache()

        category_lower = category.lower()
        results: List[AppInfo] = []

        for app in self.apps:
            if any(category_lower == cat.lower() for cat in app.categories):
                results.append(app)
            elif any(category_lower in cat.lower() for cat in app.categories):
                results.append(app)

        results.sort(key=lambda app: app.name.lower())
        return results

    def get_all_categories(self) -> List[str]:
        """Devuelve lista de todas las categorías registradas"""
        if not self._is_loaded:
            self.load_cache()

        categories = set()
        for app in self.apps:
            categories.update(app.categories)

        return sorted(list(categories))

    def get_by_section(self, section: str) -> List[AppInfo]:
        """
        Devuelve apps de una sección específica
        Args:
            section: 'local', 'system', 'flatpak', 'snap'
        """
        if not self._is_loaded:
            self.load_cache()

        results = [app for app in self.apps if app.section == section]
        results.sort(key=lambda app: app.name.lower())
        return results


def test_database():
    """Test rápido del motor"""
    db = AppDatabase()

    print("\n[AppDB] 📡 Iniciando test de base de datos...\n")

    # Escaneo
    apps = db.scan()
    print(f"\n[AppDB] ✅ {len(apps)} aplicaciones encontradas\n")

    # Búsqueda exacta
    print("\n[AppDB] 🔍 Búsqueda exacta: 'firefox'...")
    firefox = db.find_exact("firefox")
    if firefox:
        print(f"✅ Encontrado: {firefox.name} → {firefox.exec}")
    else:
        print("❌ No encontrado")

    # Búsqueda fuzzy
    print("\n[AppDB] 🔍 Búsqueda fuzzy: 'edición de fotos'...")
    results = db.search("edición de fotos", limit=5)
    for app in results:
        print(f"  • {app.name} ({', '.join(app.categories[:2])})")

    # Por categoría
    print("\n[AppDB] 🏷️ Categoría 'Development'...")
    dev_apps = db.search_by_category("Development")
    print(f"  {len(dev_apps)} aplicaciones de desarrollo encontradas")

    # Todas categorías
    print("\n[AppDB] 📋 Todas las categorías en el sistema:")
    for cat in db.get_all_categories()[:10]:
        print(f"  • {cat}")

    print("\n[AppDB] ✅ Test completado\n")


if __name__ == "__main__":
    test_database()
