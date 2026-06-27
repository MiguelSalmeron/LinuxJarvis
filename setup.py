#!/usr/bin/env python3
"""
JARVIS Setup & Integration Manager
Sistema de instalación y gestión desktop para MARK XXXIX
"""

import argparse
import subprocess
import sys
import shutil
from pathlib import Path
from typing import Optional


def get_base_dir() -> Path:
    """Devuelve el directorio base del proyecto"""
    return Path(__file__).resolve().parent


def install_desktop_entry(base_dir: Path) -> bool:
    """
    Instala el .desktop entry del usuario para que JARVIS aparezca en el menú de aplicaciones.
    """
    print("📦 Instalando entrada de escritorio JARVIS...")

    desktop_files_dir = Path.home() / ".local" / "share" / "applications"
    desktop_files_dir.mkdir(parents=True, exist_ok=True)

    source = base_dir / "jarvis.desktop"
    dest = desktop_files_dir / "jarvis.desktop"

    if not source.exists():
        print(f"❌ Error: no se encuentra {source}")
        return False

    # Leer template y reemplazar %k con ruta base
    desktop_content = source.read_text(encoding="utf-8")
    desktop_content = desktop_content.replace("%k", str(base_dir))

    try:
        dest.write_text(desktop_content, encoding="utf-8")
        print(f"✅ Entrada instalada: {dest}")
    except Exception as e:
        print(f"❌ Error escribiendo {dest}: {e}")
        return False

    # Actualizar database de aplicaciones del sistema
    try:
        subprocess.run(["update-desktop-database", str(desktop_files_dir)],
                       check=True, capture_output=True)
        print("✅ Base de datos de aplicaciones actualizada")
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"⚠️  Advertencia: update-desktop-database falló o no está instalado: {e}")

    return True


def uninstall_desktop_entry() -> bool:
    """Desinstala el .desktop entry"""
    print("🗑️  Desinstalando entrada de escritorio...")
    dest = Path.home() / ".local" / "share" / "applications" / "jarvis.desktop"

    if dest.exists():
        try:
            dest.unlink()
            print(f"✅ Eliminado: {dest}")
        except Exception as e:
            print(f"❌ Error eliminando {dest}: {e}")
            return False
    else:
        print("ℹ️  No existe instalación previa")

    # Actualizar database
    try:
        desktop_files_dir = Path.home() / ".local" / "share" / "applications"
        subprocess.run(["update-desktop-database", str(desktop_files_dir)],
                       check=True, capture_output=True)
    except Exception:
        pass

    return True


def enable_autostart(base_dir: Path) -> bool:
    """Activa el inicio automático al iniciar sesión"""
    print("🔄 Activando autostart...")

    autostart_dir = Path.home() / ".config" / "autostart"
    autostart_dir.mkdir(parents=True, exist_ok=True)

    desktop_entry = autostart_dir / "jarvis.desktop"

    # Usar contenido limpio (sin %k) ya que el autostart no necesita Path
    source = base_dir / "jarvis.desktop"
    if not source.exists():
        print(f"❌ Error: no se encuentra {source}")
        return False

    content = source.read_text(encoding="utf-8")
    # Reemplazar %k por ruta base en Exec
    content = content.replace("%k", str(base_dir))

    try:
        desktop_entry.write_text(content, encoding="utf-8")
        print(f"✅ Autostart activado: {desktop_entry}")
    except Exception as e:
        print(f"❌ Error escribiendo {desktop_entry}: {e}")
        return False

    return True


def disable_autostart() -> bool:
    """Desactiva el inicio automático"""
    print("⏹️ Desactivando autostart...")
    desktop_entry = Path.home() / ".config" / "autostart" / "jarvis.desktop"

    if desktop_entry.exists():
        try:
            desktop_entry.unlink()
            print(f"✅ Eliminado: {desktop_entry}")
        except Exception as e:
            print(f"❌ Error eliminando {desktop_entry}: {e}")
            return False
    else:
        print("ℹ️  Autostart no está activo")

    return True


