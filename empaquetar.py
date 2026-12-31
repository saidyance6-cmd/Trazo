"""Crea el programa listo para usar en el sistema donde se ejecuta (carpeta dist/).
Necesita:  pip install . pyinstaller pillow"""
import os
import shutil
import subprocess
import sys

raiz = os.path.dirname(os.path.abspath(__file__))
os.chdir(raiz)
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "Trazo",
       "--icon", os.path.join("recursos", "trazo.png"), "--add-data", os.path.join("trazo", "trazo.svg") + os.pathsep + "trazo",
       "--hidden-import", "pikepdf", "--osx-bundle-identifier", "io.github.trazo"]
for m in ("tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtWebEngineCore", "PySide6.QtTest"):
    cmd += ["--exclude-module", m]
subprocess.run(cmd + ["iniciar.py"], check=True)
sis = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
if sis == "macOS":      # ditto conserva los enlaces y la firma de la app
    subprocess.run(["ditto", "-c", "-k", "--keepParent", "dist/Trazo.app", f"dist/Trazo-{sis}.zip"], check=True)
else:
    shutil.make_archive(f"dist/Trazo-{sis}", "zip" if sis == "Windows" else "gztar", "dist", "Trazo")
print("Listo en dist/")
