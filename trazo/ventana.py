"""Trazo: apuntes a mano sobre PDF, con la cara de Serpantinum."""
import glob
import hashlib
import json
import math
import multiprocessing
import os
import re
import sys
import threading
import time
import uuid
from bisect import bisect_right
from collections import OrderedDict
from functools import lru_cache

from PySide6.QtCore import (QByteArray, QEvent, QFileSystemWatcher, QLockFile, QObject, QPoint, QPointF, QRect, QRectF,
                            QSize, QStandardPaths, QSysInfo, Qt, QTimer, Signal)
from PySide6.QtGui import (QAction, QFontMetrics, QFontMetricsF, QColor, QConicalGradient, QCursor, QFont, QFontDatabase, QIcon, QImage, QKeySequence, QPainter,
                           QPainterPath, QInputDevice, QPen, QPixmap, QPointingDevice, QShortcut)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QApplication, QBoxLayout, QColorDialog,
                               QFileDialog, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
                               QGridLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from . import formas, idioma, motor, simulacro
from .documento import Documento, Otro, Trazo, color_xopp, limpiar, nueva_imagen, nuevo_texto, pagina_nueva, sin_trazo
from .idioma import tr
from .formas import puntos_elipse, puntos_flecha, reconocer
from .noche import color_noche
from .plataforma import CASA, DIR_AUTO, DIR_CONF, MAC, WINDOWS, teclas

LIMITE_RAM = 160 * 1024 * 1024        # tope para páginas del PDF ya dibujadas
AQUI = os.path.dirname(os.path.abspath(__file__))
SERP_COLORES = os.path.join(CASA, ".local/state/serpantinum/qs_colors.json")
SERP_AJUSTES = os.path.join(CASA, ".config/serpantinum/settings.json")


# ---------------------------------------------------------------- tema
def _paleta(base, mantle, surf0, surf2, texto, sub, acento):
    return dict(base=base, mantle=mantle, surface0=surf0, surface1=surf0, surface2=surf2, text=texto, subtext1=sub,
                mauve=acento, icono=acento)


PALETAS = {
    "Brasa": _paleta("#0f0b08", "#1b1410", "#261b14", "#3d2a1d", "#f5e8dd", "#a38a78", "#ff8a3d"),
    "Nord": _paleta("#242933", "#2e3440", "#3b4252", "#4c566a", "#eceff4", "#a3adbf", "#88c0d0"),
    "Catppuccin": _paleta("#11111b", "#1e1e2e", "#313244", "#45475a", "#cdd6f4", "#9399b2", "#f5c2e7"),
    "Gruvbox": _paleta("#1d2021", "#282828", "#3c3836", "#504945", "#ebdbb2", "#a89984", "#fabd2f"),
    "Dracula": _paleta("#191a21", "#282a36", "#343746", "#4d5066", "#f8f8f2", "#9aa3c7", "#ff79c6"),
    "Bosque": _paleta("#0b120e", "#132019", "#1b2d23", "#2b4637", "#e2f1e7", "#86a593", "#6fdc9c"),
    "Claro": _paleta("#d9dbe3", "#f4f5fa", "#e6e8f0", "#cfd3e0", "#2b2f3f", "#7b8196", "#3f5bd9"),
}


def paleta_de(acento):
    """Una paleta oscura completa a partir de un solo color."""
    q = QColor(acento)
    h, sa = max(q.hsvHueF(), 0), q.hsvSaturationF()
    f = lambda s, v: QColor.fromHsvF(h, s * min(1, sa * 1.6), v).name()
    if q.valueF() < 0.6:
        q = QColor.fromHsvF(h, sa * 0.8, 0.85)
    return _paleta(f(.3, .06), f(.28, .12), f(.26, .17), f(.25, .26), f(.06, .94), f(.15, .62), q.name())


class Tema(QObject):
    """Lee la paleta de Serpantinum y la sigue cuando cambias de fondo."""
    cambio = Signal()

    def __init__(self):
        super().__init__()
        self.c = dict(base="#100d12", mantle="#1d1a20", crust="#151218", text="#e7e0e8", subtext0="#cbc4cf",
                      subtext1="#958e99", surface0="#211e24", surface1="#2c292f", surface2="#37333a",
                      mauve="#d6bbfb", red="#ffb4ab", peach="#f2b7c2")
        self.serp, self.nombre, self.acento = dict(self.c), "Serpantinum", "#ff8a3d"
        self.hay_serp = os.path.exists(SERP_COLORES)
        self.radio, self.fuente, self.opacidad = 10, self._fuente("CaskaydiaCove NFP"), 0.7
        self.vig = QFileSystemWatcher(self)
        self.espera = QTimer(self, singleShot=True, interval=250, timeout=self._releer)
        self.vig.fileChanged.connect(lambda _: self.espera.start())
        self.vig.directoryChanged.connect(lambda _: self.espera.start())
        self._releer()

    @staticmethod
    def _fuente(nombre):
        """La pedida si está instalada; si no, la del sistema."""
        return nombre if nombre in QFontDatabase.families() else QFontDatabase.systemFont(QFontDatabase.GeneralFont).family()

    def _releer(self):
        antes = (dict(self.c), dict(self.serp), self.radio, self.fuente)
        try:
            with open(SERP_COLORES, encoding="utf-8") as f:
                self.serp.update({k: v for k, v in json.load(f).items() if QColor(v).isValid()})
        except (OSError, ValueError):
            pass
        try:
            with open(SERP_AJUSTES, encoding="utf-8") as f:
                d = json.load(f)
            self.radio = int(d["theme"].get("borderRadius", 10))
            self.fuente = self._fuente(d["theme"].get("fontFamily"))
            self.opacidad = d.get("bar", {}).get("opacity", 70) / 100
        except (OSError, ValueError, KeyError, TypeError):
            pass
        rutas = [r for r in (SERP_COLORES, SERP_AJUSTES) if os.path.exists(r)]
        faltan = [r for r in rutas if r not in self.vig.files()]
        if faltan:
            self.vig.addPaths(faltan)
        self._armar()
        if antes != (self.c, self.serp, self.radio, self.fuente):
            self.cambio.emit()

    def _armar(self):
        extra = {} if self.nombre == "Serpantinum" else paleta_de(self.acento) if self.nombre == "propio" else PALETAS[self.nombre]
        self.c = {**self.serp, "icono": self.serp["text"], **extra}

    def poner(self, nombre, acento=None):
        """Cambia los colores de botones y barras. Las páginas no dependen de esto."""
        self.nombre = nombre if nombre in PALETAS or nombre == "propio" else "Serpantinum"
        self.acento = acento or self.acento
        self._armar()
        self.cambio.emit()

    def noche(self):
        """Papel y tinta del modo noche: siempre los de Serpantinum, sea cual sea la paleta."""
        return tuple(QColor(self.serp[k]).getRgb()[:3] for k in ("base", "text"))

    def __getitem__(self, k):
        return QColor(self.c[k])

    def qss(self):
        c = self.c
        return f"""
        QWidget {{ font-family: '{self.fuente}'; font-size: 12px; color: {c['text']}; }}
        QMainWindow, QDialog, QMessageBox {{ background: {c['base']}; }}
        QMenu {{ background: {c['mantle']}; border: 1px solid {c['surface2']}; border-radius: {self.radio}px; padding: 6px; }}
        QMenu::item {{ padding: 7px 22px 7px 14px; border-radius: {max(self.radio - 4, 2)}px; }}
        QMenu::item:selected {{ background: {c['mauve']}; color: {c['base']}; }}
        QMenu::item:disabled {{ color: {c['subtext1']}; }}
        QMenu::separator {{ height: 1px; background: {c['surface2']}; margin: 5px 8px; }}
        QToolTip {{ background: {c['mantle']}; color: {c['text']}; border: 1px solid {c['surface2']}; padding: 5px; }}
        QScrollBar {{ background: transparent; border: none; margin: 0; }}
        QScrollBar:vertical {{ width: 9px; }} QScrollBar:horizontal {{ height: 9px; }}
        QScrollBar::handle {{ background: {c['surface2']}; border-radius: 4px; min-height: 36px; min-width: 36px; }}
        QScrollBar::handle:hover {{ background: {c['mauve']}; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
        QPushButton {{ background: {c['surface1']}; border: none; border-radius: {self.radio}px; padding: 7px 16px; }}
        QPushButton:hover, QPushButton:default {{ background: {c['mauve']}; color: {c['base']}; }}
        QLineEdit, QSpinBox {{ background: {c['surface0']}; border: 1px solid {c['surface2']}; border-radius: 6px; padding: 5px; }}
        """


ICONOS = {
    "lapiz": '<path d="M4 20l1-4.5L16.5 4a2 2 0 0 1 3 0l.5.5a2 2 0 0 1 0 3L8.500 19z"/><path d="M14.500 6l3.500 3.500"/>',
    "resaltador": '<path d="M9 11l-4 4v3h4l3-3"/><path d="M9 11l8-7 4 4-7 8z"/><path d="M4 21.500h16"/>',
    "borrador": '<path d="M8 20l-4.500-4.500a2 2 0 0 1 0-3L12 4a2 2 0 0 1 3 0l5 5a2 2 0 0 1 0 3l-8 8z"/><path d="M8 8.500l7.500 7.500M8 20h13"/>',
    "seleccion": '<path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M11 4h2M11 20h2M4 11v2M20 11v2"/>',
    "mano": '<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>',
    "figuras": '<circle cx="8" cy="8" r="5"/><path d="M12.500 20l4.500-9 4.500 9z"/><path d="M4 17l1 2 2 1-2 1-1 2-1-2-2-1 2-1z" transform="translate(1 -1)"/>',
    "linea": '<path d="M5 19L19 5"/>',
    "flecha": '<path d="M5 19L19 5M10 5h9v9"/>',
    "rect": '<rect x="4" y="6" width="16" height="12" rx="1"/>',
    "elipse": '<ellipse cx="12" cy="12" rx="9" ry="6.500"/>',
    "triangulo": '<path d="M12 4.500L21 19H3z"/>',
    "abrir": '<path d="M3 19V6a1 1 0 0 1 1-1h5l2 3h8a1 1 0 0 1 1 1v2M3 19l3-8h16l-3 8z"/>',
    "guardar": '<path d="M5 4h11l4 4v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
    "exportar": '<path d="M12 15V4M8 8l4-4 4 4M5 13v6h14v-6"/>',
    "deshacer": '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5 5 0 0 1 0 10H9"/>',
    "rehacer": '<path d="M16 5l4 4-4 4"/><path d="M20 9H10a5 5 0 0 0 0 10h5"/>',
    "menos": '<path d="M5 12h14"/>', "mas": '<path d="M5 12h14M12 5v14"/>',
    "pagina": '<path d="M6 3h8l4 4v14H6z"/><path d="M12 10v7M8.500 13.500h7"/>',
    "texto": '<path d="M5 7V5h14v2M12 5v14M9 19h6"/>',
    "luna": '<path d="M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500z"/>',
    "repaso": '<path d="M3 12s3.500-6 9-6c1.500 0 2.800.4 4 1M21 12s-3.500 6-9 6c-1.500 0-2.800-.4-4-1M5 20L19 4"/>',
    "crono": '<circle cx="12" cy="13.500" r="7.500"/><path d="M12 9.500v4l2.500 1.500M9.500 2.500h5M12 2.500V6M18.500 6l1.500 1.500"/>',
    "menu": '<path d="M5 7h14M5 12h14M5 17h14"/>',
}


@lru_cache(maxsize=256)
def _icono(nombre, color, lado, dpr):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.900" stroke-linecap="round" stroke-linejoin="round">{ICONOS[nombre]}</svg>')
    pm = QPixmap(round(lado * dpr), round(lado * dpr))
    pm.fill(Qt.transparent)
    g = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(g)
    g.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def icono(nombre, color, lado, dpr):
    return _icono(nombre, color.name(), lado, dpr)


# ---------------------------------------------------------------- PDF
class Renderizador(QObject):
    """Dibuja trozos del PDF en otro hilo y los guarda en una caché con tope de memoria."""
    listo = Signal()

    def __init__(self, limite=LIMITE_RAM):
        super().__init__()
        self.limite, self.usado = limite, 0
        self.cache = OrderedDict()
        self.cv = threading.Condition()
        self.ruta, self.pedidos, self.gen, self.fin, self.noche = None, [], 0, False, None
        self.en_curso, self.a_la_vista = None, set()
        self.hilo = threading.Thread(target=self._bucle, daemon=True)
        self.hilo.start()

    def abrir(self, ruta, noche=None):
        with self.cv:
            self.ruta, self.pedidos, self.noche = ruta, [], noche
            self.gen += 1
            self.cache.clear()
            self.usado = 0
            self.cv.notify()

    def cerrar(self):
        with self.cv:
            self.fin = True
            self.cv.notify()
        self.hilo.join(3)

    def dame(self, clave):
        with self.cv:
            im = self.cache.get(clave)
            if im is not None:
                self.cache.move_to_end(clave)
            return im

    def pedir(self, claves):
        """Solo importa lo que se ve ahora: lo pedido antes y no hecho se descarta."""
        with self.cv:
            self.a_la_vista = set(claves)
            self.pedidos = [k for k in dict.fromkeys(claves) if k not in self.cache and k != self.en_curso]
            if self.pedidos:
                self.cv.notify()

    def _arrancar(self, ruta, noche):
        ctx = multiprocessing.get_context("spawn")
        con, suya = ctx.Pipe()
        p = ctx.Process(target=motor.bucle, args=(suya, ruta, noche), daemon=True)
        p.start()
        suya.close()                        # si el proceso muere, recv avisa en vez de esperar
        p.con = con
        return p

    @staticmethod
    def _apagar(p):
        if p:
            p.kill()
            p.join()
            p.con.close()

    def _bucle(self):
        proc, gen, malas = None, -1, set()
        while True:
            with self.cv:
                while not self.fin and not self.pedidos and gen == self.gen:
                    if not self.cv.wait(90) and proc:     # sin trabajo: libera su memoria
                        self._apagar(proc)
                        proc = None
                if self.fin:
                    break
                nueva, ruta, noche = gen != self.gen, self.ruta, self.noche
                gen = self.gen
                k = self.en_curso = None if nueva else self.pedidos.pop(0)
            if nueva:
                self._apagar(proc)
                proc, malas = None, set()
                continue
            if k in malas or not ruta or not os.path.exists(ruta):
                continue
            w, h = k[5], k[6]
            try:
                if proc is None:
                    proc = self._arrancar(ruta, noche)
                proc.con.send(k)
                datos = proc.con.recv_bytes()
            except (OSError, EOFError):
                datos = b""
            if len(datos) != w * h * 4:         # el motor se cayó con este trozo: se salta y se reinicia
                malas.add(k)
                self._apagar(proc)
                proc = None
                continue
            out = QImage(datos, w, h, w * 4, QImage.Format_RGB32)
            out._datos = datos                  # QImage no copia: los bytes deben seguir vivos
            with self.cv:
                if gen != self.gen or self.fin:
                    continue
                self.en_curso = None
                vieja = self.cache.pop(k, None)
                self.cache[k] = out
                self.usado += out.sizeInBytes() - (vieja.sizeInBytes() if vieja is not None else 0)
                self._recortar()
            self.listo.emit()
        self._apagar(proc)

    def _recortar(self):
        """Suelta lo más antiguo, pero nunca lo que se está viendo: volvería a pedirse sin fin."""
        # antes los trozos nítidos (los de zoom) que las páginas enteras
        for k in sorted(self.cache, key=lambda k: (k[1], k[2]) == (k[5], k[6])):
            if self.usado <= self.limite:
                break
            if k not in self.a_la_vista:
                self.usado -= self.cache.pop(k).sizeInBytes()

    def poner_limite(self, mb):
        with self.cv:
            self.limite = mb * 1024 * 1024
            self._recortar()


