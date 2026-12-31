"""Comprueba el programa ya empaquetado: que abra, dibuje un PDF en su proceso aparte y lo exporte."""
import os
import subprocess
import sys

raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
exe = {"win32": "Trazo/Trazo.exe", "darwin": "Trazo.app/Contents/MacOS/Trazo"}.get(sys.platform, "Trazo/Trazo")
salida = os.path.join(raiz, "dist", "autoprueba.txt")
if os.path.exists(salida):
    os.unlink(salida)
r = subprocess.run([os.path.join(raiz, "dist", *exe.split("/")), "--autoprueba", salida], timeout=120)
texto = open(salida, encoding="utf-8").read() if os.path.exists(salida) else "no escribió nada"
print("código", r.returncode, "·", texto)
sys.exit(r.returncode or texto != "bien")
