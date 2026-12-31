"""Modelo del documento, lectura/escritura de .xopp (Xournal++) y exportación a PDF."""
import base64
import copy
import gzip
import json
import math
import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QPointF, QRect, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize,
                           QPainter, QPainterPath, QPainterPathStroker, QPdfWriter, QPen, QPolygonF)
from PySide6.QtPdf import QPdfDocument, QPdfDocumentRenderOptions

from . import __version__
from .idioma import tr
from .noche import color_noche, imagen_noche

CREADOR = "Trazo " + __version__
NO_XML = re.compile(r"[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def limpiar(t):
    """Quita los caracteres invisibles que XML no admite: con uno solo, el .xopp ya no abriría."""
    return NO_XML.sub("", re.sub("\r\n?|\x0b|\x0c", "\n", t))


def leer_xml(datos):
    """Devuelve (raíz, reparado). Trazo 1.2.0 podía guardar caracteres prohibidos: se rescata lo demás."""
    try:
        return ET.fromstring(datos), False
    except ET.ParseError:
        t = datos.decode("utf-8", "replace")
        t = re.sub(r"&#(\d{1,7});", lambda m: "" if int(m[1]) > 0x10ffff or NO_XML.match(chr(int(m[1]))) else m[0], t)
        return ET.fromstring(NO_XML.sub("", t).encode()), True


def sin_trazo(base):
    """'hoja (Trazo)' y 'hoja (Trazo 2)' son apuntes de 'hoja'."""
    return re.sub(r" \(Trazo(?: \d+)?\)$", "", base)


def color_xopp(s, defecto="#000000ff"):
    nombres = {"black": "#000000ff", "blue": "#3333ccff", "red": "#ff0000ff", "green": "#008000ff",
               "gray": "#808080ff", "lightblue": "#00c0ffff", "lightgreen": "#00ff00ff",
               "magenta": "#ff00ffff", "orange": "#ff8000ff", "yellow": "#ffff00ff", "white": "#ffffffff"}
    s = nombres.get(s, s or defecto)
    try:
        return QColor(int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16), int(s[7:9] or "ff", 16))
    except ValueError:
        return QColor(0, 0, 0)


def a_xopp(c):
    return "#%02x%02x%02x%02x" % (c.red(), c.green(), c.blue(), c.alpha())