# ---------------------------------------------------------------- lienzo
class Lienzo(QAbstractScrollArea):
    estado = Signal()
    aviso = Signal(str)
    recortado = Signal(int, QRectF)
    HUECO, MARGEN = 18, 24
    BASE_MAX, TROZO = 1100, 768

    def __init__(self, tema):
        super().__init__()
        self.tema = tema
        self.setFrameShape(QFrame.NoFrame)
        self.doc = Documento()
        self.zoom = 1.3
        self.ren = Renderizador()
        self.ren.listo.connect(self.viewport().update)
        self.herr, self.auto = "lapiz", True
        self.color = {"lapiz": QColor("#111111"), "resaltador": QColor(255, 225, 60, 140), "texto": QColor("#111111")}
        self.ancho = {"lapiz": 1.4, "resaltador": 12.0, "texto": 14.0}
        self.radio_borr, self.borr_entero = 6.0, False
        self.vivo = None            # trazo en curso
        self.hechos_vivo, self.desde = [], 0
        self.inicio = None
        self.pag_act = None
        self.antes = None
        self.sel, self.sel_pag, self.sel_caja, self.sel_mov = [], None, None, None
        self.sel_esc = None         # factor mientras se cambia de tamaño
        self.noche = None
        self.editor = None
        self.foto, self.protegidos, self.tapados, self.destapado = None, set(), set(), False
        self.foto_de = []
        self.arrastre = None
        self.lapiz_en_uso = False
        self.dedo_dibuja, self.toque = False, None
        self.puntero = None
        self.hechos, self.deshechos, self.marca = [], [], 0
        self.contador = self.base = 0
        self.tops = [self.MARGEN]
        v = self.viewport()
        v.setMouseTracking(True)
        v.setAttribute(Qt.WA_OpaquePaintEvent)
        v.setAttribute(Qt.WA_TabletTracking)
        v.setAttribute(Qt.WA_AcceptTouchEvents)
        v.installEventFilter(self)
        self.setFocusPolicy(Qt.StrongFocus)
        for b in (self.verticalScrollBar(), self.horizontalScrollBar()):
            b.valueChanged.connect(self.estado)
        self.vel, self.suave = 1.0, True
        self.falta = [0.0, 0.0]         # lo que queda por recorrer con la rueda
        self.resto = [0.0, 0.0]         # fracciones de píxel
        self.inercia, self.muestras, self.sentido = None, [], 1
        self.veloz, self.t_veloz = 0.0, 0.0
        self.t_nitido = QTimer(self, singleShot=True, interval=110, timeout=self.viewport().update)
        self.t_mov = QTimer(self, interval=8, timeout=self._animar)
        self.t_mov.setTimerType(Qt.PreciseTimer)
        self.poner_herr("lapiz")

    # ----- documento
    def cargar(self, doc):
        self.doc = doc
        self.hechos, self.deshechos, self.marca, self.contador, self.base = [], [], 0, 0, 0
        self.arrastre = self.toque = None
        self.vivo = self.pag_act = self.puntero = None
        self.sel, self.sel_pag, self.sel_caja, self.sel_mov = [], None, None, None
        self.sel_esc = None
        self.foto, self.protegidos, self.tapados, self.destapado = None, set(), set(), False
        self.foto_de = []
        self.ren.abrir(doc.pdf, self.noche)
        self.verticalScrollBar().setValue(0)
        self.ajustar_ancho()
        self.estado.emit()

    @property
    def sucio(self):
        return (self.rep_ver if self.foto else self._version()) != self.marca

    def _version(self):
        return self.hechos[-1][0] if self.hechos else self.base

    def anotar(self, tipo, obj, antes, despues):
        self.contador += 1
        self.hechos.append((self.contador, tipo, obj, antes, despues))
        if len(self.hechos) > 400 and not self.foto:
            self.base = self.hechos.pop(0)[0]      # ya no se puede deshacer: es el nuevo punto de partida
        self.deshechos.clear()
        self.estado.emit()

    def _aplicar(self, tipo, obj, lista):
        self.sel, self.sel_pag = [], None
        if tipo == "els":
            obj.elementos = list(lista)
            if obj in self.doc.paginas:
                i = self.doc.paginas.index(obj)
                r, vis = self.rect_pag(i), QRectF(self.viewport().rect())
                if not r.intersects(vis):
                    self.ir_a(i)
        elif tipo == "tam":
            obj.w, obj.h = lista
            self.medir()
        else:
            self.doc.paginas = list(lista)
            self.medir()
        self.viewport().update()
        self.estado.emit()

    def poner_noche(self, n):
        if n != self.noche:
            self.noche = n
            self.ren.abrir(self.doc.pdf, n)
            self.poner_herr(self.herr)

    # ----- repaso: lo escrito se tapa y no se puede tocar; lo nuevo es el intento
    def empezar_repaso(self):
        self.cerrar_texto()
        self.sel, self.sel_pag = [], None
        self.rep_ver, self.rep_cont = self._version(), self.contador
        self.deshechos.clear()
        self.foto, self.foto_de = [p.foto() for p in self.doc.paginas], list(self.doc.paginas)
        todos = [e for p in self.foto for e in p.elementos]
        self.protegidos = {id(e) for e in todos}
        # las imágenes pegadas suelen ser el enunciado: siguen a la vista
        self.tapados = {id(e) for e in todos if isinstance(e, Trazo) or e.nodo.tag != "image"}
        self.destapado = False
        self.viewport().update()
        self.estado.emit()

    @property
    def hay_intento(self):
        return bool(self.foto) and bool(self.hechos) and self.hechos[-1][0] > self.rep_cont

    def foto_total(self):
        """(páginas, ids del intento) para la copia de recuperación: lleva la solución y también el intento."""
        pags = [p.foto() for p in self.doc.paginas]
        if not self.foto:
            return pags, set()
        ids = {id(e) for p in pags for e in p.elementos if id(e) not in self.protegidos}
        for i, (p, f) in enumerate(zip(self.foto_de, self.foto)):
            if p not in self.doc.paginas:          # quitada durante el intento: la solución no se pierde
                pags.insert(min(i, len(pags)), f.foto())
        return pags, ids

    def seguir_repaso(self, intento):
        """Vuelve a un repaso recuperado. intento: [(página, elementos)]"""
        self.empezar_repaso()
        for p, els in intento:
            antes = list(p.elementos)
            p.elementos = antes + els
            self.anotar("els", p, antes, list(p.elementos))
        self.viewport().update()

    def terminar_repaso(self, conservar):
        self.cerrar_texto()
        if not conservar:
            while self.hay_intento:
                h = self.hechos.pop()
                self._aplicar(h[1], h[2], h[3])
        self.sel, self.sel_pag = [], None
        self.deshechos.clear()
        self.foto, self.protegidos, self.tapados, self.destapado = None, set(), set(), False
        self.foto_de = []
        self.viewport().update()
        self.estado.emit()

    def deshacer(self):
        self.cerrar_texto()
        if self.foto and not self.hay_intento:
            return
        if self.hechos and self.pag_act is None:
            h = self.hechos.pop()
            self.deshechos.append(h)
            self._aplicar(h[1], h[2], h[3])

    def rehacer(self):
        self.cerrar_texto()
        if self.deshechos and self.pag_act is None:
            h = self.deshechos.pop()
            self.hechos.append(h)
            self._aplicar(h[1], h[2], h[4])

    # ----- geometría
    def medir(self):
        self.tops, y = [], self.MARGEN
        for p in self.doc.paginas:
            self.tops.append(y)
            y += p.h * self.zoom + self.HUECO
        self.alto = y - self.HUECO + self.MARGEN + 40
        self.anchura = max(p.w for p in self.doc.paginas) * self.zoom + 2 * self.MARGEN
        t = self.viewport().size()
        for b, total, vis in ((self.verticalScrollBar(), self.alto, t.height()),
                              (self.horizontalScrollBar(), self.anchura, t.width())):
            b.setRange(0, max(0, math.ceil(total - vis)))
            b.setPageStep(vis)
            b.setSingleStep(50)

    def rect_pag(self, i):
        p = self.doc.paginas[i]
        w, h = p.w * self.zoom, p.h * self.zoom
        d = self.devicePixelRatioF()
        x = max(self.viewport().width() - w, 2 * self.MARGEN if w + 2 * self.MARGEN > self.viewport().width() else 0) / 2
        x -= self.horizontalScrollBar().value()
        y = self.tops[i] - self.verticalScrollBar().value()
        return QRectF(round(x * d) / d, round(y * d) / d, w, h)

    def rect_pdf(self, i, r):
        p = self.doc.paginas[i]
        return QRectF(r.x(), r.y(), p.bw * self.zoom, p.bh * self.zoom)

    def visibles(self, r):
        y = self.verticalScrollBar().value()
        n = len(self.doc.paginas)
        a = max(bisect_right(self.tops, r.top() + y) - 1, 0)
        b = bisect_right(self.tops, r.bottom() + y)
        return [i for i in range(a, min(b + 1, n)) if self.rect_pag(i).intersects(r)]

    def pag_en(self, pos):
        for i in self.visibles(QRectF(pos.x() - 1, pos.y() - 1, 2, 2)):
            return i

    def pag_centro(self):
        c = self.viewport().height() / 2 + self.verticalScrollBar().value()
        return max(0, bisect_right(self.tops, c) - 1)

    def a_pag(self, pos, i):
        r = self.rect_pag(i)
        return (pos.x() - r.x()) / self.zoom, (pos.y() - r.y()) / self.zoom

    def ir_a(self, i):
        self.parar()
        i = max(0, min(i, len(self.tops) - 1))
        self.verticalScrollBar().setValue(int(self.tops[i] - 56))

    def poner_zoom(self, z, ancla=None):
        z = max(0.2, min(z, 10.0))
        ancla = ancla or QPointF(self.viewport().rect().center())
        i = self.pag_en(ancla)
        i = self.pag_centro() if i is None else i
        px, py = self.a_pag(ancla, i)
        self.zoom = z
        self.medir()
        r = self.rect_pag(i)
        for b, v in ((self.horizontalScrollBar(), r.x() + px * z - ancla.x()),
                     (self.verticalScrollBar(), r.y() + py * z - ancla.y())):
            b.setValue(round(b.value() + v))
        self.poner_herr(self.herr)
        self.viewport().update()
        self.estado.emit()

    def ajustar_ancho(self):
        self.medir()
        w = self.doc.paginas[self.pag_centro()].w
        self.poner_zoom((self.viewport().width() - 2 * 66) / w)

    def resizeEvent(self, e):
        self.medir()

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    # ----- pintar
    def _claves(self, i, r, vis):
        """Página entera a tamaño moderado, y al acercar solo los trozos visibles."""
        p, d = self.doc.paginas[i], self.devicePixelRatioF()
        W, H = max(1, round(r.width() * d)), max(1, round(r.height() * d))
        k = min(1.0, self.BASE_MAX / max(W, 1), 2200 / max(H, 1))
        bw, bh = max(1, round(W * k)), max(1, round(H * k))
        base = (p.pdf, bw, bh, 0, 0, bw, bh)
        trozos = []
        if k < 1.0 and vis is not None:
            T = self.TROZO
            v = vis.intersected(r).translated(-r.topLeft())
            for ty in range(int(v.top() * d) // T, int(max(v.bottom() * d - 1, 0)) // T + 1):
                for tx in range(int(v.left() * d) // T, int(max(v.right() * d - 1, 0)) // T + 1):
                    x, y = tx * T, ty * T
                    if x < W and y < H:
                        trozos.append((p.pdf, W, H, x, y, min(T, W - x), min(T, H - y)))
        return base, trozos

    def paintEvent(self, e):
        g = QPainter(self.viewport())
        zona = QRectF(e.rect())
        todo = QRectF(self.viewport().rect())
        g.fillRect(zona, self.tema["base"])
        d, pedir_b, pedir_t = self.devicePixelRatioF(), [], []
        vis = self.visibles(todo)
        for i in vis:
            r, p = self.rect_pag(i), self.doc.paginas[i]
            if p.pdf is not None:
                base, trozos = self._claves(i, self.rect_pdf(i, r), todo)
                pedir_b.append(base)
                pedir_t += trozos
            if not r.intersects(zona):
                continue
            g.save()
            g.setClipRect(r.intersected(zona))
            if p.pdf is None:
                g.setRenderHint(QPainter.Antialiasing)
                g.translate(r.topLeft())
                g.scale(self.zoom, self.zoom)
                p.pintar_fondo(g, self.noche)
            else:
                g.fillRect(r, QColor(*self.noche[0]) if self.noche else Qt.white)
                g.setRenderHint(QPainter.SmoothPixmapTransform)
                hechos = [(k, self.ren.dame(k)) for k in trozos]
                if not trozos or any(im is None for _, im in hechos):
                    im = self.ren.dame(base) or self._parecida(p.pdf)
                    if im is not None:
                        g.drawImage(self.rect_pdf(i, r), im)
                for k, im in hechos:
                    if im is not None:
                        g.drawImage(QRectF(r.x() + k[3] / d, r.y() + k[4] / d, k[5] / d, k[6] / d), im)
                g.translate(r.topLeft())
                g.scale(self.zoom, self.zoom)
            g.setRenderHint(QPainter.Antialiasing)
            loc = QRectF((zona.x() - r.x()) / self.zoom, (zona.y() - r.y()) / self.zoom,
                         zona.width() / self.zoom, zona.height() / self.zoom)
            mov = self.sel_mov if p is self.sel_pag else None
            esc = self.sel_esc if p is self.sel_pag else None
            for el in p.elementos:
                if (mov or esc) and el in self.sel:
                    g.save()
                    if mov:
                        g.translate(*mov)
                    else:
                        o = self.caja_sel().topLeft()
                        g.translate(o)
                        g.scale(esc, esc)
                        g.translate(-o)
                    el.pintar(g, self.noche)
                    g.restore()
                elif el.caja.intersects(loc) and el is not self.editando:
                    if id(el) in self.tapados:
                        if self.destapado:
                            g.setOpacity(0.38)
                            el.pintar(g, self.noche)
                            g.setOpacity(1)
                    else:
                        el.pintar(g, self.noche)
            if self.vivo and p is self.pag_act:
                for t in self.hechos_vivo + [self.vivo]:
                    if t.caja.intersects(loc):
                        t.pintar(g, self.noche)
            if p is self.sel_pag:
                self._pintar_sel(g, mov)
            g.restore()
        # primero lo borroso de lo visible, luego lo nítido y por último los vecinos
        vecinos = []
        if vis:
            a, b = vis[-1], vis[0]
            for i in ((a + 1, a + 2, b - 1) if self.sentido > 0 else (b - 1, b - 2, a + 1)):
                if 0 <= i < len(self.doc.paginas) and self.doc.paginas[i].pdf is not None:
                    vecinos.append(self._claves(i, self.rect_pdf(i, self.rect_pag(i)), None)[0])
        if self.veloz > 1800 and time.monotonic() - self.t_veloz < 0.1:
            self.t_nitido.start()                 # pasando volando: lo nítido espera a que se detenga
            self.ren.pedir(pedir_b + vecinos)
        else:
            self.ren.pedir(pedir_b + pedir_t + vecinos)
        if self.puntero is not None and self.herr == "borrador":
            g.setRenderHint(QPainter.Antialiasing)
            g.setPen(QPen(self.tema["subtext1"], 1.2))
            R = self.radio_borr * self.zoom
            g.drawEllipse(self.puntero, R, R)

    def _parecida(self, pag):
        with self.ren.cv:
            for k in reversed(self.ren.cache):
                if k[0] == pag and k[3] == k[4] == 0 and (k[1], k[2]) == (k[5], k[6]):
                    return self.ren.cache[k]

    def caja_sel(self):
        r = QRectF()
        for el in self.sel:
            r = r.united(el.caja)
        return r

    def _pintar_sel(self, g, mov):
        r = self.sel_caja
        asa = None
        if r is None and self.sel:
            r = self.caja_sel()
            if mov:
                r = r.translated(*mov)
            if self.sel_esc:
                r.setSize(r.size() * self.sel_esc)
            r = r.adjusted(-3, -3, 3, 3)
            asa = r.bottomRight()
        if r is None:
            return
        c = QColor(self.tema["mauve"]).darker(140)
        pen = QPen(c, 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        g.setPen(pen)
        c.setAlpha(28)
        g.setBrush(c)
        g.drawRoundedRect(r, 3, 3)
        if asa is not None:                       # esquina para cambiar de tamaño
            g.setPen(Qt.NoPen)
            c.setAlpha(255)
            g.setBrush(c)
            g.drawEllipse(asa, 6 / self.zoom, 6 / self.zoom)
        g.setBrush(Qt.NoBrush)

    def refrescar(self, i, caja):
        r = self.rect_pag(i)
        z = self.zoom
        q = QRectF(r.x() + caja.x() * z, r.y() + caja.y() * z, caja.width() * z, caja.height() * z)
        self.viewport().update(q.toAlignedRect().adjusted(-4, -4, 4, 4))

    # ----- herramientas
    def poner_herr(self, h):
        if h != self.herr:
            self.cerrar_texto()
        self.herr = h
        if h != "seleccion" and self.sel:
            self.sel, self.sel_pag = [], None
        v = self.viewport()
        if h == "mano":
            v.setCursor(Qt.OpenHandCursor)
        elif h == "borrador":
            v.setCursor(Qt.BlankCursor)
        elif h in ("lapiz", "resaltador"):
            t = max(5.0, min(self.ancho[h] * self.zoom, 60)) + 4
            d = self.devicePixelRatioF()
            pm = QPixmap(round(t * d), round(t * d))
            pm.setDevicePixelRatio(d)
            pm.fill(Qt.transparent)
            g = QPainter(pm)
            g.setRenderHint(QPainter.Antialiasing)
            g.setPen(QPen(QColor(255, 255, 255, 210), 2))
            c = QColor(self.color[h]) if h == "resaltador" else color_noche(self.color[h], self.noche)
            g.setBrush(c)
            g.drawEllipse(QRectF(1.5, 1.5, t - 3, t - 3))
            g.setPen(QPen(QColor(60, 60, 60, 200), 1))
            g.drawEllipse(QRectF(1.5, 1.5, t - 3, t - 3))
            g.end()
            v.setCursor(QCursor(pm, int(t / 2), int(t / 2)))
        elif h == "texto":
            v.setCursor(Qt.IBeamCursor)
        else:
            v.setCursor(Qt.CrossCursor)
        v.update()
        self.estado.emit()

    def pluma(self):
        return self.herr if self.herr in ("resaltador", "texto") else "lapiz"

    def _nuevo(self, pts, anchos=None):
        k = self.pluma()
        pag = self.pag_act
        return Trazo(pts, self.ancho[k], QColor(self.color[k]), "highlighter" if k == "resaltador" else "pen",
                     anchos, {"capStyle": "round"}, len(pag.capas) - 1)

    def empezar(self, pos, presion=None, borrar=False):
        self.parar()
        i = self.pag_en(pos)
        self.modo = "borrador" if borrar else self.herr
        if self.editor:
            self.cerrar_texto()
            if self.modo == "texto":
                return
        if self.modo == "texto":
            if i is not None:
                self._clic_texto(i, *self.a_pag(pos, i))
            return
        if self.modo == "seleccion" and self.sel:
            j = self.doc.paginas.index(self.sel_pag)
            x, y = self.a_pag(pos, j)
            caja = self.caja_sel()
            if math.hypot(x - caja.right() - 3, y - caja.bottom() - 3) < 14 / self.zoom:
                self.i_act, self.pag_act, self.inicio, self.sel_esc = j, self.sel_pag, (x, y), 1.0
                return
            if caja.adjusted(-4, -4, 4, 4).contains(x, y):
                self.i_act, self.pag_act, self.inicio, self.sel_mov = j, self.sel_pag, (x, y), (0, 0)
                return
            self.sel, self.sel_pag = [], None
            self.viewport().update()
        if i is None:
            return
        self.i_act, self.pag_act = i, self.doc.paginas[i]
        x, y = self.inicio = self.a_pag(pos, i)
        self.antes = list(self.pag_act.elementos)
        if self.modo == "borrador":
            self._borrar(x, y)
        elif self.modo in ("seleccion", "recorte"):
            self.sel_pag, self.sel_caja = self.pag_act, QRectF(x, y, 0, 0)
        else:
            self.pts, self.pres, self.hechos_vivo, self.desde = [(x, y)], [presion], [], 0
            self.vivo = self._nuevo([(x, y)])
            self.refrescar(i, self.vivo.caja)

    def seguir(self, pos, presion=None, recta=False):
        if self.pag_act is None:
            return
        x, y = self.a_pag(pos, self.i_act)
        if self.modo == "borrador":
            # recorre el camino para que un gesto rápido no deje huecos
            ax, ay = self.inicio
            n = max(1, int(math.dist((ax, ay), (x, y)) / max(self.radio_borr, 1)))
            for k in range(1, n + 1):
                self._borrar(ax + (x - ax) * k / n, ay + (y - ay) * k / n)
            self.inicio = (x, y)
        elif self.modo in ("seleccion", "recorte"):
            ax, ay = self.inicio
            if self.sel_esc is not None:
                q = self.caja_sel()
                self.sel_esc = max(0.05, ((x - q.x()) * q.width() + (y - q.y()) * q.height()) / max(q.width() ** 2 + q.height() ** 2, 1))
            elif self.sel_mov is not None:
                self.sel_mov = (x - ax, y - ay)
            else:
                self.sel_caja = QRectF(QPointF(ax, ay), QPointF(x, y)).normalized()
            self.viewport().update()
        elif self.modo in ("lapiz", "resaltador"):
            if math.dist(self.pts[-1], (x, y)) < 0.6 / self.zoom:
                return
            self.pts.append((x, y))
            self.pres.append(presion)
            vieja = self.vivo.caja
            w = self._ancho_en(len(self.pts) - 1)
            if w is not None:
                if len(self.pts) == 2:
                    self.anchos_vivo = []
                self.anchos_vivo.append(w)
            if self.modo == "lapiz" and len(self.pts) - self.desde > 90:
                self.hechos_vivo.append(self.vivo)
                self.desde = len(self.pts) - 4
            d = self.desde
            self.vivo = self._nuevo(self.pts[d:], self.anchos_vivo[d:] if w is not None else None)
            # solo se repinta alrededor de la punta
            c = self.pts[-6:]
            m = self.ancho[self.pluma()] * 1.6 + 1
            xs, ys = [q[0] for q in c], [q[1] for q in c]
            z = QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)
            self.refrescar(self.i_act, z if len(self.pts) > 6 else z.united(vieja))
        else:
            vieja = self.vivo.caja
            self.vivo = self._nuevo(self._figura(self.inicio, (x, y), recta))
            self.refrescar(self.i_act, vieja.united(self.vivo.caja))

    def _con_presion(self):
        return self.herr != "resaltador" and self.pres[0] is not None and self.pres[-1] is not None

    def _ancho_en(self, i):
        """Ancho del tramo i según la presión, suavizada; None si no hay presión."""
        if self.herr == "resaltador" or self.pres[i] is None or self.pres[0] is None:
            return None
        if i == 1:
            self.pres_s = self.pres[0]
        self.pres_s += (self.pres[i] - self.pres_s) * 0.4
        return self.ancho["lapiz"] * (0.35 + 0.95 * self.pres_s)

    def _figura(self, a, b, igual):
        (ax, ay), (bx, by) = a, b
        if self.herr in ("linea", "flecha"):
            if igual:
                L, t = math.dist(a, b), round(math.atan2(by - ay, bx - ax) / (math.pi / 12)) * math.pi / 12
                b = (ax + L * math.cos(t), ay + L * math.sin(t))
            return [a, b] if self.herr == "linea" or math.dist(a, b) < 2 else puntos_flecha(a, b)
        if igual:
            m = max(abs(bx - ax), abs(by - ay))
            bx, by = ax + math.copysign(m, bx - ax), ay + math.copysign(m, by - ay)
        if self.herr == "rect":
            return [(ax, ay), (bx, ay), (bx, by), (ax, by), (ax, ay)]
        if self.herr == "triangulo":
            return [((ax + bx) / 2, ay), (bx, by), (ax, by), ((ax + bx) / 2, ay)]
        return puntos_elipse((ax + bx) / 2, (ay + by) / 2, abs(bx - ax) / 2, abs(by - ay) / 2)

    def soltar(self):
        pag = self.pag_act
        if pag is None:
            return
        if self.modo == "borrador":
            if len(pag.elementos) != len(self.antes) or any(a is not b for a, b in zip(pag.elementos, self.antes)):
                self.anotar("els", pag, self.antes, list(pag.elementos))
        elif self.modo == "recorte":
            q, self.sel_caja, self.sel_pag = self.sel_caja, None, None
            q = q.intersected(QRectF(0, 0, pag.w, pag.h))
            i, self.pag_act = self.i_act, None
            self.viewport().update()
            self.recortado.emit(i, q)
            return
        elif self.modo == "seleccion":
            if self.sel_esc is not None:
                k, self.sel_esc = self.sel_esc, None
                if abs(k - 1) > 0.005:
                    o = self.caja_sel().topLeft()
                    self._reemplazar(lambda e: e.escalado(k, o.x(), o.y()))
            elif self.sel_mov is not None:
                dx, dy = self.sel_mov
                self.sel_mov = None
                if dx or dy:
                    self._mover(dx, dy)
            else:
                q, self.sel_caja = self.sel_caja, None
                if q.width() < 3 and q.height() < 3:       # un clic elige lo de encima
                    x, y = self.inicio
                    r = 6 / self.zoom
                    cand = [e for e in pag.elementos if id(e) not in self.protegidos and (e.toca(x, y, r) if isinstance(e, Trazo) else e.caja.contains(x, y))]
                    self.sel = cand[-1:]
                else:
                    self.sel = [e for e in pag.elementos if id(e) not in self.protegidos and q.contains(e.caja.center()) and q.intersects(e.caja)]
                self.sel_pag = pag if self.sel else None
        else:
            v, self.vivo = self.vivo, None
            if self.desde:                        # se dibujó por tramos: ahora, el trazo completo
                v = self._nuevo(self.pts, self.anchos_vivo if self._con_presion() else None)
            self.hechos_vivo = []
            util = self.modo in ("lapiz", "resaltador") or math.dist(v.p[0], self.pts[0]) + v.caja.width() + v.caja.height() > 3 + 2 * self.ancho[self.pluma()]
            if util:
                pag.elementos.append(v)
                self.anotar("els", pag, self.antes, list(pag.elementos))
                if self.auto and self.modo in ("lapiz", "resaltador"):
                    f = reconocer(v.p)
                    if f:                                   # paso aparte: Ctrl+Z devuelve lo dibujado a mano
                        antes = list(pag.elementos)
                        pag.elementos[-1] = v.copia(f[1])
                        self.anotar("els", pag, antes, list(pag.elementos))
                        self.aviso.emit(tr(f[0].capitalize() + (" reconocida" if f[0] in ("línea", "flecha", "elipse") else " reconocido")))
        self.pag_act = None
        self.viewport().update()
        self.estado.emit()

    def _borrar(self, x, y):
        pag, r, nuevos, toco = self.pag_act, self.radio_borr, [], None
        for e in pag.elementos:
            if id(e) not in self.protegidos and e.toca(x, y, r):
                toco = e.caja if toco is None else toco.united(e.caja)
                if not self.borr_entero:
                    nuevos += e.borrar_en(x, y, r)
            else:
                nuevos.append(e)
        if toco is not None:
            pag.elementos = nuevos
            self.refrescar(self.i_act, toco)

    # ----- selección
    def _cambiar_sel(self, nuevos_de):
        pag, antes = self.sel_pag, list(self.sel_pag.elementos)
        nuevos, sel = nuevos_de(antes)
        pag.elementos = nuevos
        self.sel = sel
        self.sel_pag = pag if sel else None
        self.anotar("els", pag, antes, list(nuevos))
        self.viewport().update()

    def _mover(self, dx, dy):
        self._reemplazar(lambda e: e.movido(dx, dy))

    def _reemplazar(self, f):
        m = {id(e): f(e) for e in self.sel}
        self._cambiar_sel(lambda l: ([m.get(id(e), e) for e in l], list(m.values())))

    def borrar_sel(self):
        if self.sel and self.pag_act is None:      # a mitad de un arrastre, no
            ids = {id(e) for e in self.sel}
            self._cambiar_sel(lambda l: ([e for e in l if id(e) not in ids], []))

    def duplicar_sel(self):
        if self.sel and self.pag_act is None:      # a mitad de un arrastre, no
            c = [e.movido(12, 12) for e in self.sel]
            self._cambiar_sel(lambda l: (l + c, c))

    def recolorear_sel(self, color):
        if self.sel and self.pag_act is None:      # a mitad de un arrastre, no
            self._reemplazar(lambda e: e.coloreado(color))

    def insertar(self, i, el):
        """Agrega algo a la página y lo deja seleccionado para moverlo o cambiarle el tamaño."""
        pag = self.doc.paginas[i]
        antes = list(pag.elementos)
        pag.elementos.append(el)
        self.sel, self.sel_pag = [el], pag
        self.anotar("els", pag, antes, list(pag.elementos))
        self.viewport().update()

    def pegar_imagen(self, im):
        i = self.pag_centro()
        p, r, v = self.doc.paginas[i], self.rect_pag(i), QRectF(self.viewport().rect())
        z = v.intersected(r)
        k = min(0.6 * p.w / im.width(), 0.6 * p.h / im.height(), 0.75 * im.devicePixelRatio())
        w, h = im.width() * k, im.height() * k
        x, y = self.a_pag(z.center() if not z.isEmpty() else r.center(), i)
        x, y = max(0, min(x - w / 2, p.w - w)), max(0, min(y - h / 2, p.h - h))
        self.insertar(i, nueva_imagen(im, x, y, w, h, len(p.capas) - 1))

    # ----- texto
    editando = None

    def _clic_texto(self, i, x, y):
        p = self.doc.paginas[i]
        viejo = next((e for e in reversed(p.elementos) if isinstance(e, Otro) and e.nodo.tag == "text"
                      and id(e) not in self.protegidos and e.caja.adjusted(-3, -3, 3, 3).contains(x, y)), None)
        if viejo:
            n = viejo.nodo
            self.ed = dict(x=viejo.caja.x(), y=viejo.caja.y(), tam=float(n.get("size", 12)),
                           color=color_xopp(n.get("color")), fuente=n.get("font", "Sans"), capa=viejo.capa)
        else:
            t = self.ancho["texto"]
            self.ed = dict(x=x, y=y - t * 0.6, tam=t, color=QColor(self.color["texto"]), fuente="Sans", capa=len(p.capas) - 1)
        self.ed_pag, self.editando = p, viejo
        self.editor = e = QPlainTextEdit(self.viewport())
        e.setFrameShape(QFrame.NoFrame)
        e.setLineWrapMode(QPlainTextEdit.NoWrap)
        e.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        e.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        e.document().setDocumentMargin(0)
        if viejo:
            e.setPlainText(viejo.nodo.text or "")
            e.selectAll()
        e.textChanged.connect(self.colocar_editor)
        self.colocar_editor()
        e.show()
        e.lower()                                 # las barras quedan por encima
        e.setFocus()
        self.viewport().update()

    def colocar_editor(self):
        e = self.editor
        if not e:
            return
        if self.ed_pag not in self.doc.paginas:
            return self.cerrar_texto()
        d, r = self.ed, self.rect_pag(self.doc.paginas.index(self.ed_pag))
        px = max(1, round(d["tam"] * self.zoom))
        papel = QColor(*self.noche[0]) if self.noche else QColor("white")
        q = f"""QPlainTextEdit {{ font-family: '{d['fuente']}'; font-size: {px}px; color: {color_noche(d['color'], self.noche).name()};
            background: rgba({papel.red()},{papel.green()},{papel.blue()},215); border: 1px dashed {self.tema.c['mauve']}; padding: 0; }}"""
        if q != e.styleSheet():
            e.setStyleSheet(q)
        f = QFont(d["fuente"])
        f.setPixelSize(px)
        m, lin = QFontMetricsF(f), e.toPlainText().split("\n")
        w = max(m.horizontalAdvance(t) for t in lin) + px
        e.setGeometry(round(r.x() + d["x"] * self.zoom) - 1, round(r.y() + d["y"] * self.zoom) - 1,
                      max(round(w), 3 * px) + 2, round(m.height() * len(lin)) + 6)

    def cerrar_texto(self):
        e = self.editor
        if not e:
            return
        self.editor = None
        t, p, d, viejo = e.toPlainText().rstrip(), self.ed_pag, self.ed, self.editando
        self.editando = None
        e.hide()
        e.deleteLater()
        self.setFocus()
        nuevo = nuevo_texto(t, d["x"], d["y"], d["tam"], d["color"], d["capa"], d["fuente"]) if t.strip() else None
        igual = viejo and nuevo and viejo.nodo.attrib == nuevo.nodo.attrib and viejo.nodo.text == t
        if p in self.doc.paginas and (viejo or nuevo) and not igual:
            antes = list(p.elementos)
            if viejo:
                k = next(k for k, q in enumerate(antes) if q is viejo)
                p.elementos = antes[:k] + ([nuevo] if nuevo else []) + antes[k + 1:]
            else:
                p.elementos = antes + [nuevo]
            self.anotar("els", p, antes, list(p.elementos))
        self.viewport().update()

    # ----- páginas
    def agregar_pagina(self, estilo):
        i = self.pag_centro()
        antes, p = list(self.doc.paginas), self.doc.paginas[i]
        self.doc.paginas = antes[: i + 1] + [pagina_nueva(estilo, p.bw, p.bh)] + antes[i + 1:]
        self.anotar("pags", None, antes, list(self.doc.paginas))
        self.medir()
        self.ir_a(i + 1)
        self.viewport().update()

    def mas_espacio(self, dx, dy):
        i = self.pag_centro()
        p = self.doc.paginas[i]
        antes, sig = (p.w, p.h), (p.w + dx * p.bw, p.h + dy * p.bh)
        if sig[0] > 3.01 * p.bw or sig[1] > 3.01 * p.bh:
            return self.aviso.emit(tr("Ya es el triple de grande"))
        p.w, p.h = sig
        self.anotar("tam", p, antes, sig)
        self.medir()
        self.viewport().update()
        if dx:
            self.ajustar_ancho()
        self.aviso.emit(tr("Espacio agregado a la derecha" if dx else "Espacio agregado abajo"))

    def quitar_espacio(self):
        p = self.doc.paginas[self.pag_centro()]
        if not p.ampliada:
            return self.aviso.emit(tr("Esta página no tiene espacio extra"))
        if any(e.caja.right() > p.bw + 4 or e.caja.bottom() > p.bh + 4 for e in p.elementos):
            return self.aviso.emit(tr("Hay apuntes en ese espacio: muévelos o bórralos primero"))
        antes, p.w, p.h = (p.w, p.h), p.bw, p.bh
        self.anotar("tam", p, antes, (p.w, p.h))
        self.ajustar_ancho()

    def quitar_pagina(self):
        if len(self.doc.paginas) < 2:
            return self.aviso.emit(tr("Es la única página"))
        i, antes = self.pag_centro(), list(self.doc.paginas)
        self.doc.paginas = antes[:i] + antes[i + 1:]
        self.sel, self.sel_pag = [], None
        self.anotar("pags", None, antes, list(self.doc.paginas))
        self.medir()
        self.viewport().update()
        self.aviso.emit(tr("Página quitada · Ctrl+Z la devuelve"))

    # ----- entrada
    def eventFilter(self, o, e):
        if o is self.viewport():
            t = e.type()
            if t in (QEvent.TabletPress, QEvent.TabletMove, QEvent.TabletRelease):
                return self._tableta(e)
            if t in (QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd, QEvent.TouchCancel):
                if not self.dedo_dibuja and e.device().type() == QInputDevice.DeviceType.TouchScreen:
                    return self._tocar(e)
            if t == QEvent.NativeGesture and e.gestureType() == Qt.ZoomNativeGesture:
                self.poner_zoom(self.zoom * (1 + e.value()), e.position())
                return True
            if t == QEvent.Leave and self.puntero is not None:
                self.puntero = None
                self.viewport().update()
        return super().eventFilter(o, e)

    def _tocar(self, e):
        """El lápiz escribe; un dedo mueve la hoja y dos la acercan. La palma no raya."""
        e.accept()
        t, ahora = e.type(), time.monotonic()
        pts = [p.position() for p in e.points() if p.state() != p.State.Released]
        if t == QEvent.TouchBegin and not self.lapiz_en_uso and self.pag_act is None and pts:
            self.parar()
            self.muestras = []
            self.toque = dict(t=ahora, ini=pts[0], n=0, movio=False)
        q = self.toque
        if self.lapiz_en_uso or t == QEvent.TouchCancel:
            self.toque = None                      # la palma apoyada mientras se escribe
        elif q and pts:
            m = QPointF(sum(p.x() for p in pts) / len(pts), sum(p.y() for p in pts) / len(pts))
            ab = max(math.dist(pts[0].toTuple(), pts[1].toTuple()), 1) if len(pts) > 1 else 0
            if len(pts) != q["n"]:
                q.update(n=len(pts), m=m, ab=ab, movio=q["movio"] or len(pts) > 1)
            elif q["movio"] or math.dist(m.toTuple(), q["ini"].toTuple()) > 10:
                dx, dy = (m - q["m"]).toTuple()
                self.muestras = [k for k in self.muestras if ahora - k[0] < 0.09] + [(ahora, dx, dy)]
                self._despl(dx, dy)
                if ab and abs(ab / q["ab"] - 1) > 0.004:
                    self.poner_zoom(self.zoom * ab / q["ab"], m)
                    q["ab"] = ab
                q.update(m=m, movio=True)
        elif q and t == QEvent.TouchEnd:
            self.toque = None
            if q["movio"]:
                self._lanzar(ahora)
            elif ahora - q["t"] < 0.5 and self.herr in ("texto", "seleccion"):    # un toque corto elige
                self.setFocus()
                self.empezar(q["ini"])
                self.soltar()
        return True

    def _tableta(self, e):
        pos, t = e.position(), e.type()
        if t == QEvent.TabletPress:
            self.lapiz_en_uso, self.toque = True, None
            self.setFocus()
            goma = e.pointerType() == QPointingDevice.PointerType.Eraser or e.button() == Qt.RightButton
            if e.button() == Qt.MiddleButton or (self.herr == "mano" and not goma):
                self.arrastre = pos
            elif self.pag_act is None and self.arrastre is None:
                self.empezar(pos, e.pressure(), goma)
        elif t == QEvent.TabletMove:
            self._mover_puntero(pos)
            if self.arrastre is not None:
                self._arrastrar(pos)
            elif self.pag_act is not None:
                self.seguir(pos, e.pressure(), bool(e.modifiers() & Qt.ShiftModifier))
        else:
            self.arrastre = None
            self.soltar()
            QTimer.singleShot(150, lambda: setattr(self, "lapiz_en_uso", False))
        e.accept()
        return True

    def _mover_puntero(self, pos):
        if self.herr == "borrador":
            m = int(self.radio_borr * self.zoom) + 4
            for q in (self.puntero, pos):
                if q is not None:
                    self.viewport().update(QRect(int(q.x()) - m, int(q.y()) - m, 2 * m, 2 * m))
            self.puntero = pos

    def _arrastrar(self, pos):
        d = pos - self.arrastre
        self.arrastre = pos
        for b, v in ((self.horizontalScrollBar(), d.x()), (self.verticalScrollBar(), d.y())):
            b.setValue(b.value() - round(v))

    def mousePressEvent(self, e):
        if self.lapiz_en_uso or self.pag_act is not None or self.arrastre is not None:
            return
        if not self.dedo_dibuja and e.device().type() == QInputDevice.DeviceType.TouchScreen:
            return
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and self.herr == "mano"):
            self.arrastre = e.position()
            self.viewport().setCursor(Qt.ClosedHandCursor)
        elif e.button() in (Qt.LeftButton, Qt.RightButton):
            self.empezar(e.position(), None, e.button() == Qt.RightButton)

    def mouseMoveEvent(self, e):
        if self.lapiz_en_uso:
            return
        self._mover_puntero(e.position())
        if self.arrastre is not None:
            self._arrastrar(e.position())
        elif self.pag_act is not None:
            self.seguir(e.position(), None, bool(e.modifiers() & Qt.ShiftModifier))

    def mouseReleaseEvent(self, e):
        if self.lapiz_en_uso:
            return
        if self.arrastre is not None:
            self.arrastre = None
            self.poner_herr(self.herr)
        else:
            self.soltar()

    def mouseDoubleClickEvent(self, e):
        self.mousePressEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.poner_zoom(self.zoom * 1.0015 ** e.angleDelta().y(), e.position())
            return
        tactil = not e.pixelDelta().isNull() and e.phase() != Qt.NoScrollPhase
        d = QPointF(e.pixelDelta()) if tactil else QPointF(e.angleDelta()) * 0.9
        d *= self.vel
        dx, dy = (d.y(), d.x()) if e.modifiers() & Qt.ShiftModifier and not tactil else (d.x(), d.y())
        ahora = time.monotonic()
        if e.phase() == Qt.ScrollEnd:
            self._lanzar(ahora)
            return
        self.inercia = None
        if tactil:
            self.falta = [0.0, 0.0]
            self.muestras = [q for q in self.muestras if ahora - q[0] < 0.09] + [(ahora, dx, dy)]
            self._despl(dx, dy)
        elif self.suave:
            for k, q in enumerate((dx, dy)):
                self.falta[k] = q if self.falta[k] * q < 0 else self.falta[k] + q
            self._mover_ya()
        else:
            self._despl(dx, dy)

    def _lanzar(self, ahora):
        """Al levantar los dedos sigue un poco, según la velocidad de los últimos instantes."""
        m = [q for q in self.muestras if ahora - q[0] < 0.09]
        self.muestras = []
        if self.suave and not MAC and len(m) > 1:      # macOS ya trae su propia inercia
            t = max(ahora - m[0][0], 0.016)
            v = [sum(q[k] for q in m) / t for k in (1, 2)]
            if math.hypot(*v) > 250:
                self.inercia = [max(-6000, min(6000, q)) for q in v]
                self._mover_ya()

    def _mover_ya(self):
        if not self.t_mov.isActive():
            self.t_ant = time.monotonic()
            self.t_mov.start()

    def parar(self):
        self.t_mov.stop()
        self.inercia, self.falta = None, [0.0, 0.0]

    def _animar(self):
        ahora = time.monotonic()
        dt = min(ahora - self.t_ant, 0.05)
        self.t_ant = ahora
        if self.inercia:
            dx, dy = (q * dt for q in self.inercia)
            f = math.exp(-dt * 4.2)
            self.inercia = [q * f for q in self.inercia]
            if math.hypot(*self.inercia) < 25:
                self.inercia = None
        else:
            f = 1 - math.exp(-dt * 16)
            dx, dy = (q if abs(q) < 0.6 else q * f for q in self.falta)
            self.falta = [self.falta[0] - dx, self.falta[1] - dy]
        if not self._despl(dx, dy) or (not self.inercia and not any(self.falta)):
            self.parar()

    def _despl(self, dx, dy):
        """Mueve la vista; False si ya no hay hacia dónde."""
        movio = False
        if dy:
            self.sentido = -1 if dy > 0 else 1
            ahora = time.monotonic()
            dt = ahora - self.t_veloz
            self.veloz = 0.0 if dt > 0.15 else 0.7 * self.veloz + 0.3 * abs(dy) / max(dt, 0.004)
            self.t_veloz = ahora
        for k, (b, q) in enumerate(((self.horizontalScrollBar(), dx), (self.verticalScrollBar(), dy))):
            q += self.resto[k]
            n = int(q)
            self.resto[k] = q - n
            a = b.value()
            b.setValue(a - n)
            movio |= b.value() != a or (n == 0 and q != 0)
        return movio


# ---------------------------------------------------------------- piezas de la interfaz
class Boton(QAbstractButton):
    def __init__(self, tema, ico, ayuda, accion=None, marcable=False, texto=None, lado=34):
        super().__init__()
        self.tema, self.ico, self.txt = tema, ico, texto
        self.setToolTip(teclas(ayuda))
        self.setAccessibleName(teclas(ayuda))
        self.setCheckable(marcable)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.lado = lado
        self._medir()
        if accion:
            self.clicked.connect(lambda *_: accion())

    def _medir(self):
        w = self.lado
        if self.txt is not None:
            f = QFont(self.tema.fuente)
            f.setPixelSize(12)
            f.setBold(True)
            self.setFont(f)
            w = QFontMetrics(f).horizontalAdvance(self.txt) + 16
        self.setFixedSize(w, self.lado)

    def poner_texto(self, t):
        if t != self.txt:
            self.txt = t
            self._medir()
            self.update()
            return True

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        t = self.tema
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        c = t["icono"] if self.isEnabled() else t["surface2"].lighter(140)
        if self.isChecked():
            g.setPen(Qt.NoPen)
            g.setBrush(t["mauve"])
            g.drawRoundedRect(r, t.radio - 2, t.radio - 2)
            c = t["base"]
        elif self.underMouse() and self.isEnabled():
            g.setPen(Qt.NoPen)
            g.setBrush(t["surface2"])
            g.drawRoundedRect(r, t.radio - 2, t.radio - 2)
        if self.txt is not None:
            g.setPen(c)
            g.setFont(self.font())
            g.drawText(self.rect(), Qt.AlignCenter, self.txt)
        else:
            s = self.lado * 0.55
            q = (self.width() - s) / 2
            g.drawPixmap(QPointF(q, (self.height() - s) / 2), icono(self.ico, c, s, self.devicePixelRatioF()))


class Muestra(QAbstractButton):
    """Un color o un grosor."""

    def __init__(self, tema, ayuda, accion, color=None, punto=None, arcoiris=False):
        super().__init__()
        self.tema, self.color, self.punto, self.arcoiris = tema, color, punto, arcoiris
        self.setToolTip(teclas(ayuda))
        self.setAccessibleName(teclas(ayuda))
        self.setCheckable(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(26, 34)
        self.clicked.connect(lambda *_: accion())

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        c = QPointF(13, 17)
        if self.arcoiris:
            q = QConicalGradient(c, 0)
            for i in range(7):
                q.setColorAt(i / 6, QColor.fromHsvF(i / 6 % 1, 0.75, 1))
            g.setPen(Qt.NoPen)
            g.setBrush(q)
            g.drawEllipse(c, 7.5, 7.5)
            if self.isChecked():
                g.setBrush(Qt.NoBrush)
                g.setPen(QPen(self.tema["mauve"], 2))
                g.drawEllipse(c, 11, 11)
        elif self.color is not None:
            g.setPen(QPen(self.tema["subtext1"], 1))
            q = QColor(self.color)
            q.setAlpha(255)
            g.setBrush(q)
            g.drawEllipse(c, 7.5, 7.5)
            if self.isChecked():
                g.setBrush(Qt.NoBrush)
                g.setPen(QPen(self.tema["mauve"], 2))
                g.drawEllipse(c, 11, 11)
        else:
            g.setPen(Qt.NoPen)
            if self.isChecked() or self.underMouse():
                g.setBrush(self.tema["mauve"] if self.isChecked() else self.tema["surface2"])
                g.drawRoundedRect(QRectF(1, 4, 24, 26), 7, 7)
            g.setBrush(self.tema["base"] if self.isChecked() else self.tema["text"])
            g.drawEllipse(c, self.punto, self.punto)


class Pildora(QWidget):
    """Barra flotante translúcida como las de Serpantinum."""

    def __init__(self, padre, tema, piezas, vertical=False):
        super().__init__(padre)
        self.tema = tema
        self.setAttribute(Qt.WA_NoMousePropagation)
        self.setCursor(Qt.ArrowCursor)
        l = QBoxLayout(QBoxLayout.TopToBottom if vertical else QBoxLayout.LeftToRight, self)
        l.setContentsMargins(4, 4, 4, 4)
        l.setSpacing(1)
        for p in piezas:
            if p is None:
                s = QWidget()
                s.setFixedSize(*((34, 7) if vertical else (9, 34)))
                l.addWidget(s)
            else:
                l.addWidget(p, 0, Qt.AlignCenter)
        l.setSizeConstraint(QBoxLayout.SetFixedSize)

    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        c = self.tema["mantle"]
        c.setAlphaF(max(self.tema.opacidad, 0.9))      # sobre papel blanco hace falta más opacidad
        g.setBrush(c)
        g.setPen(QPen(self.tema["surface2"], 1))
        r = self.tema.radio + 2
        g.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), r, r)

    def mousePressEvent(self, e):
        e.accept()

    def wheelEvent(self, e):
        e.accept()


