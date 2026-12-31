"""Simulacro con tiempo: lleva el reloj, el tiempo por problema y el historial."""
import json
import os
import time

from .plataforma import DIR_DATOS

ARCHIVO = os.path.join(DIR_DATOS, "simulacros.json")


def mmss(s):
    s = max(0, int(s))
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60:02}:{s % 60:02}"


class Simulacro:
    def __init__(self, archivo, minutos, primero, ultimo, reloj=time.monotonic):
        self.reloj, self.total = reloj, minutos * 60
        self.probs = {n: dict(seg=0.0, estado="pendiente", nota="", pag=None) for n in range(primero, ultimo + 1)}
        self.actual, self.usado, self.pausado, self.fin = primero, 0.0, False, False
        self.t = reloj()
        self.datos = dict(id=time.time(), fecha=time.strftime("%Y-%m-%d %H:%M"), archivo=archivo, minutos=minutos)

    def avanzar(self):
        """Suma lo transcurrido al total y al problema en curso."""
        ahora = self.reloj()
        d, self.t = ahora - self.t, ahora
        if not self.pausado and not self.fin:
            d = min(d, self.total - self.usado)
            self.usado += d
            self.probs[self.actual]["seg"] += d
        return self.total - self.usado

    def pausar(self):
        self.avanzar()
        self.pausado = not self.pausado

    def marcar(self, estado, pag):
        """estado: hecho o saltado. Pasa al siguiente; False si ya no queda ninguno."""
        self.avanzar()
        p = self.probs[self.actual]
        p["estado"], p["pag"] = estado, pag
        orden = list(self.probs)
        i = orden.index(self.actual)
        resto = orden[i + 1:] + orden[:i]
        sig = [n for n in resto if self.probs[n]["estado"] == "pendiente"] or [n for n in resto if self.probs[n]["estado"] == "saltado"]
        if not sig:
            return estado != "hecho"           # queda solo este, saltado: se sigue en él
        self.actual = sig[0]
        return True

    def terminar(self, pag):
        self.avanzar()
        self.fin = True
        p = self.probs[self.actual]
        if p["pag"] is None and p["seg"] > 5:
            p["pag"] = pag

    def registro(self):
        return {**self.datos, "usado": round(self.usado),
                "problemas": {str(n): {**p, "seg": round(p["seg"])} for n, p in self.probs.items()}}


def leer():
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        # no se pisa un historial dañado: se aparta
        try:
            os.replace(ARCHIVO, ARCHIVO + ".dañado")
        except OSError:
            pass
        return []


def guardar(reg):
    """Agrega o actualiza un simulacro del historial."""
    l = [r for r in leer() if r["id"] != reg["id"]] + [reg]
    l.sort(key=lambda r: r["id"])
    os.makedirs(os.path.dirname(ARCHIVO), exist_ok=True)
    with open(ARCHIVO + ".tmp", "w", encoding="utf-8") as f:
        json.dump(l, f, ensure_ascii=False, indent=1)
    os.replace(ARCHIVO + ".tmp", ARCHIVO)


def por_repetir(lista):
    """Problemas cuyo último resultado fue mal, con duda o sin resolver: [(archivo, n, motivo, pag)]."""
    base = lambda a: os.path.splitext(a)[0].removesuffix(" (Trazo)")   # el PDF y su .xopp son el mismo libro
    ult = {}
    for r in lista:
        for n, p in r["problemas"].items():
            m = p["nota"] or ("sin resolver" if p["estado"] != "hecho" else "")
            if m:
                ult[(base(r["archivo"]), int(n))] = (r["archivo"], m, p["pag"])
    return [(a, n, m, g) for (_, n), (a, m, g) in sorted(ult.items()) if m != "bien"]