class Trazo:
    """Inmutable: mover o partir un trazo crea otro. Así deshacer solo guarda listas."""

    def __init__(self, puntos, ancho, color, tool="pen", anchos=None, attrs=None, capa=0):
        self.p, self.ancho, self.color, self.tool = puntos, ancho, color, tool
        self.anchos = anchos if anchos and len(anchos) >= len(puntos) - 1 else None
        self.attrs, self.capa = attrs or {}, capa
        m = max([ancho] + (self.anchos or [])) / 2 + 0.5
        xs, ys = [q[0] for q in puntos], [q[1] for q in puntos]
        self.caja = QRectF(min(xs) - m, min(ys) - m, max(xs) - min(xs) + 2 * m, max(ys) - min(ys) + 2 * m)
        self._path = self._txt = None

    def copia(self, puntos, anchos=None):
        return Trazo(puntos, self.ancho, self.color, self.tool, anchos, dict(self.attrs), self.capa)

    def movido(self, dx, dy):
        return self.copia([(x + dx, y + dy) for x, y in self.p], self.anchos)

    def _contorno(self):
        """Polígono de ancho variable (presión del lápiz)."""
        p, w = self.p, self.anchos
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        izq, der = [], []
        n = len(p)
        ax = ay = None
        for i in range(n):
            x0, y0 = p[max(i - 1, 0)]
            x1, y1 = p[min(i + 1, n - 1)]
            dx, dy = x1 - x0, y1 - y0
            L = math.hypot(dx, dy)
            r = w[min(i, n - 2)] / 2
            x, y = p[i]
            if L < 1e-6:
                path.addEllipse(QPointF(x, y), r, r)
                dx, dy, L = ax or 1, ay or 0, 1
            dx, dy = dx / L, dy / L
            if ax is not None and ax * dx + ay * dy < 0.8:
                path.addEllipse(QPointF(x, y), r, r)
            ax, ay = dx, dy
            izq.append(QPointF(x - dy * r, y + dx * r))
            der.append(QPointF(x + dy * r, y - dx * r))
        path.addPolygon(QPolygonF(der + izq[::-1]))
        path.closeSubpath()
        for i, r in ((0, w[0] / 2), (n - 1, w[n - 2] / 2)):
            path.addEllipse(QPointF(*p[i]), r, r)
        return path

    def escalado(self, k, ox, oy):
        n = self.copia([(ox + (x - ox) * k, oy + (y - oy) * k) for x, y in self.p], [w * k for w in self.anchos] if self.anchos else None)
        return Trazo(n.p, self.ancho * k, self.color, self.tool, n.anchos, n.attrs, self.capa)

    def coloreado(self, color):
        n = self.copia(self.p, self.anchos)
        n.color = QColor(color)
        n.color.setAlpha(self.color.alpha())
        return n

    def pintar(self, g, noche=None):
        resalta = self.tool == "highlighter"
        c = QColor(self.color)
        if noche:
            if resalta:                       # multiplicar sobre papel oscuro no se vería
                c.setAlpha(80)
                resalta = False
            else:
                c = color_noche(c, noche)
        if resalta:
            g.setCompositionMode(QPainter.CompositionMode_Multiply)
        if self.anchos and len(self.p) > 1:
            if self._path is None:
                self._path = self._contorno()
            g.fillPath(self._path, c)
        else:
            if self._path is None:
                self._path = QPainterPath(QPointF(*self.p[0]))
                for q in self.p[1:]:
                    self._path.lineTo(*q)
                if len(self.p) == 1:
                    self._path.lineTo(self.p[0][0] + 0.01, self.p[0][1])
            if self.attrs.get("fill"):
                f = QColor(c)
                f.setAlpha(int(float(self.attrs["fill"])))
                g.fillPath(self._path, f)
            pen = QPen(c, self.ancho, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            if self.attrs.get("capStyle") in ("butt", "square"):
                pen.setCapStyle(Qt.FlatCap if self.attrs["capStyle"] == "butt" else Qt.SquareCap)
            est = self.attrs.get("style")
            if est in ("dash", "dashdot", "dot"):
                pen.setStyle({"dash": Qt.DashLine, "dashdot": Qt.DashDotLine, "dot": Qt.DotLine}[est])
            g.strokePath(self._path, pen)
        if resalta:
            g.setCompositionMode(QPainter.CompositionMode_SourceOver)

    def distancia(self, x, y):
        mejor = 1e9
        p = self.p
        if len(p) == 1:
            return math.hypot(x - p[0][0], y - p[0][1])
        for (ax, ay), (bx, by) in zip(p, p[1:]):
            dx, dy = bx - ax, by - ay
            L = dx * dx + dy * dy
            t = 0 if L < 1e-12 else max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L))
            d = math.hypot(x - ax - t * dx, y - ay - t * dy)
            if d < mejor:
                mejor = d
        return mejor

    def toca(self, x, y, r):
        m = self.caja.adjusted(-r, -r, r, r)
        return m.contains(x, y) and self.distancia(x, y) <= r + self.ancho / 2

    def borrar_en(self, x, y, r):
        """Parte el trazo quitando lo que cae en el círculo. Devuelve los pedazos."""
        r += self.ancho / 4
        pts, w = [], []
        for i, (a, b) in enumerate(zip(self.p, self.p[1:])):
            n = 1
            L = math.dist(a, b)
            if L > r / 4:
                cerca = Trazo([a, b], 0, self.color).distancia(x, y) < r
                n = max(1, int(L / (r / 4))) if cerca else 1
            for k in range(n):
                pts.append((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))
                w.append(self.anchos[i] if self.anchos else self.ancho)
        pts.append(self.p[-1])
        w.append(w[-1] if w else self.ancho)
        trozos, actual = [], []
        for q, a in zip(pts, w):
            if math.hypot(q[0] - x, q[1] - y) < r:
                if len(actual) > 1:
                    trozos.append(actual)
                actual = []
            else:
                actual.append((q, a))
        if len(actual) > 1:
            trozos.append(actual)
        out = []
        for t in trozos:
            n = self.copia([q for q, _ in t], [a for _, a in t][:-1] if self.anchos else None)
            n.attrs.pop("fill", None)
            out.append(n)
        return out

    def xml(self):
        e = ET.Element("stroke", {**self.attrs, "tool": self.tool, "color": a_xopp(self.color)})
        w = [self.ancho] + (self.anchos[: len(self.p) - 1] if self.anchos else [])
        e.set("width", " ".join("%.6g" % v for v in w))
        if self._txt is None:                  # inmutable: se escribe una sola vez
            pts = self.p if len(self.p) > 1 else self.p * 2
            self._txt = " ".join("%.8g %.8g" % q for q in pts)
        e.text = self._txt
        return e


