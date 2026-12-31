"""Lo que cambia entre Linux, Windows y macOS."""
import os
import sys

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
CASA = os.path.expanduser("~")

if WINDOWS:
    _base = os.path.join(os.environ.get("APPDATA") or os.path.join(CASA, "AppData", "Roaming"), "Trazo")
    _local = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.join(CASA, "AppData", "Local"), "Trazo")
    DIR_CONF, DIR_DATOS, DIR_AUTO = _base, _base, os.path.join(_local, "recuperacion")
elif MAC:
    _base = os.path.join(CASA, "Library", "Application Support", "Trazo")
    DIR_CONF, DIR_DATOS, DIR_AUTO = _base, _base, os.path.join(_base, "recuperacion")
else:
    _xdg = lambda var, defecto: os.path.join(os.environ.get(var) or os.path.join(CASA, defecto), "trazo")
    DIR_CONF = _xdg("XDG_CONFIG_HOME", ".config")
    DIR_DATOS = _xdg("XDG_DATA_HOME", ".local/share")
    DIR_AUTO = _xdg("XDG_STATE_HOME", ".local/state")


def teclas(texto):
    """En macOS, Qt convierte Ctrl en ⌘: los textos de ayuda deben decir lo mismo."""
    return texto.replace("Ctrl+", "⌘").replace("Shift+", "⇧") if MAC else texto


def bajar_prioridad():
    try:
        os.nice(5)
    except (AttributeError, OSError):     # no existe en Windows
        pass
