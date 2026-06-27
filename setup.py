#!/usr/bin/env python3
"""
JARVIS Setup & Integration Manager
Sistema de instalación y gestión desktop para MARK XXXIX
"""

import argparse
import json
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


def configure_templates(base_dir: Path) -> bool:
    """Prepara archivos de configuración e interactúa con el usuario para establecer la clave API"""
    print("⚙️  Configurando plantillas y entornos de J.A.R.V.I.S...")
    
    config_dir = base_dir / "config"
    memory_dir = base_dir / "memory"
    
    api_key_json = config_dir / "api_keys.json"
    api_key_json_example = config_dir / "api_keys.json.example"
    
    long_term_json = memory_dir / "long_term.json"
    long_term_json_example = memory_dir / "long_term.json.example"
    
    env_file = base_dir / ".env"
    env_file_example = base_dir / ".env.example"
    
    # 1. Copiar api_keys.json
    copied_api = False
    if not api_key_json.exists() and api_key_json_example.exists():
        try:
            shutil.copy(api_key_json_example, api_key_json)
            print(f"✅ Creado: {api_key_json} (desde plantilla)")
            copied_api = True
        except Exception as e:
            print(f"❌ Error al copiar api_keys.json: {e}")
            
    # 2. Copiar long_term.json
    if not long_term_json.exists() and long_term_json_example.exists():
        try:
            shutil.copy(long_term_json_example, long_term_json)
            print(f"✅ Creado: {long_term_json} (desde plantilla)")
        except Exception as e:
            print(f"❌ Error al copiar long_term.json: {e}")
            
    # 3. Copiar .env
    if not env_file.exists() and env_file_example.exists():
        try:
            shutil.copy(env_file_example, env_file)
            print(f"✅ Creado: {env_file} (desde plantilla)")
        except Exception as e:
            print(f"❌ Error al copiar .env: {e}")

    # 4. Configuración interactiva de la clave API
    has_placeholder = False
    if api_key_json.exists():
        try:
            data = json.loads(api_key_json.read_text(encoding="utf-8"))
            if data.get("gemini_api_key") == "YOUR_GEMINI_API_KEY_HERE":
                has_placeholder = True
        except Exception:
            pass
            
    if copied_api or has_placeholder:
        print("\n🎤 J.A.R.V.I.S. requiere una clave de API de Google Gemini para funcionar.")
        print("💡 Puedes obtener una gratuita en: https://aistudio.google.com/")
        try:
            resp = input("🔑 ¿Deseas ingresar tu clave de API de Gemini ahora mismo? (s/n): ").strip().lower()
            if resp in ("s", "si", "yes", "y"):
                key = input("👉 Ingresa tu Gemini API Key (ej. AIzaSy...): ").strip()
                if key:
                    # Guardar en api_keys.json
                    try:
                        data = json.loads(api_key_json.read_text(encoding="utf-8"))
                        data["gemini_api_key"] = key
                        api_key_json.write_text(json.dumps(data, indent=4), encoding="utf-8")
                        print("✅ Clave de API guardada exitosamente en config/api_keys.json")
                    except Exception as e:
                        print(f"❌ Error guardando clave en api_keys.json: {e}")
                        
                    # Guardar en .env
                    if env_file.exists():
                        try:
                            content = env_file.read_text(encoding="utf-8")
                            content = content.replace("GEMINI_API_KEY=YOUR_GEMINI_API_KEY_HERE", f"GEMINI_API_KEY={key}")
                            env_file.write_text(content, encoding="utf-8")
                            print("✅ Clave de API guardada exitosamente en .env")
                        except Exception as e:
                            print(f"❌ Error guardando clave en .env: {e}")
                else:
                    print("⚠️  No ingresaste ninguna clave. Deberás configurarla manualmente más tarde.")
            else:
                print("ℹ️  Entendido. Puedes configurar tu clave de API manualmente más tarde.")
        except (KeyboardInterrupt, EOFError):
            print("\n⚠️  Configuración de clave cancelada.")
            
    print()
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
    parser.add_argument(
        "--configure",
        action="store_true",
        help="Prepara los archivos de configuración (.env, api_keys, long_term) de forma interactiva"
    )

    args = parser.parse_args()

    base_dir = get_base_dir()

    # Operación de configuración interactiva
    if args.configure:
        configure_templates(base_dir)
        return 0

    # Mostrar estado
    if args.status:
        status()
        return 0

    # Modos combinados
    if args.full:
        print("🚀 Instalando JARVIS completamente...\n")
        configure_templates(base_dir)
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
        configure_templates(base_dir)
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
    print("\n👉 Sugerencia: Ejecuta 'python setup.py --configure' para preparar tus archivos de configuración e ingresar tu clave API de Gemini de forma interactiva.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())