def nuevo_texto(texto, x, y, tam, color, capa=0, fuente="Sans"):
    n = ET.Element("text", font=fuente, size="%.6g" % tam, x="%.8g" % x, y="%.8g" % y, color=a_xopp(color))
    n.text = limpiar(texto)
    return Otro(n, capa)


def nueva_imagen(im, x, y, w, h, capa=0):
    if max(im.width(), im.height()) > 1800:       # una foto de celular pesaría demasiado
        im = im.scaled(1800, 1800, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    b = QBuffer()
    b.open(QIODevice.WriteOnly)
    im.save(b, "PNG")
    n = ET.Element("image", left="%.8g" % x, top="%.8g" % y, right="%.8g" % (x + w), bottom="%.8g" % (y + h))
    n.text = base64.b64encode(bytes(b.data())).decode()
    return Otro(n, capa)


class Otro:
    """Texto, imágenes y LaTeX de Xournal++: se muestran, se mueven y se conservan al guardar."""

    def __init__(self, nodo, capa=0):
        self.nodo, self.capa, self.img, self._osc = nodo, capa, None, (None, None)
        g = lambda k, d=0.0: float(nodo.get(k, d))
        if nodo.tag == "text":
            self.fuente = QFont(nodo.get("font", "Sans"))
            self.fuente.setPixelSize(max(1, round(g("size", 12) * 10)))
            fm = QFontMetricsF(self.fuente)
            self.lineas = (nodo.text or "").split("\n")
            self.alto = fm.height() / 10
            self.asc = fm.ascent() / 10
            an = max(fm.horizontalAdvance(l) for l in self.lineas) / 10
            self.caja = QRectF(g("x"), g("y"), an + 1, self.alto * len(self.lineas))
        else:
            self.caja = QRectF(g("left"), g("top"), g("right") - g("left"), g("bottom") - g("top"))
            try:
                datos = base64.b64decode(nodo.text or "")
                if nodo.tag == "image":
                    self.img = QImage.fromData(datos)
                elif datos[:4] == b"%PDF":
                    self.img = self._latex(datos)
            except ValueError:
                pass

    def _latex(self, datos):
        b = QBuffer()
        b.setData(QByteArray(datos))
        b.open(QIODevice.ReadOnly)
        d = QPdfDocument()
        d.load(b)
        if d.pageCount() < 1:
            return None
        s = d.pagePointSize(0) * 4
        im = d.render(0, s.toSize())
        d.close()
        return im

    def _con(self, **at):
        n = ET.Element(self.nodo.tag, {**self.nodo.attrib, **at})
        n.text = self.nodo.text
        return Otro(n, self.capa)

    def _transf(self, k, dx, dy):
        f = lambda v, d: "%.8g" % (float(v) * k + d)
        at = {q: f(v, dx if q in ("x", "left", "right") else dy) for q, v in self.nodo.attrib.items()
              if q in ("x", "y", "left", "right", "top", "bottom")}
        if "size" in self.nodo.attrib:
            at["size"] = "%.6g" % max(float(self.nodo.get("size")) * k, 1)
        return self._con(**at)

    def movido(self, dx, dy):
        return self._transf(1, dx, dy)

    def escalado(self, k, ox, oy):
        return self._transf(k, ox * (1 - k), oy * (1 - k))

    def coloreado(self, color):
        return self._con(color=a_xopp(color)) if self.nodo.tag == "text" else self

    def pintar(self, g, noche=None):
        if self.nodo.tag == "text":
            g.save()
            g.translate(self.caja.topLeft())
            g.scale(0.1, 0.1)
            g.setFont(self.fuente)
            g.setPen(color_noche(color_xopp(self.nodo.get("color")), noche))
            for i, l in enumerate(self.lineas):
                g.drawText(QPointF(0, (self.asc + i * self.alto) * 10), l)
            g.restore()
        elif self.img is not None and not self.img.isNull():
            im = self.img
            if noche:
                if self._osc[0] != noche:
                    self._osc = (noche, imagen_noche(im.copy(), noche))
                im = self._osc[1]
            g.drawImage(self.caja, im)

    def toca(self, x, y, r):
        return False   # el borrador solo quita trazos; esto se borra seleccionándolo

    def xml(self):
        return self.nodo


def _caja_visible(leer):
    """Lo que se ve de una página: CropBox dentro de MediaBox, como lo dibuja el visor."""
    def norma(c):
        x0, y0, x1, y1 = (float(v) for v in c)
        return [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)]
    m = norma(leer("/MediaBox") or [0, 0, 612, 792])
    c = norma(leer("/CropBox") or m)
    r = [max(m[0], c[0]), max(m[1], c[1]), min(m[2], c[2]), min(m[3], c[3])]
    return r if r[2] > r[0] and r[3] > r[1] else m