COLORES = [("Negro", "#111111"), ("Rojo", "#e5383b"), ("Azul", "#2667ff"), ("Verde", "#1a936f"),
           ("Naranja", "#ff6a00"), ("Morado", "#8e44ec"), ("Blanco", "#ffffff")]
COLORES_R = [("Amarillo", "#ffe13c"), ("Verde", "#7dff8a"), ("Celeste", "#74dcff"), ("Rosa", "#ff8fd0"),
             ("Naranja", "#ffb347")]
GROSORES = {"lapiz": (0.8, 1.4, 2.3, 4.0), "resaltador": (8, 12, 18, 26), "borrador": (3, 6, 12, 24), "texto": (10, 14, 20, 30)}
HERRAMIENTAS = [("lapiz", "Lápiz (P)", "P"), ("resaltador", "Resaltador (H)", "H"),
                ("borrador", "Borrador (E) · otra vez: por partes / trazo entero", "E"),
                ("texto", "Texto (A) · clic en un texto para editarlo", "A"),
                ("seleccion", "Seleccionar, mover y cambiar tamaño (S)", "S"), ("mano", "Desplazar (M)", "M"), None,
                ("linea", "Línea (L) · Shift: ángulos de 15°", "L"), ("flecha", "Flecha (F)", "F"),
                ("rect", "Rectángulo (R) · Shift: cuadrado", "R"), ("elipse", "Elipse (C) · Shift: círculo", "C"),
                ("triangulo", "Triángulo (T)", "T")]


