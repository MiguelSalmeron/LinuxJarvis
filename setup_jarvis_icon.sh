#!/usr/bin/env bash

# =============================================================================
# JARVIS Icon Setup Script for Linux Mint
# Configura el icono SVG para la aplicación JARVIS en el dock Plank
# =============================================================================

set -e  # Salir en cualquier error

# Colores para output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Función de logging
log() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1"
    exit 1
}

# Directorios
DESCARGAS_DIR="$HOME/Descargas"
ICONS_DIR="$HOME/.local/share/icons"
APPLICATIONS_USER="$HOME/.local/share/applications"
APPLICATIONS_SYSTEM="/usr/share/applications"

# =============================================================================
# 1. Buscar archivo SVG más reciente con "jarvis" en el nombre
# =============================================================================

log "Buscando archivo SVG con 'jarvis' en ~/Descargas..."

# Buscar el SVG más reciente con "jarvis" en el nombre
JARVIS_SVG=$(find "$DESCARGAS_DIR" -maxdepth 1 -name "*jarvis*.svg" -type f 2>/dev/null | sort -V | tail -n 1)

if [[ -z "$JARVIS_SVG" ]]; then
    error "No se encontró ningún archivo SVG con 'jarvis' en ~/Descargas"
fi

log "Archivo encontrado: $JARVIS_SVG"

# =============================================================================
# 2. Verificar si es un archivo SVG válido
# =============================================================================

if ! file "$JARVIS_SVG" | grep -qi "svg\|xml"; then
    error "El archivo no parece ser un SVG válido"
fi

log "✓ Archivo SVG válido confirmado"

# =============================================================================
# 3. Crear directorio de iconos si no existe
# =============================================================================

if [[ ! -d "$ICONS_DIR" ]]; then
    log "Creando directorio de iconos: $ICONS_DIR"
    mkdir -p "$ICONS_DIR"
fi

# =============================================================================
# 4. Copiar y renombrar el icono
# =============================================================================

ICON_TARGET="$ICONS_DIR/jarvis-icon.svg"

log "Copiando icono a: $ICON_TARGET"
cp "$JARVIS_SVG" "$ICON_TARGET"

# Verificar que se copió correctamente
if [[ ! -f "$ICON_TARGET" ]]; then
    error "Error al copiar el icono"
fi

log "✓ Icono copiado exitosamente"

# =============================================================================
# 5. Buscar archivo .desktop de JARVIS
# =============================================================================

JARVIS_DESKTOP=""

log "Buscando archivo .desktop de JARVIS..."

# Primero buscar en ~/.local/share/applications
if [[ -f "$APPLICATIONS_USER/jarvis.desktop" ]]; then
    JARVIS_DESKTOP="$APPLICATIONS_USER/jarvis.desktop"
    log "Encontrado en el directorio del usuario"
elif [[ -f "$APPLICATIONS_USER/jarvis-mark-xxxix.desktop" ]]; then
    JARVIS_DESKTOP="$APPLICATIONS_USER/jarvis-mark-xxxix.desktop"
    log "Encontrado (nombre alternativo) en el directorio del usuario"
elif [[ -f "$APPLICATIONS_USER/mark-xxxix.desktop" ]]; then
    JARVIS_DESKTOP="$APPLICATIONS_USER/mark-xxxix.desktop"
    log "Encontrado (nombre alternativo) en el directorio del usuario"
else
    # Buscar en /usr/share/applications
    log "Buscando en $APPLICATIONS_SYSTEM..."
    FOUND=$(find "$APPLICATIONS_SYSTEM" -maxdepth 1 -name "*jarvis*.desktop" -o -name "*mark-xxxix*.desktop" 2>/dev/null | head -n 1)
    if [[ -n "$FOUND" ]]; then
        JARVIS_DESKTOP="$FOUND"
        log "Encontrado en el directorio del sistema"
    fi
fi

if [[ -z "$JARVIS_DESKTOP" ]]; then
    error "No se encontró archivo .desktop de JARVIS en ninguna ubicación"
fi

log "Archivo .desktop: $JARVIS_DESKTOP"

# =============================================================================
# 6. Hacer backup del archivo .desktop
# =============================================================================

BACKUP_FILE="${JARVIS_DESKTOP}.backup-$(date +%Y%m%d-%H%M%S)"
log "Creando backup: $BACKUP_FILE"
cp "$JARVIS_DESKTOP" "$BACKUP_FILE"

# =============================================================================
# 7. Verificar si la línea Icon= ya existe
# =============================================================================

if grep -q "^Icon=" "$JARVIS_DESKTOP"; then
    log "Línea Icon= encontrada, actualizando..."
    # Usar sed para reemplazar la línea Icon=
    sed -i "s|^Icon=.*|Icon=$ICON_TARGET|" "$JARVIS_DESKTOP"
    log "✓ Icono actualizado"
else
    log "Agregando línea Icon=..."
    # Buscar la primera línea vacía después de [Desktop Entry] y agregar ahí
    sed -i "/\[Desktop Entry\]/a Icon=$ICON_TARGET" "$JARVIS_DESKTOP"
    log "✓ Icono agregado"
fi

# =============================================================================
# 8. Verificar cambios
# =============================================================================

if grep -q "Icon=$ICON_TARGET" "$JARVIS_DESKTOP"; then
    log "✓ Icono correctamente configurado en el archivo .desktop"
else
    error "No se pudo configurar el icono en el archivo .desktop"
fi

# =============================================================================
# 9. Reiniciar Plank para aplicar cambios
# =============================================================================

log "Reiniciando Plank..."

# Obtener PID de Plank si está corriendo
PLANK_PID=$(pgrep -f "^plank$" 2>/dev/null || echo "")

if [[ -n "$PLANK_PID" ]]; then
    log "Deteniendo Plank (PID: $PLANK_PID)"
    kill "$PLANK_PID"
    sleep 1
fi

# Iniciar Plank de nuevo
log "Iniciando Plank"
nohup plank >/dev/null 2>&1 &

sleep 2

# Verificar que Plank está corriendo
if pgrep -f "^plank$" > /dev/null; then
    log "✓ Plank reiniciado exitosamente"
else
    warn "⚠ No se pudo verificar que Plank se reinició"
fi

# =============================================================================
# 10. Actualizar base de datos de aplicaciones
# =============================================================================

log "Actualizando base de datos de aplicaciones..."
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPLICATIONS_USER"
    log "✓ Base de datos actualizada"
else
    warn "update-desktop-database no encontrado"
fi

# =============================================================================
# Fin
# =============================================================================

log "✅ Configuración completa!"
echo ""
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "Icono:    $ICON_TARGET"
echo -e "Desktop:  $JARVIS_DESKTOP"
echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
log "El icono de JARVIS debería aparecer ahora en Plank"
log "Si no lo ves, cierra sesión y vuelve a abrir"