CAJAS = ("/MediaBox", "/CropBox", "/TrimBox", "/ArtBox", "/BleedBox")


def _igualar_cajas(fondo, paginas, salida):
    """Para qpdf, que encaja la TrimBox en vez de lo que se ve. Devuelve el PDF que hay que usar."""
    r = subprocess.run(["qpdf", "--json=2", "--json-key=pages", "--json-key=qpdf", fondo], capture_output=True)
    if r.returncode not in (0, 3):
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip()[-300:])
    j = json.loads(r.stdout)
    cab, objs = j["qpdf"]

    def ver(v):
        while isinstance(v, str) and re.fullmatch(r"\d+ \d+ R", v):
            v = objs.get("obj:" + v, {}).get("value")
        return v

    cambios = {}
    for n in set(paginas):
        ref = j["pages"][n - 1]["object"]
        pag = ver(ref)

        def leer(k):
            q, vistos = pag, 0
            while isinstance(q, dict) and vistos < 50:
                if q.get(k) is not None:
                    return [ver(x) for x in ver(q[k])]
                q, vistos = ver(q.get("/Parent")), vistos + 1
        caja = _caja_visible(leer)
        if any(leer(k) not in (None, caja) for k in CAJAS):
            cambios["obj:" + ref] = {"value": {**pag, **{k: caja for k in CAJAS}}}
    if not cambios:
        return fondo
    with open(salida + ".json", "w", encoding="utf-8") as f:
        json.dump({"qpdf": [cab, cambios]}, f)
    r = subprocess.run(["qpdf", fondo, "--update-from-json=" + salida + ".json", salida], capture_output=True, text=True)
    if r.returncode not in (0, 3):
        raise RuntimeError(r.stderr.strip()[-300:])
    return salida