class Ventana(QMainWindow):
    def __init__(self, tema):
        super().__init__()
        self.tema = tema
        self.setMinimumSize(420, 320)
        self.resize(1100, 800)
        self.setAcceptDrops(True)
        self.l = Lienzo(tema)
        self.setCentralWidget(self.l)
        B = lambda *a, **k: Boton(tema, *a, **k)
        self.b_guardar = B("guardar", tr("Guardar (Ctrl+S)"), self.guardar)
        self.b_des, self.b_reh = B("deshacer", tr("Deshacer (Ctrl+Z)"), self.l.deshacer), B("rehacer", tr("Rehacer (Ctrl+Y)"), self.l.rehacer)
        self.b_exp = B("exportar", tr("Exportar: PDF, imagen o copiar"), self.menu_exportar)
        self.b_menu = B("menu", tr("Menú"), self.menu)
        self.b_pag = B("", tr("Ir a una página"), self.ir_pagina, texto="1/1")
        self.b_zoom = B("", tr("Ajustar al ancho (Ctrl+0)"), self.l.ajustar_ancho, texto="100%")
        v = self.l
        self.p_arch = Pildora(v, tema, [self.b_menu, B("abrir", tr("Abrir PDF o .xopp (Ctrl+O)"), self.abrir), self.b_guardar,
                                        self.b_exp, None, self.b_des, self.b_reh])
        self.b_mas_pag = B("pagina", tr("Páginas"), self.menu_paginas)
        self.b_noche = B("luna", tr("Modo noche (N): solo cambia la pantalla"), self.alternar_noche, marcable=True)
        self.b_rep = B("repaso", tr("Modo repaso (V): tapa lo resuelto para intentarlo otra vez"), self.alternar_repaso, marcable=True)
        self.b_sim = B("crono", tr("Simulacro con tiempo (Ctrl+T)"), self.clic_sim, marcable=True)
        self.b_dest = B("", tr("Mostrar u ocultar tu solución (Espacio)"), self.destapar, texto=tr("Destapar"))
        self.p_rep = Pildora(v, tema, [self.b_dest, None, B("", tr("Termina el repaso y deja los dos"), lambda: self.fin_repaso(True), texto=tr("Quedarme el intento")),
                                       B("", tr("Termina el repaso y vuelve a como estaba"), lambda: self.fin_repaso(False), texto=tr("Borrar intento"))])
        self.p_rep.hide()
        self.sim = self.v_res = None
        self.b_reloj = B("", tr("Tiempo que queda"), texto="00:00")
        self.b_prob = B("", tr("Problema en curso"), texto=tr("Problema {n}", n=1))
        self.b_pausa = B("", tr("Detener o seguir el reloj"), self.pausar_sim, texto=tr("Pausa"))
        self.p_sim = Pildora(v, tema, [self.b_reloj, self.b_prob, None, B("", tr("Resuelto, al siguiente (Enter)"), lambda: self.marcar_sim("hecho"), texto=tr("Hecho")),
                                       B("", tr("Dejarlo para el final"), lambda: self.marcar_sim("saltado"), texto=tr("Saltar")), None,
                                       self.b_pausa, B("", tr("Acabar y ver el resultado"), self.fin_sim, texto=tr("Terminar"))])
        self.p_sim.hide()
        self.t_sim = QTimer(self, interval=250, timeout=self.tic)
        self.p_ver = Pildora(v, tema, [self.b_noche, self.b_rep, self.b_sim, None, self.b_mas_pag, self.b_pag, None, B("menos", tr("Alejar (Ctrl+-)"), lambda: v.poner_zoom(v.zoom / 1.2)),
                                       self.b_zoom, B("mas", tr("Acercar (Ctrl++)"), lambda: v.poner_zoom(v.zoom * 1.2))])
        self.bh, piezas = {}, []
        for h in HERRAMIENTAS:
            if h is None:
                piezas.append(None)
                continue
            self.bh[h[0]] = b = B(h[0], tr(h[1]), lambda n=h[0]: self.elegir(n), marcable=True)
            piezas.append(b)
            QShortcut(QKeySequence(h[2]), self, lambda n=h[0]: self.elegir(n))
        self.b_auto = B("figuras", tr("Reconocer figuras al dibujar (G)"), self.alternar_auto, marcable=True)
        piezas.insert(7, self.b_auto)
        self.p_herr = Pildora(v, tema, piezas, vertical=True)
        self.p_estilo = None
        self.toast = QLabel(v)
        self.toast.setAlignment(Qt.AlignCenter)
        self.toast.hide()
        self.t_toast = QTimer(self, singleShot=True, timeout=self.toast.hide)
        for k, f in (("Ctrl+O", self.abrir), ("Ctrl+S", self.guardar), ("Ctrl+Shift+S", self.guardar_como),
                     ("Ctrl+E", self.exportar), ("Ctrl+N", self.nuevo),
                     ("Ctrl+C", self.copiar_pagina), ("Ctrl+Shift+C", lambda: self.recortar(True)), ("Escape", self.cancelar_recorte),
                     ("Ctrl+V", self.pegar), ("N", self.alternar_noche), ("V", self.alternar_repaso), ("Space", self.destapar), ("Ctrl+T", self.nuevo_sim),
                     ("Return", lambda: self.marcar_sim("hecho")), ("Enter", lambda: self.marcar_sim("hecho")), ("Ctrl+Z", v.deshacer), ("Ctrl+Y", v.rehacer),
                     ("Ctrl+Shift+Z", v.rehacer), ("Ctrl++", lambda: v.poner_zoom(v.zoom * 1.2)),
                     ("Ctrl+=", lambda: v.poner_zoom(v.zoom * 1.2)), ("Ctrl+-", lambda: v.poner_zoom(v.zoom / 1.2)),
                     ("Ctrl+0", v.ajustar_ancho), ("G", self.alternar_auto), ("Del", v.borrar_sel), ("Backspace", v.borrar_sel), ("Ctrl+D", v.duplicar_sel),
                     ("Ctrl+G", self.ir_pagina), ("PgDown", lambda: v.ir_a(v.pag_centro() + 1)),
                     ("PgUp", lambda: v.ir_a(v.pag_centro() - 1)), ("Home", lambda: v.ir_a(0)),
                     ("End", lambda: v.ir_a(len(v.tops) - 1)),
                     ("F11", lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())):
            QShortcut(QKeySequence(k), self, f)
        self.leer_conf()
        v.estado.connect(self.pintar_estado)
        v.estado.connect(v.colocar_editor)
        v.aviso.connect(self.avisar)
        v.recortado.connect(self._recorte_listo)
        tema.cambio.connect(self.aplicar_tema)
        self.guardado_auto, self.hilo_auto, self.error_auto = None, None, None
        self.copia = self.cerrojo = None          # copia de recuperación de esta ventana
        self.t_auto = QTimer(self, interval=20000, timeout=self.autoguardar)
        self.t_auto.start()
        self.aplicar_tema()
        self.elegir("lapiz")
        v.cargar(Documento())

    # ----- aspecto
    def aplicar_tema(self):
        QApplication.instance().setStyleSheet(self.tema.qss())
        c = self.tema.c
        if self.b_noche.isChecked():
            self.l.poner_noche(self.tema.noche())
        self.toast.setStyleSheet(f"background: {c['mauve']}; color: {c['base']}; border-radius: {self.tema.radio}px; padding: 8px 14px; font-weight: bold;")
        self.colocar()
        for w in self.findChildren(QWidget):
            w.update()

    def avisar(self, t, ms=2200):
        self.toast.setText(teclas(t))
        self.toast.adjustSize()
        self.toast.show()
        self.toast.raise_()
        self.t_toast.start(ms)
        self.colocar()

    def colocar(self):
        W, H, m = self.l.width(), self.l.height(), 10
        chico = 26 if H < 560 else 34
        for b in list(self.bh.values()) + [self.b_auto]:
            if b.lado != chico:
                b.lado = chico
                b._medir()
        for p in (self.p_arch, self.p_ver, self.p_herr, self.p_estilo, self.p_rep, self.p_sim):
            if p:
                p.adjustSize()
        self.p_arch.move(m, m)
        self.p_ver.move(W - self.p_ver.width() - m - 6, m)
        abajo = self.p_arch.y() + self.p_arch.height()
        if self.p_ver.x() < self.p_arch.x() + self.p_arch.width() + 8:
            self.p_ver.move(m, abajo + 6)
            abajo = self.p_ver.y() + self.p_ver.height()
        for p in (self.p_rep, self.p_sim):
            if p.isVisible():
                p.move(max((W - p.width()) // 2, m), abajo + 8)
                if p.x() < m + self.p_herr.width() + 8:
                    abajo = p.y() + p.height()
        self.p_herr.move(m, max(abajo + 8, (H - self.p_herr.height()) // 2))
        base = H - m - 4
        if self.p_estilo:
            x = max((W - self.p_estilo.width()) // 2, m + self.p_herr.width() + 8)
            self.p_estilo.move(min(x, max(m, W - self.p_estilo.width() - m)), base - self.p_estilo.height())
            base = self.p_estilo.y() - 8
        self.toast.move((W - self.toast.width()) // 2, base - self.toast.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.colocar()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, lambda: (self.colocar(), self.l.ajustar_ancho()))

    def pintar_estado(self):
        v = self.l
        a = self.b_pag.poner_texto(f"{v.pag_centro() + 1}/{len(v.doc.paginas)}")
        b = self.b_zoom.poner_texto(f"{round(v.zoom * 75)}%")
        if a or b:
            QTimer.singleShot(0, self.colocar)
        self.b_des.setEnabled(bool(v.hechos) and (not v.foto or v.hay_intento))
        self.b_reh.setEnabled(bool(v.deshechos))
        d = v.doc
        n = os.path.basename(d.ruta or d.origen or tr("Sin título"))
        self.setWindowTitle(("• " if v.sucio else "") + n + " — Trazo")

    def elegir(self, h):
        v = self.l
        if v.vivo or v.pag_act:
            return self.bh[h].setChecked(h == v.herr) if h in self.bh else None
        if h == "borrador" and v.herr == h:
            v.borr_entero = not v.borr_entero
            self.avisar(tr("Borrador: trazo entero" if v.borr_entero else "Borrador: por partes"))
        v.poner_herr(h)
        for n, b in self.bh.items():
            b.setChecked(n == h)
        self.barra_estilo()

    def alternar_auto(self):
        self.l.auto = not self.l.auto
        self.b_auto.setChecked(self.l.auto)
        self.avisar(tr("Reconocer figuras: activado" if self.l.auto else "Reconocer figuras: desactivado"))

    def barra_estilo(self):
        if self.p_estilo:
            self.p_estilo.hide()
            self.p_estilo.deleteLater()
            self.p_estilo = None
        v, piezas = self.l, []
        if v.herr in ("mano", "recorte"):
            return self.colocar()
        k = v.pluma()
        if v.herr != "borrador":
            lista = COLORES_R if k == "resaltador" else COLORES
            actual = v.color[k].name()
            for n, c in lista:
                m = Muestra(self.tema, tr(n), lambda c=c: self.poner_color(QColor(c)), color=QColor(c) if k == "resaltador" else color_noche(QColor(c), v.noche))
                m.setChecked(c == actual)
                piezas.append(m)
            otro = Muestra(self.tema, tr("Otro color…"), self.otro_color, arcoiris=True)
            otro.setChecked(all(c != actual for _, c in lista))
            piezas.append(otro)
        if v.herr != "seleccion":
            if piezas:
                piezas.append(None)
            g = "borrador" if v.herr == "borrador" else k
            if v.editor:
                v.ed.update(color=QColor(v.color[k]), tam=v.ancho[k])
                v.colocar_editor()
            val = v.radio_borr if g == "borrador" else v.ancho[k]
            for i, w in enumerate(GROSORES[g]):
                m = Muestra(self.tema, tr("Tamaño" if g == "texto" else "Grosor") + f" {w}", lambda w=w: self.poner_grosor(w), punto=1.8 + i * 1.7)
                m.setChecked(w == val)
                piezas.append(m)
        self.p_estilo = Pildora(v, self.tema, piezas)
        self.p_estilo.show()
        self.colocar()

    def poner_color(self, c):
        v = self.l
        if v.herr == "seleccion":
            v.recolorear_sel(c)
            if not v.sel:
                v.color["lapiz"] = c
        else:
            k = v.pluma()
            c.setAlpha(140 if k == "resaltador" else 255)
            v.color[k] = c
        v.poner_herr(v.herr)
        QTimer.singleShot(0, self.barra_estilo)

    def otro_color(self):
        c = QColorDialog.getColor(self.l.color[self.l.pluma()], self, tr("Elige un color"))
        if c.isValid():
            self.poner_color(c)
        else:
            QTimer.singleShot(0, self.barra_estilo)

    def poner_grosor(self, w):
        v = self.l
        if v.herr == "borrador":
            v.radio_borr = float(w)
        else:
            v.ancho[v.pluma()] = float(w)
        v.poner_herr(v.herr)
        QTimer.singleShot(0, self.barra_estilo)

    # ----- menús
    def _menu(self, boton, opciones):
        m = QMenu(self)
        for o in opciones:
            if o is None:
                m.addSeparator()
            elif callable(o):
                o(m)
            else:
                a = QAction(teclas(o[0]), m)
                a.triggered.connect(lambda _=False, f=o[1]: f())
                m.addAction(a)
        m.exec(boton.mapToGlobal(QPoint(0, boton.height() + 8)))
        m.deleteLater()

    def menu(self):
        rec = [r for r in self.recientes if os.path.exists(r)][:6]
        ops = [(tr("Nuevo  (Ctrl+N)"), self.nuevo), (tr("Abrir…  (Ctrl+O)"), self.abrir), None,
               (tr("Guardar  (Ctrl+S)"), self.guardar), (tr("Guardar como…  (Ctrl+Shift+S)"), self.guardar_como),
               (tr("Exportar a PDF…  (Ctrl+E)"), self.exportar), None,
               (tr("Simulacro con tiempo…  (Ctrl+T)"), self.nuevo_sim), (tr("Mis simulacros"), self.historial)]
        if rec:
            ops += [None] + [(os.path.basename(r).replace("&", "&&"), lambda r=r: self.abrir(r)) for r in rec]
        self._menu(self.b_menu, ops + [None, self._ajustes])

    def _ajustes(self, m):
        """Submenú Ajustes: todo se aplica al momento y se recuerda."""
        v, aj = self.l, m.addMenu(tr("Ajustes"))

        def grupo(titulo, opciones, actual, poner):
            s = aj.addMenu(titulo)
            for n, val in opciones:
                a = s.addAction(n)
                a.setCheckable(True)
                a.setChecked(val == actual)
                a.triggered.connect(lambda _=False, n=n, val=val: (poner(val), self.guardar_conf(), self.avisar(f"{titulo}: {n.lower()}")))
        grupo(tr("Velocidad al bajar"), ((tr("Lenta"), 0.6), (tr("Normal"), 1.0), (tr("Rápida"), 1.6), (tr("Muy rápida"), 2.5)), v.vel,
              lambda x: setattr(v, "vel", x))
        grupo(tr("Movimiento suave"), ((tr("Activado"), True), (tr("Desactivado"), False)), v.suave,
              lambda x: (setattr(v, "suave", x), v.parar()))
        grupo(tr("El dedo, en pantalla táctil"), ((tr("Mueve la hoja"), False), (tr("Dibuja"), True)), v.dedo_dibuja,
              lambda x: setattr(v, "dedo_dibuja", x))
        grupo(tr("Tamaño mínimo de figura"), ((tr("Pequeño"), 14.0), (tr("Normal"), 28.0), (tr("Grande"), 55.0)), formas.TAM_MIN,
              lambda x: setattr(formas, "TAM_MIN", x))
        grupo(tr("Memoria para páginas"), (("80 MB", 80), ("160 MB", 160), ("300 MB", 300), ("600 MB", 600)), v.ren.limite >> 20,
              v.ren.poner_limite)
        grupo("Idioma / Language", [(n, k) for k, n in idioma.IDIOMAS.items()], self.idioma, self.cambiar_idioma)
        grupo(tr("Colores de la app"), [(tr("Los de Serpantinum") if self.tema.hay_serp else tr("Predeterminados"), "Serpantinum")] + [(tr(n), n) for n in PALETAS] + [(tr("Elegir un color…"), "propio")],
              self.tema.nombre, self.poner_paleta)

    def cambiar_idioma(self, cual):
        self.idioma = cual                         # la ventana ya está armada: vale desde la próxima vez
        QTimer.singleShot(0, lambda: self.avisar({"es": "Cierra y vuelve a abrir Trazo para verlo en español",
                                                  "en": "Close and reopen Trazo to see it in English"}[cual], 5000))

    def poner_paleta(self, n):
        ac = None
        if n == "propio":
            q = QColorDialog.getColor(QColor(self.tema.acento), self, tr("Color de los iconos"))
            if not q.isValid():
                return
            ac = q.name()
        self.tema.poner(n, ac)
        self.barra_estilo()

    # ----- modos
    def alternar_noche(self):
        v = self.l
        v.cerrar_texto()
        v.poner_noche(None if v.noche else self.tema.noche())
        self.b_noche.setChecked(bool(v.noche))
        self.barra_estilo()

    def alternar_repaso(self):
        v = self.l
        if v.vivo or v.pag_act or self.sim:
            if self.sim:
                self.avisar(tr("Termina primero el simulacro"))
            return self.b_rep.setChecked(bool(v.foto))
        if v.foto:
            self.preguntar_repaso()
        else:
            v.empezar_repaso()
            self.avisar(tr("Tu solución está tapada. ¡Inténtalo de nuevo!"), 3000)
        self.barra_repaso()

    def barra_repaso(self):
        f = self.l.foto
        self.b_rep.setChecked(bool(f))
        self.b_sim.setChecked(bool(self.sim))
        self.p_rep.setVisible(bool(f) and not self.sim)
        self.b_dest.poner_texto(tr("Tapar") if self.l.destapado else tr("Destapar"))
        QTimer.singleShot(0, self.colocar)

    def destapar(self):
        if self.sim:
            return self.avisar(tr("Nada de mirar: el simulacro sigue"))
        if self.l.foto:
            self.l.destapado = not self.l.destapado
            self.l.viewport().update()
            self.barra_repaso()

    def fin_repaso(self, conservar):
        self.l.terminar_repaso(conservar)
        self.barra_repaso()

    def preguntar_repaso(self):
        """Termina el repaso; False si se cancela."""
        v = self.l
        v.cerrar_texto()
        if v.hay_intento:
            m = QMessageBox(self)
            m.setWindowTitle("Trazo")
            m.setText(tr("¿Qué hago con tu nuevo intento?"))
            b = m.addButton(tr("Borrarlo"), QMessageBox.DestructiveRole)
            q = m.addButton(tr("Conservarlo"), QMessageBox.AcceptRole)
            m.addButton(tr("Seguir repasando"), QMessageBox.RejectRole)
            m.exec()
            if m.clickedButton() not in (b, q):
                return False
            self.fin_repaso(m.clickedButton() is q)
        else:
            self.fin_repaso(False)
        return True

    # ----- simulacro
    def clic_sim(self):
        if self.sim:
            self.avisar(tr("El simulacro está en marcha: usa Terminar para acabarlo"))
        else:
            self.nuevo_sim()
        self.b_sim.setChecked(bool(self.sim))

    def nuevo_sim(self):
        v = self.l
        if self.sim or v.vivo or v.pag_act:
            return
        if v.foto and not self.preguntar_repaso():
            return
        v.cerrar_texto()
        d = QDialog(self)
        d.setWindowTitle(tr("Simulacro con tiempo"))
        f = QFormLayout(d)
        f.setContentsMargins(20, 18, 20, 16)
        f.setSpacing(10)

        def num(valor, hasta):
            s = QSpinBox()
            s.setRange(1, hasta)
            s.setValue(valor)
            return s
        pag, mins = num(v.pag_centro() + 1, len(v.doc.paginas)), num(self.sim_conf[0], 600)
        a, b = num(self.sim_conf[1], 999), num(self.sim_conf[2], 999)
        papel = QCheckBox(tr("Sin corregir figuras, como en papel"))
        papel.setChecked(True)
        for t, w in ((tr("Empezar en la página"), pag), (tr("Minutos"), mins), (tr("Del problema"), a), (tr("Al problema"), b)):
            f.addRow(t, w)
        f.addRow(papel)
        n = QLabel(tr("Se tapa lo que ya resolviste y no se puede destapar hasta el final."))
        n.setWordWrap(True)
        f.addRow(n)
        bb = QDialogButtonBox()
        bb.addButton(tr("Empezar"), QDialogButtonBox.AcceptRole)
        bb.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        f.addRow(bb)
        if d.exec() == QDialog.Accepted:
            p, q = sorted((a.value(), b.value()))
            self.sim_conf = [mins.value(), p, q]
            self.empezar_sim(pag.value() - 1, mins.value(), p, q, papel.isChecked())
        d.deleteLater()

    def empezar_sim(self, pag, minutos, a, b, papel=True):
        v, d = self.l, self.l.doc
        s = simulacro.Simulacro(d.ruta or d.origen or tr("Sin título"), minutos, a, b)
        s.datos["papel"] = papel
        v.empezar_repaso()
        self._poner_sim(s)
        v.ir_a(pag)
        self.avisar(tr("¡Empieza! Enter cuando termines cada problema"), 3500)

    def _poner_sim(self, s):
        """Pone en marcha un simulacro nuevo o uno recuperado."""
        v, self.sim = self.l, s
        self.sim_auto, self.sim_avisos = v.auto, [t for t in (300, 60) if t < s.total - s.usado]
        if s.datos.get("papel"):
            v.auto = False
            self.b_auto.setChecked(False)
        self.b_pausa.poner_texto(tr("Seguir") if s.pausado else tr("Pausa"))
        self.p_sim.show()
        self.barra_repaso()
        self.sim_guardado = s.usado
        self.tic()
        self.t_sim.start()
        self._guardar_sim(s.registro())
        self.t_auto.setInterval(10000)
        self.autoguardar()

    def tic(self):
        s = self.sim
        if not s:
            return
        q = s.avanzar()
        if any([self.b_reloj.poner_texto(simulacro.mmss(math.ceil(q))), self.b_prob.poner_texto(tr("Problema {n}", n=s.actual))]):
            self.colocar()
        if self.sim_avisos and q <= self.sim_avisos[0]:
            t = self.sim_avisos.pop(0)
            self.avisar(tr("Quedan 5 minutos") if t == 300 else tr("Queda 1 minuto"), 4000)
        if s.usado - self.sim_guardado >= 10:      # si se apaga la PC, los tiempos quedan
            self.sim_guardado = s.usado
            self._guardar_sim(s.registro())
        if q <= 0:
            self.l.soltar()
            self.fin_sim(tiempo=True)

    def marcar_sim(self, estado):
        s = self.sim
        if not s or self.l.pag_act:
            return
        if s.pausado:
            return self.avisar(tr("Está en pausa"))
        if not s.marcar(estado, self.l.pag_centro() + 1):
            return self.fin_sim()
        self.sim_guardado = s.usado
        self._guardar_sim(s.registro())
        self.tic()

    def pausar_sim(self):
        self.sim.pausar()
        self.b_pausa.poner_texto(tr("Seguir") if self.sim.pausado else tr("Pausa"))
        self.colocar()

    def fin_sim(self, tiempo=False, mostrar=True):
        s, self.sim = self.sim, None
        if not s:
            return
        self.t_sim.stop()
        self.t_auto.setInterval(20000)
        s.terminar(self.l.pag_centro() + 1)
        self.l.auto = self.sim_auto
        self.b_auto.setChecked(self.l.auto)
        self.p_sim.hide()
        self.barra_repaso()
        reg = s.registro()
        self._guardar_sim(reg)
        if mostrar:
            self.resultado(reg, tr("¡Se acabó el tiempo!") if tiempo else tr("Simulacro terminado"))

    def _guardar_sim(self, reg):
        try:
            simulacro.guardar(reg)
        except OSError as e:
            self.avisar(tr("No pude guardar el resultado: {e}", e=e), 6000)

    def resultado(self, reg, titulo):
        """Ventana aparte y no bloqueante, para comparar con tu solución mientras calificas."""
        if self.v_res:
            self.v_res.close()
        d = self.v_res = QDialog(self)
        d.setWindowTitle(tr("Resultado del simulacro"))
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.destroyed.connect(lambda *_: setattr(self, "v_res", None) if self.v_res is d else None)
        l = QVBoxLayout(d)
        l.setContentsMargins(20, 18, 20, 16)
        l.setSpacing(10)
        t = QLabel(titulo)
        t.setStyleSheet("font-size: 17px; font-weight: bold;")
        res = QLabel()
        l.addWidget(t)
        l.addWidget(res)
        caja, sc = QWidget(), QScrollArea()
        g = QGridLayout(caja)
        g.setHorizontalSpacing(8)
        P = reg["problemas"]

        def resumen():
            c = {k: sum(p["nota"] == k for p in P.values()) for k in ("bien", "mal", "duda")}
            h = sum(p["estado"] == "hecho" for p in P.values())
            res.setText(tr("{h} de {t} hechos en {u}   ·   {b} bien, {m} mal, {d} con duda", h=h, t=len(P),
                           u=simulacro.mmss(reg["usado"]), b=c["bien"], m=c["mal"], d=c["duda"]))

        def nota(n, k, botones):
            P[n]["nota"] = "" if P[n]["nota"] == k else k
            for q, b in botones.items():
                b.setChecked(P[n]["nota"] == q)
            resumen()
            self._guardar_sim(reg)
        lento = max((p["seg"] for p in P.values()), default=0)
        for f, (n, p) in enumerate(P.items()):
            ir = Boton(self.tema, "", tr("Ir a su página") if p["pag"] else tr("No llegaste a este"),
                       (lambda q=p["pag"]: self.l.ir_a(q - 1)) if p["pag"] else None, texto=tr("Problema {n}", n=n))
            g.addWidget(ir, f, 0, Qt.AlignLeft)
            g.addWidget(QLabel(simulacro.mmss(p["seg"]) + (tr("  el más lento") if p["seg"] == lento and lento and len(P) > 1 else "")), f, 1)
            g.addWidget(QLabel(tr({"hecho": "", "saltado": "saltado", "pendiente": "sin resolver"}[p["estado"]])), f, 2)
            bs = {}
            for k, (q, tx) in enumerate((("bien", tr("Bien")), ("mal", tr("Mal")), ("duda", tr("Duda")))):
                bs[q] = b = Boton(self.tema, "", tx, None, marcable=True, texto=tx)
                b.setChecked(p["nota"] == q)
                b.clicked.connect(lambda _=False, n=n, q=q, bs=bs: nota(n, q, bs))
                g.addWidget(b, f, 3 + k)
        g.setColumnStretch(2, 1)
        sc.setWidget(caja)
        sc.setWidgetResizable(True)
        sc.setFrameShape(QFrame.NoFrame)
        sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        l.addWidget(sc, 1)
        fila = QBoxLayout(QBoxLayout.LeftToRight)
        if self.l.foto:
            b = QPushButton(tr("Ver / tapar mi solución"))
            b.setAutoDefault(False)
            b.clicked.connect(lambda: self.destapar())
            fila.addWidget(b)
        fila.addStretch(1)
        b = QPushButton(tr("Listo"))
        b.clicked.connect(d.close)
        fila.addWidget(b)
        l.addLayout(fila)
        resumen()
        d.resize(560, min(210 + 42 * len(P), 620))
        d.show()

    def historial(self):
        lista = [r for r in simulacro.leer() if not self.sim or r["id"] != self.sim.datos["id"]]
        if not lista:
            return self.avisar(tr("Todavía no hay simulacros: empieza uno con Ctrl+T"), 3500)
        d = QDialog(self)
        d.setWindowTitle(tr("Mis simulacros"))
        l = QVBoxLayout(d)
        l.setContentsMargins(20, 18, 20, 16)
        c = self.tema.c

        def tabla(titulo, filas, accion):
            t = QLabel(titulo)
            t.setStyleSheet("font-weight: bold;")
            l.addWidget(t)
            w = QListWidget()
            w.setStyleSheet(f"QListWidget {{ background: {c['mantle']}; border: none; border-radius: {self.tema.radio}px; padding: 6px; }}"
                            f"QListWidget::item {{ padding: 6px; }} QListWidget::item:selected {{ background: {c['mauve']}; color: {c['base']}; border-radius: 6px; }}")
            for tx, dato in filas:
                i = QListWidgetItem(tx)
                i.setData(Qt.UserRole, dato)
                w.addItem(i)
            w.itemActivated.connect(lambda i: accion(i.data(Qt.UserRole)))
            l.addWidget(w, 1)
        nom = lambda a: sin_trazo(os.path.splitext(os.path.basename(a))[0])
        filas = []
        for r in reversed(lista):
            P = r["problemas"].values()
            filas.append((tr("{f}  ·  {a}  ·  {b} bien de {t}  ·  {u} de {m} min", f=r["fecha"], a=nom(r["archivo"]),
                             b=sum(p["nota"] == "bien" for p in P), t=len(P), u=simulacro.mmss(r["usado"]), m=r["minutos"]) + (tr("  ·  interrumpido") if r.get("en_curso") else ""), r))
        tabla(tr("Simulacros (doble clic: ver o calificar)"), filas, lambda r: (d.accept(), self.resultado(r, tr("Simulacro del {f}", f=r["fecha"]))))
        rep = [(tr("{a}  ·  problema {n}  ·  {m}", a=nom(a), n=n, m=tr(m)) + (tr("  ·  pág. {g}", g=g) if g else ""), (a, g)) for a, n, m, g in simulacro.por_repetir(lista)]

        def ir(x):
            a, g = x
            d.accept()
            if a != (self.l.doc.ruta or self.l.doc.origen):
                if not os.path.exists(a):
                    return self.avisar(tr("No encuentro ese archivo"))
                self.abrir(a)
                if a != (self.l.doc.ruta or self.l.doc.origen):
                    return
            if g:
                self.l.ir_a(g - 1)
        if rep:
            tabla(tr("Para repetir (doble clic: ir a la página)"), rep, ir)
        d.resize(640, 520)
        d.exec()
        d.deleteLater()

    def _en_repaso(self):
        if self.l.foto:
            self.avisar(tr("Termina primero el repaso"))
        return bool(self.l.foto)

    # ----- pegar
    def pegar(self):
        v, md = self.l, QApplication.clipboard().mimeData()
        if v.vivo or v.pag_act:
            return
        im = QImage()
        if md.hasImage():
            im = QImage(md.imageData())
        if im.isNull():
            im = next((q for q in (QImage(u.toLocalFile()) for u in md.urls() if u.isLocalFile()) if not q.isNull()), im)
        if not im.isNull():
            self.elegir("seleccion")
            v.pegar_imagen(im)
            return self.avisar(tr("Imagen pegada: muévela, o arrastra el punto de la esquina para cambiar el tamaño"), 3500)
        t = limpiar(md.text()).strip() if md.hasText() and not md.hasUrls() else ""
        if not t:
            return self.avisar(tr("No hay ninguna imagen ni texto copiado"))
        i = v.pag_centro()
        r = v.rect_pag(i).intersected(QRectF(v.viewport().rect()))
        x, y = v.a_pag(r.center(), i)
        self.elegir("seleccion")
        el = nuevo_texto(t[:5000], 0, 0, v.ancho["texto"], v.color["texto"], len(v.doc.paginas[i].capas) - 1)
        v.insertar(i, el.movido(max(10, x - el.caja.width() / 2), max(10, y - el.caja.height() / 2)))


    def menu_paginas(self):
        v = self.l
        self._menu(self.b_mas_pag, [(tr("Agregar " + n), lambda e=e: v.agregar_pagina(e)) for n, e in
                                    (("cuadriculada", "graph"), ("rayada", "lined"), ("punteada", "dotted"), ("en blanco", "plain"))]
                   + [None, (tr("Más espacio a la derecha"), lambda: v.mas_espacio(0.5, 0)), (tr("Más espacio abajo"), lambda: v.mas_espacio(0, 0.5)),
                      (tr("Quitar espacio extra"), v.quitar_espacio), None, (tr("Quitar esta página"), v.quitar_pagina)])

    def ir_pagina(self):
        n, ok = QInputDialog.getInt(self, tr("Ir a"), tr("Página:"), self.l.pag_centro() + 1, 1, len(self.l.doc.paginas))
        if ok:
            self.l.ir_a(n - 1)

    # ----- archivos
    def _preguntar(self, texto, *botones):
        """Devuelve el número del botón elegido. El último es el que no cambia nada: Esc equivale a ese."""
        m = QMessageBox(self)
        m.setWindowTitle("Trazo")
        m.setText(texto)
        bs = [m.addButton(t, QMessageBox.ActionRole) for t in botones]
        m.setDefaultButton(bs[0])
        m.setEscapeButton(bs[-1])
        m.exec()
        n = next((i for i, b in enumerate(bs) if b is m.clickedButton()), len(bs) - 1)
        m.deleteLater()
        return n

    def _clave(self, doc):
        return os.path.join(DIR_AUTO, hashlib.sha1((doc.ruta or doc.origen or "sin-titulo").encode("utf-8", "surrogateescape")).hexdigest()[:16])

    def _copias(self, doc):
        """Copias que dejó una ventana que se cerró mal, la más nueva primero. Las de ventanas abiertas no cuentan."""
        libres = []
        for p in glob.glob(glob.escape(self._clave(doc)) + "*.xopp"):
            q = QLockFile(p + ".lock")
            q.setStaleLockTime(0)
            if q.tryLock(0):
                q.unlock()
            elif q.error() == QLockFile.LockError.LockFailedError:
                if QSysInfo.machineHostName() in q.getLockInfo() or not any(q.getLockInfo()):
                    continue
                q.removeStaleLockFile()            # el equipo cambió de nombre desde entonces
            libres.append(p)
        return sorted(libres, key=os.path.getmtime, reverse=True)

    def _usar_copia(self, ruta):
        """Cada ventana escribe en su propia copia y la reserva, para que dos no se pisen."""
        self._soltar_copia()
        os.makedirs(DIR_AUTO, exist_ok=True)
        q = QLockFile(ruta + ".lock")
        q.setStaleLockTime(0)
        q.tryLock(0)
        self.copia, self.cerrojo = ruta, q

    def _soltar_copia(self):
        if self.hilo_auto:
            self.hilo_auto.join()                  # que no reaparezca después de borrarla
        if self.cerrojo:
            self.cerrojo.unlock()
        self.copia = self.cerrojo = self.guardado_auto = None

    def autoguardar(self):
        """En otro hilo: los trazos son inmutables, basta con una foto de las páginas."""
        v = self.l
        if self.error_auto:
            self.avisar(tr("No pude autoguardar: {e}", e=self.error_auto), 6000)
            self.error_auto = None
        if self.hilo_auto and self.hilo_auto.is_alive():
            return
        if v.vivo or v.pag_act:
            return
        if not (v.sucio or v.hay_intento or self.sim):
            return self._quitar_auto()             # ya no hay nada que recuperar
        sim = self.sim.datos["id"] if self.sim else None
        estado = (v._version(), bool(v.foto), sim)
        if estado != self.guardado_auto:
            try:
                if not self.copia:
                    self._usar_copia(f"{self._clave(v.doc)}-{uuid.uuid4().hex[:8]}.xopp")
            except OSError as e:
                self.error_auto = e
                return
            doc, ruta, (fotos, intento), repaso = v.doc, self.copia, v.foto_total(), bool(v.foto)

            def tarea():
                try:
                    doc.escribir(ruta, fotos, intento, repaso, sim)
                except Exception as e:
                    self.error_auto, self.guardado_auto = e, None      # se reintenta en la próxima vuelta
            self.guardado_auto = estado
            self.hilo_auto = threading.Thread(target=tarea)
            self.hilo_auto.start()

    def _quitar_auto(self):
        """Borra la copia de esta ventana: lo suyo ya se guardó o se descartó."""
        ruta = self.copia
        self._soltar_copia()
        if ruta and os.path.exists(ruta):
            os.unlink(ruta)

    def confirmar(self):
        """True si se puede dejar el documento actual."""
        self.cancelar_recorte()
        self.l.soltar()
        if self.sim:
            if QMessageBox.question(self, "Trazo", tr("Hay un simulacro en marcha.\n¿Lo termino ahora?")) != QMessageBox.Yes:
                return False
            self.fin_sim(mostrar=False)
        if self.l.foto and not self.preguntar_repaso():
            return False
        if not self.l.sucio:
            self._quitar_auto()
            return True
        m = QMessageBox(self)
        m.setWindowTitle("Trazo")
        m.setText(tr("Hay cambios sin guardar."))
        g = m.addButton(tr("Guardar"), QMessageBox.AcceptRole)
        s = m.addButton(tr("Salir sin guardar"), QMessageBox.DestructiveRole)
        m.addButton(tr("Cancelar"), QMessageBox.RejectRole)
        m.setDefaultButton(g)
        m.exec()
        if m.clickedButton() is g:
            return self.guardar()
        if m.clickedButton() is s:
            self._quitar_auto()
            return True
        return False

    def nuevo(self):
        if self.confirmar():
            self.l.cargar(Documento())

    def abrir(self, ruta=None):
        if not self.confirmar():
            return
        if not ruta:
            d = self.l.doc.ruta or self.l.doc.origen or (self.recientes[0] if self.recientes else CASA + "/")
            ruta, _ = QFileDialog.getOpenFileName(self, tr("Abrir"), os.path.dirname(d), tr("Apuntes y PDF (*.xopp *.pdf);;Todo (*)"))
            if not ruta:
                return
        self.cargar_ruta(ruta)

    def cargar_ruta(self, ruta):
        try:
            doc = Documento.abrir(ruta)
        except Exception as e:
            return QMessageBox.warning(self, "Trazo", tr("No pude abrir el archivo.\n\n{e}", e=e))
        copia = self._elegir_copia(doc)
        apuntes = None if copia else self._apuntes_de(doc)
        if apuntes:
            r = self._preguntar(tr("Ya tienes apuntes de este archivo:\n{a}\n\n¿Los abro?", a=os.path.basename(apuntes)),
                                tr("Abrir mis apuntes"), tr("Empezar de cero"), tr("Cancelar"))
            if r == 0:
                return self.cargar_ruta(apuntes)
            if r == 2:
                return
        ruta = os.path.abspath(ruta)
        self.recientes = [ruta] + [r for r in self.recientes if r != ruta][:11]
        self._poner(doc, copia)

    def _apuntes_de(self, doc):
        """Los últimos apuntes que Trazo guardó junto a este PDF (o .xopp ajeno), si hay."""
        if doc.ruta or not doc.origen:
            return None
        base = os.path.splitext(doc.origen)[0]
        l = [p for p in glob.glob(glob.escape(base) + " (Trazo*.xopp") if re.fullmatch(r" \(Trazo(?: \d+)?\)\.xopp", p[len(base):])]
        return max(l, key=os.path.getmtime, default=None)

    def _elegir_copia(self, doc):
        for p in self._copias(doc):
            cuando = time.strftime(tr("%d/%m/%Y a las %H:%M"), time.localtime(os.path.getmtime(p)))
            r = self._preguntar(tr("Trazo se cerró sin guardar.\nHay una copia del {f}.\n\n¿Recupero esos cambios?", f=cuando),
                                tr("Recuperar"), tr("Borrar la copia"), tr("Ahora no"))
            if r == 0:
                return p
            if r == 2:
                return None                        # sigue ahí: volverá a preguntar
            try:
                sim = Documento.abrir(p).sim_id
            except Exception:
                sim = None
            reg = sim and simulacro.en_curso(sim)
            if reg:
                reg.pop("en_curso")
                self._guardar_sim(reg)
            os.unlink(p)
        return None

    def _recuperar(self, doc):
        self._poner(doc, self._elegir_copia(doc))

    def _poner(self, doc, copia=None):
        """Muestra el documento, o su copia de recuperación."""
        self._soltar_copia()
        avisos, intento, repaso, sim, recuperado = list(doc.avisos), [], False, None, False
        if copia:
            try:
                a = Documento.abrir(copia)
                a.ruta, a.origen = doc.ruta, doc.origen
                if a.falta_pdf and doc.pdf:
                    a.pdf = doc.pdf
                doc, repaso, sim, recuperado = a, a.repaso, a.sim_id, True
                avisos += a.avisos
                for p in a.paginas:
                    els = [e for e in p.elementos if id(e) in a.intento]
                    if els:
                        intento.append((p, els))
                        p.elementos = [e for e in p.elementos if id(e) not in a.intento]
                self._usar_copia(copia)            # se borrará al guardar, no antes
            except Exception as e:
                avisos.append(tr("La copia de recuperación no se pudo leer: {e}", e=e))
        self.l.cargar(doc)
        if recuperado:
            self.l.marca = -1                      # sigue pendiente de guardar
            if repaso:
                self.l.seguir_repaso(intento)
                reg = sim and simulacro.en_curso(sim)
                if reg:
                    self._poner_sim(simulacro.Simulacro.reanudar(reg))
                    self.avisar(tr("Simulacro recuperado y en pausa: pulsa Seguir"), 5000)
        self.barra_repaso()
        self.pintar_estado()
        if avisos:
            QMessageBox.warning(self, "Trazo", "\n".join(avisos[:8]))
        if doc.falta_pdf:
            self._buscar_pdf()

    def _buscar_pdf(self):
        d = self.l.doc
        while self._preguntar(tr("No encuentro el PDF de fondo:\n{a}\n\nTus apuntes están a salvo. Si lo moviste, dime dónde está.", a=d.pdf),
                              tr("Buscar PDF…"), tr("Seguir sin el fondo")) == 0:
            r, _ = QFileDialog.getOpenFileName(self, tr("Buscar el PDF"), os.path.dirname(d.ruta or d.origen or CASA), "PDF (*.pdf)")
            if not r:
                continue
            if d.sirve_pdf(r):
                d.pdf = r
                self.l.ren.abrir(r, self.l.noche)
                self.l.marca = -1                  # hay que guardar la ubicación nueva
                self.pintar_estado()
                return self.l.viewport().update()
            QMessageBox.warning(self, "Trazo", tr("Ese PDF no se puede leer o tiene menos páginas que tus apuntes."))

    def _propuesta(self):
        d = self.l.doc
        o = d.ruta or d.origen
        if not o:
            return os.path.join(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or CASA, tr("Apuntes.xopp"))
        if d.ruta:
            return o
        base, n = os.path.splitext(o)[0], 2
        p = base + " (Trazo).xopp"
        while os.path.exists(p):                   # nunca proponer reemplazar otros apuntes
            p, n = f"{base} (Trazo {n}).xopp", n + 1
        return p

    def guardar(self):
        self.l.cerrar_texto()
        r = self.l.doc.ruta
        if r:
            return self._guardar_en(r)
        p = self._propuesta()
        if self.l.doc.origen:                       # el original de Xournal++ nunca se pisa
            return self._guardar_en(p)
        return self.guardar_como()

    def guardar_como(self):
        self.l.cerrar_texto()
        r, _ = QFileDialog.getSaveFileName(self, tr("Guardar como"), self._propuesta(), tr("Apuntes (*.xopp)"))
        if not r:
            return False
        if not r.endswith(".xopp"):
            r += ".xopp"
            if os.path.exists(r) and QMessageBox.question(self, "Trazo", tr("Ya existe {a}. ¿Lo reemplazo?", a=os.path.basename(r))) != QMessageBox.Yes:
                return False
        return self._guardar_en(r)

    def _guardar_en(self, ruta):
        try:
            self.l.doc.escribir(ruta, self.l.foto)
        except Exception as e:
            QMessageBox.critical(self, "Trazo", tr("No se guardó.\n\n{e}", e=e))
            return False
        self._quitar_auto()
        self.l.doc.ruta = ruta
        self.l.marca = self.l.rep_ver if self.l.foto else self.l._version()
        self.recientes = [ruta] + [r for r in self.recientes if r != ruta][:11]
        self.avisar(tr("Guardado: ") + os.path.basename(ruta) + (tr(" (sin el intento del repaso)") if self.l.foto else ""))
        self.pintar_estado()
        return True

    def exportar(self):
        self.l.cerrar_texto()
        if self._en_repaso():
            return
        d = self.l.doc
        base = sin_trazo(os.path.splitext(d.ruta or d.origen or os.path.join(CASA, tr("Apuntes")))[0])
        r, _ = QFileDialog.getSaveFileName(self, tr("Exportar a PDF"), base + tr(" (anotado).pdf"), "PDF (*.pdf)")
        if not r:
            return
        r = r if r.endswith(".pdf") else r + ".pdf"
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d.exportar_pdf(r)
            error = None
        except Exception as e:
            error = e
        QApplication.restoreOverrideCursor()
        if error:
            QMessageBox.critical(self, "Trazo", tr("No se exportó.\n\n{e}", e=error))
        else:
            self.avisar(tr("Exportado: ") + os.path.basename(r))

    # ----- imágenes
    def menu_exportar(self):
        self._menu(self.b_exp, [(tr("Todo a PDF…  (Ctrl+E)"), self.exportar), None,
                                (tr("Copiar página como imagen  (Ctrl+C)"), self.copiar_pagina),
                                (tr("Copiar un recorte  (Ctrl+Shift+C)"), lambda: self.recortar(True)), None,
                                (tr("Guardar página como PNG…"), self.guardar_pagina),
                                (tr("Guardar un recorte como PNG…"), lambda: self.recortar(False))])

    def _imagen(self, i, zona=None):
        self.l.cerrar_texto()
        if self._en_repaso():
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            im, error = self.l.doc.imagen(i, zona), None
        except Exception as e:
            im, error = None, e
        QApplication.restoreOverrideCursor()
        if error:
            QMessageBox.warning(self, "Trazo", tr("No pude crear la imagen.\n\n{e}", e=error))
        return im

    def _copiar(self, i, zona=None):
        im = self._imagen(i, zona)
        if im is not None:
            QApplication.clipboard().setImage(im)
            self.avisar(tr("Recorte copiado · pégalo con Ctrl+V") if zona else tr("Página {n} copiada · pégala con Ctrl+V", n=i + 1))

    def _guardar_png(self, i, zona=None):
        im = self._imagen(i, zona)
        if im is None:
            return
        d = self.l.doc
        base = sin_trazo(os.path.splitext(d.ruta or d.origen or os.path.join(CASA, tr("Apuntes")))[0])
        nombre = tr("{a} - pág {n} (recorte).png" if zona else "{a} - pág {n}.png", a=base, n=i + 1)
        r, _ = QFileDialog.getSaveFileName(self, tr("Guardar imagen"), nombre, tr("Imagen PNG (*.png)"))
        if not r:
            return
        if not r.lower().endswith(".png"):
            r += ".png"
            if os.path.exists(r) and QMessageBox.question(self, "Trazo", tr("Ya existe {a}. ¿Lo reemplazo?", a=os.path.basename(r))) != QMessageBox.Yes:
                return
        if im.save(r, "PNG"):
            self.avisar(tr("Imagen guardada: ") + os.path.basename(r))
        else:
            QMessageBox.critical(self, "Trazo", tr("No se pudo guardar la imagen en esa carpeta."))

    def copiar_pagina(self):
        self._copiar(self.l.pag_centro())

    def guardar_pagina(self):
        self._guardar_png(self.l.pag_centro())

    def recortar(self, copiar):
        v = self.l
        if v.vivo or v.pag_act:
            return
        if v.herr != "recorte":
            self.herr_previa = v.herr
        self.rec_copiar = copiar
        self.elegir("recorte")
        self.avisar(tr("Arrastra sobre la parte que quieres · Esc cancela"), 5000)

    def cancelar_recorte(self):
        v = self.l
        v.cerrar_texto()
        if v.herr == "recorte":
            v.pag_act = v.sel_caja = v.sel_pag = None
            self.toast.hide()
            self.elegir(self.herr_previa)

    def _recorte_listo(self, i, zona):
        if zona.width() < 5 or zona.height() < 5:
            return self.avisar(tr("Muy pequeño: arrastra un poco más"))
        self.elegir(self.herr_previa)
        (self._copiar if self.rec_copiar else self._guardar_png)(i, zona)

    def dragEnterEvent(self, e):
        if any(u.toLocalFile().lower().endswith((".pdf", ".xopp", ".png", ".jpg", ".jpeg", ".webp")) for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        r = e.mimeData().urls()[0].toLocalFile()
        if r.lower().endswith((".pdf", ".xopp")):
            return self.abrir(r)
        im = QImage(r)
        if im.isNull():
            return self.avisar(tr("No pude leer esa imagen"))
        self.elegir("seleccion")
        self.l.pegar_imagen(im)

    # ----- ajustes
    def leer_conf(self):
        d = {}
        try:
            with open(os.path.join(DIR_CONF, "ajustes.json"), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            pass
        v = self.l
        self.idioma = d.get("idioma", idioma.actual)
        self.sim_conf = d.get("simulacro", [30, 1, 10])
        self.recientes = d.get("recientes", [])
        v.auto = d.get("auto", True)
        self.b_auto.setChecked(v.auto)
        self.tema.poner(d.get("paleta", "Serpantinum"), d.get("acento"))
        if d.get("noche"):
            v.noche = self.tema.noche()
            self.b_noche.setChecked(True)
        v.vel, v.suave = float(d.get("vel", 1.0)), bool(d.get("suave", True))
        formas.TAM_MIN = float(d.get("figura_min", formas.TAM_MIN))
        v.ren.poner_limite(int(d.get("memoria_mb", LIMITE_RAM >> 20)))
        v.dedo_dibuja = bool(d.get("dedo_dibuja", False))
        v.borr_entero = d.get("borr_entero", False)
        v.radio_borr = d.get("radio_borr", v.radio_borr)
        for k in ("lapiz", "resaltador", "texto"):
            v.ancho[k] = d.get("ancho", {}).get(k, v.ancho[k])
            v.color[k] = QColor(d.get("color", {}).get(k, v.color[k].name(QColor.HexArgb)))

    def guardar_conf(self):
        v = self.l
        os.makedirs(DIR_CONF, exist_ok=True)
        with open(os.path.join(DIR_CONF, "ajustes.json"), "w", encoding="utf-8") as f:
            json.dump(dict(idioma=self.idioma, simulacro=self.sim_conf, paleta=self.tema.nombre, acento=self.tema.acento, noche=bool(v.noche), vel=v.vel, suave=v.suave, figura_min=formas.TAM_MIN, memoria_mb=v.ren.limite >> 20, recientes=self.recientes, auto=v.auto, dedo_dibuja=v.dedo_dibuja, borr_entero=v.borr_entero, radio_borr=v.radio_borr, ancho=v.ancho,
                           color={k: c.name(QColor.HexArgb) for k, c in v.color.items()}), f, indent=1, ensure_ascii=False)

    def closeEvent(self, e):
        if self.confirmar():
            self.guardar_conf()
            self._soltar_copia()
            self.t_auto.stop()
            self.l.ren.cerrar()
            e.accept()
        else:
            e.ignore()


class App(QApplication):
    """En macOS los archivos abiertos desde Finder llegan como evento, no como argumento."""
    ventana, pendiente = None, None

    def event(self, e):
        if e.type() == QEvent.FileOpen and e.file():
            if self.ventana:
                self.ventana.abrir(e.file())
            else:
                self.pendiente = e.file()
            return True
        return super().event(e)


def autoprueba(app, salida):
    """Para el programa empaquetado: abre, dibuja con el proceso del PDF y exporta."""
    import tempfile
    texto = "bien"
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            a, b = os.path.join(t, "a.pdf"), os.path.join(t, "b.pdf")
            Documento().exportar_pdf(a)
            d = Documento.abrir(a)
            d.paginas[0].elementos.append(Trazo([(100, 100), (300, 300)], 5, QColor("red")))
            d.exportar_pdf(b)
            r = Renderizador()
            r.abrir(b)
            k = (0, 595, 842, 0, 0, 595, 842)
            fin = time.monotonic() + 60
            while r.dame(k) is None:
                r.pedir([k])
                if time.monotonic() > fin:
                    raise TimeoutError("el proceso del PDF no respondió")
                time.sleep(0.05)
            c = r.dame(k).pixelColor(200, 200)
            r.cerrar()
            if c.red() < 200 or c.green() > 80:
                raise ValueError(f"el trazo no salió en el PDF: {c.name()}")
            if QIcon(os.path.join(AQUI, "trazo.svg")).pixmap(32).isNull() or reconocer([(0, 0), (50, 1), (100, 0), (150, 1)])[0] != "línea":
                raise ValueError("faltan el icono o las figuras")
    except Exception as e:
        texto = f"{type(e).__name__}: {e}"
    with open(salida, "w", encoding="utf-8") as f:
        f.write(texto)
    return int(texto != "bien")


def elegir_idioma(app, tema):
    """La primera vez pregunta el idioma y lo recuerda; después solo lo lee."""
    ruta, d = os.path.join(DIR_CONF, "ajustes.json"), {}
    try:
        with open(ruta, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        pass
    if d.get("idioma") not in idioma.IDIOMAS:
        tema.poner(d.get("paleta", "Serpantinum"), d.get("acento"))
        m = QMessageBox()
        m.setWindowTitle("Trazo")
        m.setStyleSheet(tema.qss())
        m.setText("Elige tu idioma\nChoose your language")
        bs = {k: m.addButton(n, QMessageBox.ActionRole) for k, n in idioma.IDIOMAS.items()}
        propio = idioma.del_sistema()
        m.setDefaultButton(bs[propio])
        m.setEscapeButton(bs[propio])              # cerrar la pregunta: el del sistema
        m.exec()
        d["idioma"] = next((k for k, b in bs.items() if b is m.clickedButton()), propio)
        try:
            os.makedirs(DIR_CONF, exist_ok=True)
            with open(ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1, ensure_ascii=False)
            os.replace(ruta + ".tmp", ruta)
        except OSError:
            pass                                   # volverá a preguntar
    idioma.poner(app, d["idioma"])


def main():
    if WINDOWS:                             # para que la barra de tareas muestre el icono de Trazo
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("trazo.app")
    app = App(sys.argv)
    app.setApplicationName("Trazo")
    if "--autoprueba" in sys.argv:
        return autoprueba(app, sys.argv[-1])
    app.setDesktopFileName("trazo")
    app.setWindowIcon(QIcon(os.path.join(AQUI, "trazo.svg")))
    if WINDOWS or MAC:
        app.setStyle("Fusion")              # el estilo nativo ignora parte de los colores
    tema = Tema()
    app.setQuitOnLastWindowClosed(False)    # al responder el idioma todavía no hay ventana
    elegir_idioma(app, tema)
    app.setQuitOnLastWindowClosed(True)
    v = Ventana(tema)
    v.show()
    args = [a for a in app.arguments()[1:] if not a.startswith("-")]
    app.ventana = v
    if args or app.pendiente:
        QTimer.singleShot(50, lambda: v.cargar_ruta(args[0] if args else app.pendiente))
    elif v._copias(Documento()):
        QTimer.singleShot(50, lambda: v._recuperar(Documento()))
    return app.exec()