def install_requirements() -> bool:
    """Instala dependencias de Python"""
    print("📦 Instalando requisitos...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
                       check=True)
        print("✅ Requisitos instalados")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error instalando requisitos: {e}")
        return False


def install_playwright() -> bool:
    """Instala navegadores de Playwright"""
    print("🎭 Instalando navegadores de Playwright...")

    try:
        subprocess.run([sys.executable, "-m", "playwright", "install"],
                       check=True)
        print("✅ Playwright instalado")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ Error instalando playwright: {e}")
        return False


def check_plank() -> bool:
    """Verifica si Plank está instalado"""
    if not shutil.which("plank"):
        print("⚠️  Plank no está instalado o no está en PATH")
        print("   Para usar JARVIS con el dock, instala Plank:")
        print("   $ sudo apt install plank")
        return False
    return True


def status():
    """Muestra el estado actual de la integración"""
    print("\n📊 ESTADO DE INTEGRACIÓN JARVIS")
    print("─" * 40)

    # Desktop entry
    desktop = Path.home() / ".local" / "share" / "applications" / "jarvis.desktop"
    if desktop.exists():
        print(f"✅ Desktop entry: {desktop}")
    else:
        print("⭕ Desktop entry: NO INSTALADO")

    # Autostart
    autostart = Path.home() / ".config" / "autostart" / "jarvis.desktop"
    if autostart.exists():
        print(f"✅ Autostart: ACTIVADO")
    else:
        print("⭕ Autostart: DESACTIVADO")

    # Plank
    plank_path = shutil.which("plank")
    if plank_path:
        print(f"✅ Plank dock: {plank_path}")
    else:
        print("⭕ Plank dock: NO INSTALADO")

    # Plank launchers dir
    launchers = Path.home() / ".config" / "plank" / "dock1" / "launchers"
    if launchers.exists():
        have_items = len(list(launchers.glob("*.dockitem")))
        print(f"✅ Plank launchers: {have_items} items")
    else:
        print("⭕ Plank launchers: directorio no existe")

    print()


def main():
    parser = argparse.ArgumentParser(
        description="JARVIS Setup & Integration Manager"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--install-desktop",
        action="store_true",
        help="Instalar la entrada de escritorio (.desktop) en el menú"
    )
    group.add_argument(
        "--remove-desktop",
        action="store_true",
        help="Desinstalar la entrada de escritorio"
    )
    group.add_argument(
        "--enable-autostart",
        action="store_true",
        help="Habilitar inicio automático con la sesión"
    )
    group.add_argument(
        "--disable-autostart",
        action="store_true",
        help="Deshabilitar inicio automático"
    )
    parser.add_argument(
        "--basic",
        action="store_true",
        help="Realiza instalación básica (requisitos + playwright)"
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Instalación completa: requisitos + playwright + desktop + autostart"
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Mostrar estado de la integración"
    )

    args = parser.parse_args()

    base_dir = get_base_dir()

    # Mostrar estado
    if args.status:
        status()
        return 0

    # Modos combinados
    if args.full:
        print("🚀 Instalando JARVIS completamente...\n")
        ok = True
        ok &= install_requirements()
        ok &= install_playwright()
        ok &= install_desktop_entry(base_dir)
        ok &= enable_autostart(base_dir)
        ok &= check_plank()
        if ok:
            print("\n✅ Instalación completa exitosa!")
            print("🎤 Puedes iniciar JARVIS desde el menú ahora")
        return 0 if ok else 1

    # Operaciones individuales
    if args.basic:
        ok = install_requirements() and install_playwright()
        return 0 if ok else 1

    if args.install_desktop:
        ok = install_desktop_entry(base_dir)
        return 0 if ok else 1

    if args.remove_desktop:
        ok = uninstall_desktop_entry()
        return 0 if ok else 1

    if args.enable_autostart:
        ok = enable_autostart(base_dir)
        return 0 if ok else 1

    if args.disable_autostart:
        ok = disable_autostart()
        return 0 if ok else 1

    # Sin flags: mostrar ayuda
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())