def _poner_debajo(capa, fondo, pares, final):
    """Pone las páginas del PDF original debajo de los trazos. pares: (página de la capa, página del fondo)."""
    try:
        import pikepdf
    except ImportError:
        pikepdf = None
    if pikepdf:
        with pikepdf.open(capa) as c, pikepdf.open(fondo) as f:
            for a, b in pares:
                hoja, pag = c.pages[a - 1], f.pages[b - 1]

                def leer(k):
                    q = pag.obj
                    for _ in range(50):
                        if q is None or k in q:
                            break
                        q = q.get("/Parent")
                    return None if q is None or k not in q else list(q[k])
                caja = _caja_visible(leer)
                for k in CAJAS:
                    pag.obj[k] = pikepdf.Array(caja)
                hoja.add_underlay(pag, pikepdf.Rectangle(hoja.mediabox))
            c.save(final)
        return
    try:
        fondo = _igualar_cajas(fondo, [b for _, b in pares], final + ".fondo.pdf")
        r = subprocess.run(["qpdf", capa, "--underlay", fondo, "--to=" + ",".join(str(a) for a, _ in pares),
                            "--from=" + ",".join(str(b) for _, b in pares), "--", final], capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError(tr("Falta pikepdf o qpdf para exportar.")) from None
    if r.returncode not in (0, 3):    # 3 = solo avisos
        raise RuntimeError(r.stderr.strip()[-300:])


class Pagina:
    def __init__(self, w, h, fondo, capas=None):
        self.bw, self.bh = w, h                    # tamaño original, sin espacio extra
        self.w, self.h, self.fondo = w, h, fondo   # fondo: atributos de <background>
        self.capas = capas or [{}]
        self.elementos = []
        self.img = None

    @property
    def pdf(self):
        return int(self.fondo["pageno"]) - 1 if self.fondo.get("type") == "pdf" else None

    @property
    def ampliada(self):
        return (self.w, self.h) != (self.bw, self.bh)

    def foto(self):
        """Copia barata: comparte los trazos, que son inmutables."""
        p = copy.copy(self)
        p.elementos = list(self.elementos)
        return p

    def pintar_fondo(self, g, noche=None):
        """Papel liso, cuadriculado, rayado o punteado."""
        r = QRectF(0, 0, self.w, self.h)
        f = self.fondo
        g.fillRect(r, color_noche(color_xopp(f.get("color"), "#ffffffff"), noche))
        if self.img is not None and not self.img.isNull():
            g.drawImage(QRectF(0, 0, self.bw, self.bh), imagen_noche(self.img.copy(), noche) if noche else self.img)
        est = f.get("style", "plain")
        pen = QPen(QColor(64, 160, 255, 110), 0.5)
        g.setPen(pen)
        paso = 14.17
        nx, ny = int(self.w / paso), int(self.h / paso)
        if est == "graph":
            for i in range(1, nx + 1):
                g.drawLine(QPointF(i * paso, 0), QPointF(i * paso, self.h))
            for i in range(1, ny + 1):
                g.drawLine(QPointF(0, i * paso), QPointF(self.w, i * paso))
        elif est in ("lined", "ruled"):
            y = 80.0
            while y < self.h:
                g.drawLine(QPointF(0, y), QPointF(self.w, y))
                y += 24
            if est == "lined":
                g.setPen(QPen(QColor(255, 0, 128, 130), 0.5))
                g.drawLine(QPointF(72, 0), QPointF(72, self.h))
        elif est == "dotted":
            g.setPen(QPen(QColor(110, 120, 140), 1.1, Qt.SolidLine, Qt.RoundCap))
            g.drawPoints([QPointF(i * paso, j * paso) for i in range(1, nx + 1) for j in range(1, ny + 1)])


def pagina_nueva(estilo="graph", w=595.28, h=841.89):
    return Pagina(w, h, {"type": "solid", "color": "#ffffffff", "style": estilo})


class Documento:
    def __init__(self):
        self.paginas = [pagina_nueva()]
        self.pdf = None        # ruta del PDF de fondo
        self.ruta = None       # dónde se guarda
        self.origen = None     # archivo que se abrió
        self.avisos = []
        self.intento, self.repaso, self.sim_id = set(), False, None    # solo en copias de recuperación

    # ---------- abrir ----------
    @classmethod
    def abrir(cls, ruta, base=None):
        """base: carpeta para resolver el PDF cuando se lee una copia de recuperación."""
        ruta = os.path.abspath(ruta)
        with open(ruta, "rb") as f:
            cab = f.read(1024)
        return cls._abrir_pdf(ruta) if b"%PDF" in cab else cls._abrir_xopp(ruta, base)

    @classmethod
    def _abrir_pdf(cls, ruta):
        d = QPdfDocument()
        if d.load(ruta) != QPdfDocument.Error.None_:
            raise ValueError(tr("No pude leer el PDF (¿dañado o con contraseña?)"))
        doc = cls()
        doc.pdf = doc.origen = ruta
        doc.paginas = []
        for i in range(d.pageCount()):
            s = d.pagePointSize(i)
            doc.paginas.append(Pagina(s.width(), s.height(), {"type": "pdf", "pageno": str(i + 1)}))
        return doc

    @classmethod
    def _abrir_xopp(cls, ruta, base):
        with open(ruta, "rb") as f:
            datos = f.read()
        if datos[:2] == b"\x1f\x8b":
            datos = gzip.decompress(datos)
        raiz, reparado = leer_xml(datos)
        if raiz.tag != "xournal":
            raise ValueError(tr("No es un archivo de Xournal++"))
        doc = cls()
        doc.origen = ruta
        doc.repaso, doc.sim_id = raiz.get("trazoRepaso") == "1", raiz.get("trazoSim")
        if reparado:
            doc.avisos.append(tr("El archivo tenía caracteres dañados y lo reparé. Guárdalo para dejarlo bien."))
        if raiz.get("creator", "").startswith("Trazo"):
            doc.ruta = ruta
        carpeta = base or os.path.dirname(ruta)
        doc.paginas = []
        for np in raiz.iter("page"):
            nf = np.find("background")
            fondo = dict(nf.attrib) if nf is not None else {"type": "solid", "color": "#ffffffff", "style": "plain"}
            archivo, dominio = fondo.pop("filename", None), fondo.get("domain")
            if fondo.get("type") == "pdf":
                fondo.pop("domain", None)
                if archivo and not doc.pdf:
                    doc.pdf = os.path.join(carpeta, archivo) if dominio != "attach" else ruta + "." + archivo
            pag = Pagina(float(np.get("width")), float(np.get("height")), fondo, [])
            if fondo.get("type") == "pixmap":
                if archivo and dominio == "clone":
                    n = int(archivo)
                    if n < len(doc.paginas):
                        pag.fondo, pag.img = doc.paginas[n].fondo, doc.paginas[n].img
                elif archivo:
                    ab = os.path.join(carpeta, archivo) if dominio != "attach" else ruta + "." + archivo
                    pag.img = QImage(ab)
                    fondo.update(domain="absolute", filename=ab)
            if np.get("trazoBase"):
                pag.bw, pag.bh = (float(v) for v in np.get("trazoBase").split())
            for i, nc in enumerate(np.findall("layer")):
                pag.capas.append(dict(nc.attrib))
                for n in nc:
                    nuevo = n.attrib.pop("trazoIntento", None)
                    try:
                        if n.tag == "stroke":
                            v = [float(x) for x in (n.text or "").split()]
                            pts = list(zip(v[::2], v[1::2]))
                            if not pts:
                                continue
                            w = [float(x) for x in n.get("width", "1.41").split()]
                            at = {k: x for k, x in n.attrib.items() if k not in ("tool", "color", "width")}
                            pag.elementos.append(Trazo(pts, w[0], color_xopp(n.get("color")),
                                                       n.get("tool", "pen"), w[1:], at, i))
                        else:
                            pag.elementos.append(Otro(n, i))
                        if nuevo:
                            doc.intento.add(id(pag.elementos[-1]))
                    except (ValueError, TypeError) as e:
                        doc.avisos.append(tr("Un elemento de la página {n} no se pudo leer: {e}", n=len(doc.paginas) + 1, e=e))
            pag.capas = pag.capas or [{}]
            doc.paginas.append(pag)
        if not doc.paginas:
            doc.paginas = [pagina_nueva()]
        if doc.pdf and not os.path.exists(doc.pdf):
            # quizá se movió junto con los apuntes
            cerca = os.path.join(carpeta, re.split(r"[\\/]", doc.pdf)[-1])
            if doc.sirve_pdf(cerca):
                doc.pdf = cerca
        return doc

    @property
    def falta_pdf(self):
        return bool(self.pdf) and not os.path.exists(self.pdf) and any(p.pdf is not None for p in self.paginas)

    def sirve_pdf(self, ruta):
        """True si ese PDF se puede leer y tiene todas las páginas que usan los apuntes."""
        d = QPdfDocument()
        bien = os.path.exists(ruta) and d.load(ruta) == QPdfDocument.Error.None_
        bien = bien and d.pageCount() > max((p.pdf for p in self.paginas if p.pdf is not None), default=0)
        d.close()
        return bien

    # ---------- guardar ----------
    def escribir(self, ruta, paginas=None, intento=(), repaso=False, sim=None):
        """intento, repaso y sim: solo para las copias de recuperación."""
        raiz = ET.Element("xournal", creator=CREADOR, fileversion="4")
        if repaso:
            raiz.set("trazoRepaso", "1")
        if sim:
            raiz.set("trazoSim", str(sim))

        def nodo(e):
            n = e.xml()
            if id(e) in intento:
                t, n = n.text, ET.Element(n.tag, {**n.attrib, "trazoIntento": "1"})
                n.text = t
            return n
        ET.SubElement(raiz, "title").text = "Xournal++ document - see https://xournalpp.github.io/"
        primero = True
        for pag in paginas or self.paginas:
            np = ET.SubElement(raiz, "page", width="%.8g" % pag.w, height="%.8g" % pag.h)
            if pag.ampliada:
                np.set("trazoBase", "%.8g %.8g" % (pag.bw, pag.bh))
            f = dict(pag.fondo)
            if pag.pdf is not None and primero and self.pdf:
                f = {"type": "pdf", "domain": "absolute", "filename": os.path.abspath(self.pdf), "pageno": f["pageno"]}
                primero = False
            ET.SubElement(np, "background", f)
            for i, at in enumerate(pag.capas):
                nc = ET.SubElement(np, "layer", at)
                nc.extend(nodo(e) for e in pag.elementos if e.capa == i)
        xml = b'<?xml version="1.0" standalone="no"?>\n' + ET.tostring(raiz, "utf-8")
        try:
            ET.fromstring(xml)         # nunca decir "Guardado" de algo que después no abre
        except ET.ParseError as e:
            raise ValueError(tr("El archivo no se podría volver a abrir ({e}). El anterior sigue intacto.", e=e)) from None
        datos = gzip.compress(xml, 6)
        # primero a un temporal: si algo falla, el archivo anterior queda entero
        tmp = os.path.join(os.path.dirname(ruta), "." + os.path.basename(ruta) + ".tmp")
        try:
            with open(tmp, "wb") as f:
                f.write(datos)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, ruta)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _fondo_pdf(self, p, k, z):
        d = QPdfDocument()
        if d.load(self.pdf) != QPdfDocument.Error.None_:
            raise ValueError(tr("No pude leer el PDF de fondo: {a}", a=self.pdf))
        W, H = round(p.bw * k), round(p.bh * k)
        r = QRect(round(z.x() * k), round(z.y() * k), round(z.width() * k), round(z.height() * k))
        out = QImage(r.size(), QImage.Format_RGB32)
        out.fill(Qt.white)
        v = r.intersected(QRect(0, 0, W, H))
        if not v.isEmpty():
            op = QPdfDocumentRenderOptions()
            op.setScaledSize(QSize(W, H))
            op.setScaledClipRect(v)
            g = QPainter(out)
            g.drawImage(v.topLeft() - r.topLeft(), d.render(p.pdf, v.size(), op))
            g.end()
        d.close()
        return out

    def imagen(self, i, zona=None, ppp=220):
        """Página (o una zona, en puntos) como imagen con el fondo y los trazos."""
        p = self.paginas[i]
        hoja = QRectF(0, 0, p.w, p.h)
        z = hoja if zona is None else zona.intersected(hoja)
        k = min(ppp / 72, 6000 / max(z.width(), z.height()))
        im = QImage(max(1, round(z.width() * k)), max(1, round(z.height() * k)), QImage.Format_RGB32)
        im.fill(Qt.white)
        g = QPainter(im)
        if p.pdf is not None and self.pdf:
            try:
                g.drawImage(0, 0, self._fondo_pdf(p, k, z))
            except ValueError:
                g.end()
                raise
        g.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        g.scale(k, k)
        g.translate(-z.topLeft())
        if p.pdf is None:
            p.pintar_fondo(g)
        for e in p.elementos:
            e.pintar(g)
        g.end()
        im.setDotsPerMeterX(round(k * 72 / 0.0254))
        im.setDotsPerMeterY(round(k * 72 / 0.0254))
        return im

    def exportar_pdf(self, ruta):
        """Los trazos van como vectores sobre el PDF original, que no pierde calidad."""
        if self.pdf and os.path.abspath(ruta) == os.path.abspath(self.pdf):
            raise ValueError(tr("Ese es el PDF original; elige otro nombre."))
        if self.falta_pdf:
            raise ValueError(tr("No encuentro el PDF de fondo: {a}", a=self.pdf))
        with tempfile.TemporaryDirectory() as t:
            capa, final = os.path.join(t, "capa.pdf"), os.path.join(t, "final.pdf")
            wr = QPdfWriter(capa)
            wr.setResolution(1200)
            wr.setCreator(CREADOR)
            g = None
            for p in self.paginas:
                wr.setPageLayout(QPageLayout(QPageSize(QSizeF(p.w, p.h), QPageSize.Unit.Point, "", QPageSize.SizeMatchPolicy.ExactMatch),
                                             QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
                if g is None:
                    g = QPainter(wr)
                else:
                    wr.newPage()
                g.save()
                g.scale(1200 / 72, 1200 / 72)
                if p.pdf is None:
                    p.pintar_fondo(g)
                elif p.ampliada:              # qpdf no sabe dejar margen: esa página va como imagen a 300 ppp
                    g.drawImage(QRectF(0, 0, p.bw, p.bh), self._fondo_pdf(p, 300 / 72, QRectF(0, 0, p.bw, p.bh)))
                for e in p.elementos:
                    e.pintar(g)
                g.restore()
            g.end()
            con = [(i + 1, p.pdf + 1) for i, p in enumerate(self.paginas) if p.pdf is not None and not p.ampliada]
            if con and self.pdf:
                _poner_debajo(capa, self.pdf, con, final)
            else:
                final = capa
            with open(final, "rb") as a, open(ruta, "wb") as b:
                b.write(a.read())
