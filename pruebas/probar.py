"""Pruebas de Trazo en Linux, Windows y macOS:  python pruebas/probar.py"""
import ast
import faulthandler
import gzip
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(AQUI), AQUI]


def cargar():
    """Las importaciones van aquí: el proceso del PDF también lee este archivo al arrancar."""
    global QApplication, QColor, QEvent, QImage, QPainter, QMouseEvent, QPdfDocument, QPoint, QPointF, QPointingDevice, QTabletEvent, QTest, Qt
    global QMessageBox, QTimer, QWidget, idioma, Documento, Tema, Ventana, crear_pdf, pdf_con_cajas, nuevo_texto, Trazo, app, plataforma, reconocer, simulacro, tmp, ventana
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPointingDevice, QTabletEvent
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
    from ejemplo import crear_pdf, pdf_con_cajas
    from trazo import idioma, plataforma, simulacro, ventana
    from trazo.documento import Documento, Trazo, nuevo_texto
    from trazo.formas import reconocer
    from trazo.ventana import Tema, Ventana
    app = QApplication(["trazo"])
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    ventana.DIR_CONF, ventana.DIR_AUTO = os.path.join(tmp.name, "conf"), os.path.join(tmp.name, "auto")
    simulacro.ARCHIVO = os.path.join(tmp.name, "datos", "simulacros.json")
    crear_pdf(os.path.join(tmp.name, "hoja ñ.pdf"))


def esperar(cond, seg=20):
    fin = time.time() + seg
    while not cond():
        if time.time() > fin:
            return False
        app.processEvents()
        time.sleep(0.005)
    return True


def mano(v, n=30):
    """Une vértices imitando el pulso."""
    f = [(random.uniform(1, 3), random.uniform(0, 6), random.gauss(0, 1.5)) for _ in range(4)]
    out, N = [], n * (len(v) - 1)
    for a, b in zip(v, v[1:]):
        for i in range(n):
            s = len(out) / N * 6.28
            out.append((a[0] + (b[0] - a[0]) * i / n + sum(m * math.sin(w * s + q) for w, q, m in f[:2]),
                        a[1] + (b[1] - a[1]) * i / n + sum(m * math.sin(w * s + q) for w, q, m in f[2:])))
    return out + [v[-1]]


def diferencia(a, b, n=4):
    """Puntos distintos a 1/n de tamaño: ignora el suavizado de los bordes."""
    a, b = (q.scaled(a.width() // n, a.height() // n, Qt.IgnoreAspectRatio, Qt.SmoothTransformation) for q in (a, b))
    return sum(abs(a.pixelColor(x, y).lightness() - b.pixelColor(x, y).lightness()) > 45 for x in range(a.width()) for y in range(a.height()))


class Figuras(unittest.TestCase):
    CASOS = {"línea": [(0, 0), (180, 60)], "rectángulo": [(0, 0), (160, 0), (160, 90), (0, 90), (0, 0)],
             "triángulo": [(0, 0), (150, 0), (60, 120), (0, 0)], "flecha": [(0, 0), (180, 0), (160, 12), (180, 0), (160, -12)],
             "círculo": [(70 * math.cos(i / 40 * 6.283), 70 * math.sin(i / 40 * 6.283)) for i in range(41)],
             "elipse": [(90 * math.cos(i / 40 * 6.283), 50 * math.sin(i / 40 * 6.283)) for i in range(41)]}

    def test_reconoce(self):
        random.seed(3)
        for nombre, v in self.CASOS.items():
            bien = sum((reconocer(mano(v, 3 if len(v) > 9 else 30)) or [""])[0] == nombre for _ in range(60))
            self.assertGreaterEqual(bien, 50, nombre)

    def test_no_toca_letras(self):
        self.assertIsNone(reconocer([(x / 9, y / 9) for x, y in self.CASOS["círculo"]]))
        self.assertIsNone(reconocer([(300 + i * .5 * math.cos(i / 8), 300 + i * .5 * math.sin(i / 8)) for i in range(200)]))


class Idioma(unittest.TestCase):
    def tearDown(self):
        idioma.poner(app, "es")

    def test_todo_esta_traducido(self):
        """Cada texto pasa por tr(), existe en inglés y lleva los mismos huecos."""
        huecos = lambda t: sorted(re.findall(r"{(\w+)}", t))
        for es, en in idioma.EN.items():
            self.assertEqual(huecos(es), huecos(en), es)
        raiz = os.path.join(os.path.dirname(AQUI), "trazo")
        for f in ("ventana.py", "documento.py", "simulacro.py"):
            with open(os.path.join(raiz, f), encoding="utf-8") as a:
                arbol = ast.parse(a.read())
            docs = {id(n.body[0].value) for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Module)) and isinstance(n.body[0], ast.Expr)}

            def ver(n, dentro):
                if isinstance(n, ast.FunctionDef) and n.name in ("autoprueba", "elegir_idioma", "cambiar_idioma"):
                    return
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr":
                    for q in ast.walk(n.args[0]):
                        if isinstance(q, ast.Constant) and isinstance(q.value, str) and re.search(r"[A-ZÁ-Ú¿¡].*[a-z]{2}", q.value):
                            self.assertIn(q.value + ("cuadriculada" if q.value == "Agregar " else ""), idioma.EN, f"{f}:{q.lineno}")
                    for q in n.keywords:
                        ver(q, dentro)
                    return
                if dentro and isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                    self.assertFalse(re.search("[áéíóúñ¿¡]", n.value) and n.value not in ("línea", ".dañado"), f"sin tr(): {f}:{n.lineno} {n.value}")
                    self.assertFalse(n.value in idioma.EN and " " in n.value and n.value != "sin resolver", f"sin tr(): {f}:{n.lineno} {n.value}")
                for h in ast.iter_child_nodes(n):
                    ver(h, dentro or isinstance(n, (ast.FunctionDef, ast.Lambda)))
            ver(arbol, False)
        for n in [h[1] for h in ventana.HERRAMIENTAS if h] + [q[0] for q in ventana.COLORES + ventana.COLORES_R]:
            self.assertIn(n, idioma.EN)
        for n in Figuras.CASOS:
            self.assertIn(n.capitalize() + (" reconocida" if n in ("línea", "flecha", "elipse") else " reconocido"), idioma.EN)

    def test_la_ventana_en_ingles(self):
        idioma.poner(app, "en")
        w = Ventana(Tema())
        try:
            textos = []

            def leer(boton, opciones):              # sin abrir el menú, que esperaría un clic
                m = ventana.QMenu(w)
                for o in opciones:
                    if callable(o):
                        o(m)
                    elif o:
                        textos.append(plataforma.teclas(o[0]))
                textos.extend(ac.text() for q in [m] + m.findChildren(ventana.QMenu) for ac in q.actions())
            w._menu = leer
            w.menu(), w.menu_paginas(), w.menu_exportar()
            for h in ("lapiz", "resaltador", "borrador", "texto"):
                w.elegir(h)
                textos += [q.toolTip() for q in w.findChildren(QWidget)] + [getattr(q, "texto", None) or "" for q in w.findChildren(ventana.Boton)]
            self.assertIn("Save (Ctrl+S)" if not plataforma.MAC else "Save (⌘S)", textos)
            self.assertGreater(len(textos), 60)
            mal = {plataforma.teclas(es) for es, en in idioma.EN.items() if es != en} & set(textos)
            self.assertEqual(mal, set())
            self.assertIn("Untitled", w.windowTitle())
        finally:
            w.close()

    def test_pregunta_una_sola_vez(self):
        previo, ventana.DIR_CONF = ventana.DIR_CONF, os.path.join(tmp.name, "conf-idioma")
        ajustes = os.path.join(ventana.DIR_CONF, "ajustes.json")
        os.makedirs(ventana.DIR_CONF)
        with open(ajustes, "w", encoding="utf-8") as f:
            json.dump({"vel": 2.5, "paleta": "Bosque"}, f)       # alguien que ya usaba Trazo
        vistas = []

        def responder():
            m = app.activeModalWidget()
            if not isinstance(m, QMessageBox):
                return QTimer.singleShot(20, responder)
            vistas.append([b.text() for b in m.buttons()])
            next(b for b in m.buttons() if b.text() == "English").click()
        try:
            QTimer.singleShot(20, responder)
            ventana.elegir_idioma(app, Tema())
            self.assertEqual((idioma.actual, sorted(vistas[0])), ("en", ["English", "Español"]))
            ventana.elegir_idioma(app, Tema())                   # ya no pregunta
            w = Ventana(Tema())
            self.assertEqual((w.idioma, w.l.vel), ("en", 2.5))   # y respeta los demás ajustes
            w.cambiar_idioma("es")
            w.close()
            ventana.elegir_idioma(app, Tema())
            self.assertEqual((idioma.actual, len(vistas)), ("es", 1))
        finally:
            ventana.DIR_CONF = previo


class App(unittest.TestCase):
    def setUp(self):
        self.w = Ventana(Tema())
        self.w.resize(1000, 760)
        self.w.show()
        self.v = self.w.l
        self.v.auto = True
        self.pdf = os.path.join(tmp.name, "hoja ñ.pdf")
        self.w.cargar_ruta(self.pdf)
        app.processEvents()
        app.processEvents()

    def tearDown(self):
        self.v.marca = self.v.rep_ver if self.v.foto else self.v._version()
        self.w.sim = None
        if self.v.foto:
            self.w.fin_repaso(False)
        self.v.marca = self.v._version()
        self.w.close()

    def arrastrar(self, pts):
        vp = self.v.viewport()
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, QPoint(*map(round, pts[0])))
        for x, y in pts[1:]:
            p = QPointF(x, y)
            app.sendEvent(vp, QMouseEvent(QEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(*map(round, pts[-1])))
        app.processEvents()

    def test_motor_dibuja_el_pdf(self):
        self.assertTrue(esperar(lambda: self.v.ren.cache), "el proceso del PDF no respondió")
        im = next(iter(self.v.ren.cache.values()))
        oscuros = sum(im.pixelColor(x, y).lightness() < 120 for x in range(0, im.width(), 3) for y in range(0, im.height(), 3))
        self.assertGreater(oscuros, 50)

    def test_motor_se_recupera(self):
        self.assertTrue(esperar(lambda: self.v.ren.cache))
        import multiprocessing
        for p in multiprocessing.active_children():
            p.kill()
            p.join()
        self.v.ren.cache.clear()
        self.v.ren.usado = 0
        self.v.ir_a(4)
        self.assertTrue(esperar(lambda: (self.v.viewport().repaint(), any(k[0] == 4 for k in self.v.ren.cache))[1]))

    def test_dibujar_guardar_y_exportar(self):
        self.w.elegir("lapiz")
        self.arrastrar(mano([(300, 250), (460, 250), (460, 350), (300, 350), (300, 252)]))
        e = self.v.doc.paginas[0].elementos
        self.assertEqual((len(e), len(e[0].p)), (1, 5))
        self.v.deshacer()
        self.assertGreater(len(self.v.doc.paginas[0].elementos[0].p), 50)
        self.v.rehacer()
        self.w.elegir("texto")
        QTest.mouseClick(self.v.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(500, 450))
        QTest.keyClicks(self.v.editor, "nota v n")
        im = QImage(60, 40, QImage.Format_RGB32)
        im.fill(QColor("red"))
        self.v.cerrar_texto()
        self.v.pegar_imagen(im)
        self.v.mas_espacio(.5, 0)
        x = os.path.join(tmp.name, "apuntes ñ.xopp")
        self.assertTrue(self.w._guardar_en(x))
        self.assertFalse(self.v.sucio)
        d = Documento.abrir(x)
        self.assertEqual(os.path.normcase(d.pdf), os.path.normcase(self.pdf))
        self.assertEqual([getattr(q, "nodo", None) is not None and q.nodo.tag for q in d.paginas[0].elementos], [False, "text", "image"])
        self.assertAlmostEqual(d.paginas[0].w, d.paginas[0].bw * 1.5, 3)
        s = os.path.join(tmp.name, "salida.pdf")
        d.paginas[1].elementos.append(d.paginas[0].elementos[0])
        d.exportar_pdf(s)
        q = QPdfDocument()
        q.load(s)
        self.assertEqual(q.pageCount(), 6)
        self.assertAlmostEqual(q.pagePointSize(0).width(), d.paginas[0].w, delta=1)
        for i in (0, 1):                       # el PDF exportado se ve igual que la página en Trazo
            a = d.imagen(i, None, 72)
            b = QImage(a.size(), QImage.Format_RGB32)
            b.fill(Qt.white)
            g = QPainter(b)
            g.drawImage(0, 0, q.render(i, a.size()))
            g.end()
            if diferencia(a, b) >= 15 and os.environ.get("TRAZO_FALLOS"):     # para verlas en GitHub
                os.makedirs(os.environ["TRAZO_FALLOS"], exist_ok=True)
                for nombre, im in (("trazo", d.imagen(i, None, 144)), ("pdf", q.render(i, a.size() * 2))):
                    im.save(os.path.join(os.environ["TRAZO_FALLOS"], f"{app.platformName()}-pag{i + 1}-{nombre}.png"))
            self.assertLess(diferencia(a, b), 15, f"página {i + 1}")
            self.assertGreater(diferencia(a, b.copy(6, 6, b.width(), b.height())), 60, "la prueba no notaría un descuadre")
        q.close()

    def test_presion_del_lapiz(self):
        self.w.elegir("lapiz")
        self.v.auto = False
        vp, dev = self.v.viewport(), QPointingDevice.primaryPointingDevice()

        def lapiz(t, x, y, p):
            app.sendEvent(vp, QTabletEvent(t, dev, QPointF(x, y), QPointF(x, y), p, 0, 0, 0, 0, 0, Qt.NoModifier, Qt.LeftButton, Qt.LeftButton))
        lapiz(QEvent.TabletPress, 300, 300, .1)
        for i in range(1, 300):
            lapiz(QEvent.TabletMove, 300 + i, 300 + 20 * math.sin(i / 15), i / 300)
        lapiz(QEvent.TabletRelease, 599, 300, 0)
        e = self.v.doc.paginas[0].elementos[-1]
        self.assertEqual((len(e.p), len(e.anchos)), (300, 299))
        self.assertGreater(e.anchos[-1], 2 * e.anchos[0])

    def test_simulacro(self):
        P = self.v.doc.paginas[0]
        self.w.elegir("lapiz")
        self.arrastrar([(300, 300), (330, 380), (380, 310)])
        antes = list(P.elementos)
        self.w.empezar_sim(0, 1, 1, 3)
        self.assertTrue(self.v.foto and not self.v.auto)
        self.arrastrar([(300, 400), (330, 480), (380, 410)])
        self.w.marcar_sim("hecho")
        self.w.sim.t -= 100
        self.w.tic()
        self.assertIsNone(self.w.sim)
        self.assertEqual([p["estado"] for p in simulacro.leer()[-1]["problemas"].values()], ["hecho", "pendiente", "pendiente"])
        self.w.v_res.close()
        self.w.fin_repaso(False)
        self.assertEqual(P.elementos, antes)

    def test_noche_y_paletas_no_cambian_lo_exportado(self):
        a = self.v.doc.imagen(0)
        self.w.alternar_noche()
        for p in ventana.PALETAS:
            self.w.poner_paleta(p)
        self.assertTrue(esperar(lambda: self.v.ren.cache))
        self.assertEqual(a, self.v.doc.imagen(0))
        self.w.alternar_noche()

    # ----- no perder trabajo
    def zigzag(self, x, y):
        self.arrastrar([(x, y), (x + 30, y + 80), (x + 80, y + 10)])

    def responder(self, w, *rs):
        """Contesta las preguntas de Trazo y anota cuáles hizo."""
        rs, hechas = list(rs), []
        w._preguntar = lambda t, *b: (hechas.append(t), rs.pop(0))[1]
        return hechas

    def caer(self, w):
        """Como si el proceso muriera: la copia queda y su reserva se libera."""
        w.hilo_auto.join()
        self.assertIsNone(w.error_auto)
        w.t_auto.stop()
        w.t_sim.stop()
        w.cerrojo.unlock()
        ruta, w.copia, w.cerrojo, w.sim = w.copia, None, None, None
        return ruta

    def otra(self):
        w = Ventana(Tema())
        w.resize(1000, 760)
        w.show()

        def cerrar():
            w.sim = None
            if w.l.foto:
                w.fin_repaso(False)
            w.l.marca = w.l._version()
            w.close()
        self.addCleanup(cerrar)
        return w

    def nuevo_pdf(self, nombre):
        p = os.path.join(tmp.name, nombre)
        shutil.copy(self.pdf, p)
        return p

    def test_texto_con_caracteres_invisibles(self):
        QApplication.clipboard().setText("Halla\x02 el \x0bárea\x1f ∠ 😀")
        self.w.pegar()
        self.v.doc.paginas[1].elementos.append(nuevo_texto("a\x00b\ufffe\ud800c", 50, 50, 12, QColor("black")))
        x = os.path.join(tmp.name, "invisibles.xopp")
        self.assertTrue(self.w._guardar_en(x))
        d = Documento.abrir(x)
        self.assertEqual(d.paginas[0].elementos[0].nodo.text, "Halla el \nárea ∠ 😀")
        self.assertEqual(d.paginas[1].elementos[0].nodo.text, "abc")

    def test_rescata_archivos_danados_por_la_1_2_0(self):
        x = os.path.join(tmp.name, "dañado.xopp")
        d = Documento.abrir(self.pdf)
        d.paginas[0].elementos += [Trazo([(1, 2), (30, 40)], 2, QColor("red")), nuevo_texto("holaZZ", 9, 9, 12, QColor("red"))]
        d.escribir(x)
        with open(x, "rb") as f:
            t = gzip.decompress(f.read())
        with open(x, "wb") as f:
            f.write(gzip.compress(t.replace(b"ZZ", b"\x02&#55296;")))
        d = Documento.abrir(x)
        self.assertEqual((len(d.paginas[0].elementos), d.paginas[0].elementos[1].nodo.text, len(d.avisos)), (2, "hola", 1))

    def test_no_dice_guardado_si_no_abriria(self):
        x = os.path.join(tmp.name, "intacto.xopp")
        self.assertTrue(self.w._guardar_en(x))
        with open(x, "rb") as f:
            antes = f.read()
        self.zigzag(300, 300)
        self.v.doc.paginas[0].elementos[-1].attrs["raro"] = "\x02"
        dichos, viejo = [], QMessageBox.critical
        QMessageBox.critical = lambda *a: dichos.append(a)
        try:
            self.assertFalse(self.w._guardar_en(x))
        finally:
            QMessageBox.critical = viejo
        with open(x, "rb") as f:
            self.assertEqual(f.read(), antes)
        self.assertTrue(dichos and self.v.sucio)

    def test_recuperacion(self):
        p = self.nuevo_pdf("recuperar.pdf")
        self.w.cargar_ruta(p)
        self.w.elegir("lapiz")
        self.zigzag(300, 300)
        self.w.autoguardar()
        ruta = self.caer(self.w)
        w = self.otra()
        self.responder(w, 0)
        w.cargar_ruta(p)
        self.assertEqual((len(w.l.doc.paginas[0].elementos), w.l.sucio, w.copia), (1, True, ruta))
        self.assertTrue(w._guardar_en(os.path.join(tmp.name, "recuperado.xopp")))
        self.assertFalse(os.path.exists(ruta) or os.path.exists(ruta + ".lock"))

    def test_esc_no_borra_la_recuperacion(self):
        p = self.nuevo_pdf("esc.pdf")
        self.w.cargar_ruta(p)
        self.w.elegir("lapiz")
        self.zigzag(300, 300)
        self.w.autoguardar()
        ruta = self.caer(self.w)
        w, vistas = self.otra(), []

        def esc():
            m = app.activeModalWidget()
            if not isinstance(m, QMessageBox):
                return QTimer.singleShot(20, esc)
            vistas.append(m.text())
            QTest.keyClick(m, Qt.Key_Escape)
        QTimer.singleShot(20, esc)
        w.cargar_ruta(p)                      # la pregunta de verdad, con la tecla de verdad
        self.assertEqual((len(vistas), w.l.doc.paginas[0].elementos), (1, []))
        self.assertTrue(os.path.exists(ruta))
        w.l.anotar("els", w.l.doc.paginas[0], [], [])
        w.autoguardar()                       # y lo nuevo tampoco la pisa
        w.hilo_auto.join()
        self.assertNotEqual(w.copia, ruta)
        self.assertEqual(len(Documento.abrir(ruta).paginas[0].elementos), 1)
        os.unlink(ruta)

    def test_dos_ventanas_sin_titulo(self):
        a, b = self.otra(), self.otra()
        for w, n in ((a, 1), (b, 2)):
            for _ in range(n):
                w.l.insertar(0, nuevo_texto("x", 50, 50, 12, QColor("red")))
            w.autoguardar()
            w.hilo_auto.join()
        self.assertNotEqual(a.copia, b.copia)
        self.assertEqual([len(Documento.abrir(w.copia).paginas[0].elementos) for w in (a, b)], [1, 2])
        self.assertEqual(self.w._copias(Documento()), [])      # siguen abiertas: no son restos
        ruta = self.caer(b)
        self.assertEqual(self.w._copias(Documento()), [ruta])
        os.unlink(ruta)

    def test_avisa_que_ya_hay_apuntes(self):
        p = self.nuevo_pdf("hoja [1].pdf")
        self.w.cargar_ruta(p)
        self.w.elegir("lapiz")
        self.zigzag(300, 300)
        self.assertTrue(self.w.guardar())
        x = self.v.doc.ruta
        self.assertEqual(os.path.basename(x), "hoja [1] (Trazo).xopp")
        w = self.otra()
        hechas = self.responder(w, 0, 1, 2)
        w.cargar_ruta(p)
        self.assertEqual((w.l.doc.ruta, len(w.l.doc.paginas[0].elementos), len(hechas)), (x, 1, 1))
        w.cargar_ruta(p)                      # empezar de cero: se guarda aparte
        w.l.insertar(0, nuevo_texto("x", 50, 50, 12, QColor("red")))
        w.l.insertar(0, nuevo_texto("y", 50, 90, 12, QColor("red")))
        self.assertTrue(w.guardar())
        self.assertEqual(os.path.basename(w.l.doc.ruta), "hoja [1] (Trazo 2).xopp")
        self.assertEqual(len(Documento.abrir(x).paginas[0].elementos), 1)
        antes = w.l.doc
        w.cargar_ruta(p)                      # cancelar no cambia nada
        self.assertIs(w.l.doc, antes)

    def test_simulacro_sobrevive_a_un_apagon(self):
        """Otro proceso hace un simulacro y muere de golpe; aquí se recupera."""
        p = self.nuevo_pdf("examen.pdf")
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "--apagon", tmp.name, p], timeout=90)
        self.assertEqual(r.returncode, 7)
        reg = simulacro.leer()[-1]
        self.assertTrue(reg["en_curso"])
        self.assertEqual((reg["usado"], reg["problemas"]["1"]["estado"], reg["actual"]), (112, "hecho", 2))
        w = self.otra()
        self.responder(w, 0)
        w.cargar_ruta(p)
        v, P = w.l, w.l.doc.paginas[0]
        self.assertTrue(w.sim and w.sim.pausado and v.foto and not v.destapado)
        self.assertAlmostEqual(w.sim.usado, 112, delta=1)
        self.assertEqual((len(P.elementos), len(v.tapados)), (6, 1))       # la solución tapada y los 5 trazos nuevos
        w.pausar_sim()
        w.sim.t -= 30
        w.fin_sim(mostrar=False)
        reg = simulacro.leer()[-1]
        self.assertFalse("en_curso" in reg)
        self.assertAlmostEqual(reg["usado"], 142, delta=2)
        w.fin_repaso(False)
        self.assertEqual(len(P.elementos), 1)

    # ----- otros fallos
    def test_exporta_paginas_recortadas(self):
        casos = {"normal": "", "crop": "/CropBox[50 100 450 700]", "trim": "/TrimBox[40 60 560 740]",
                 "ambas": "/CropBox[50 100 450 700]/TrimBox[80 140 400 650]", "crop fuera": "/CropBox[-50 100 450 900]/TrimBox[80 140 400 650]",
                 "girada": "/Rotate 90/CropBox[50 100 450 700]/TrimBox[80 140 400 650]", "girada 270": "/Rotate 270/TrimBox[80 140 400 650]"}
        modos = [m for m, hay in (("pikepdf", True), ("qpdf", shutil.which("qpdf"))) if hay]
        try:
            import pikepdf  # noqa: F401
        except ImportError:
            modos.remove("pikepdf")
        self.assertTrue(modos)
        for modo in modos:
            for nombre, extra in list(casos.items()) + [("heredada", None)]:
                with self.subTest(modo=modo, caso=nombre):
                    p, s = os.path.join(tmp.name, "caja.pdf"), os.path.join(tmp.name, "caja-s.pdf")
                    if extra is None:
                        pdf_con_cajas(p, "/TrimBox[80 140 400 650]", "/CropBox[50 100 450 700]")
                    else:
                        pdf_con_cajas(p, extra)
                    d = Documento.abrir(p)
                    d.paginas[0].elementos.append(Trazo([(60, 60), (200, 60), (200, 200)], 4, QColor("magenta")))
                    previo = sys.modules.get("pikepdf")
                    if modo == "qpdf":
                        sys.modules["pikepdf"] = None
                    try:
                        d.exportar_pdf(s)
                    finally:
                        if modo == "qpdf":
                            sys.modules.pop("pikepdf")
                            if previo:
                                sys.modules["pikepdf"] = previo
                    a, q = d.imagen(0, None, 216), QPdfDocument()
                    q.load(s)
                    b = QImage(a.size(), QImage.Format_RGB32)
                    b.fill(Qt.white)
                    g = QPainter(b)
                    g.drawImage(0, 0, q.render(0, a.size()))
                    g.end()
                    q.close()
                    self.assertLess(diferencia(a, b, 12), 5)
                    self.assertGreater(diferencia(a, b.copy(12, 12, b.width(), b.height()), 12), 15)    # la prueba notaría 4 puntos de descuadre

    def test_el_dedo_mueve_y_el_lapiz_escribe(self):
        self.w.elegir("lapiz")
        P, vp = self.v.doc.paginas[0], self.v.viewport()
        dev = QTest.createTouchDevice()

        def dedo(x, y0, y1):
            QTest.touchEvent(vp, dev).press(0, QPoint(x, y0)).commit()
            for k in range(1, 11):
                QTest.touchEvent(vp, dev).move(0, QPoint(x, y0 + (y1 - y0) * k // 10)).commit()
            QTest.touchEvent(vp, dev).release(0, QPoint(x, y1)).commit()
            app.processEvents()
        antes = self.v.verticalScrollBar().value()
        dedo(500, 500, 300)
        self.assertEqual(P.elementos, [])
        self.assertGreater(self.v.verticalScrollBar().value(), antes + 100)
        self.v.parar()
        z = self.v.zoom                        # dos dedos: acercar
        QTest.touchEvent(vp, dev).press(0, QPoint(450, 300)).press(1, QPoint(550, 300)).commit()
        QTest.touchEvent(vp, dev).move(0, QPoint(400, 300)).move(1, QPoint(600, 300)).commit()
        QTest.touchEvent(vp, dev).release(0, QPoint(400, 300)).release(1, QPoint(600, 300)).commit()
        self.assertAlmostEqual(self.v.zoom / z, 2, delta=.1)
        self.v.ajustar_ancho()
        self.v.ir_a(0)
        self.v.lapiz_en_uso = True             # la palma, mientras se escribe
        antes = self.v.verticalScrollBar().value()
        dedo(500, 500, 300)
        self.v.lapiz_en_uso = False
        self.assertEqual((self.v.verticalScrollBar().value(), P.elementos), (antes, []))
        self.v.dedo_dibuja = True              # quien no tiene lápiz puede activarlo
        dedo(500, 500, 300)
        self.assertEqual(len(P.elementos), 1)

    def test_borrar_o_deshacer_a_mitad_de_un_arrastre(self):
        self.w.elegir("lapiz")
        self.zigzag(300, 300)
        P, vp = self.v.doc.paginas[0], self.v.viewport()
        self.w.elegir("seleccion")
        for tecla in (self.v.borrar_sel, self.v.deshacer, self.v.duplicar_sel, self.v.rehacer):
            self.v.sel, self.v.sel_pag = list(P.elementos), P
            c = self.v.caja_sel().center()
            r = self.v.rect_pag(0)
            x, y = round(r.x() + c.x() * self.v.zoom), round(r.y() + c.y() * self.v.zoom)
            QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
            self.assertIsNotNone(self.v.sel_mov)
            tecla()
            p = QPointF(x + 9, y + 9)
            app.sendEvent(vp, QMouseEvent(QEvent.MouseMove, p, vp.mapToGlobal(p), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
            QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(x + 9, y + 9))
            self.assertEqual((len(P.elementos), self.v.pag_act), (1, None))
        self.v.borrar_sel()
        self.assertEqual(P.elementos, [])

    def test_mas_de_400_acciones(self):
        for i in range(450):
            self.v.insertar(0, nuevo_texto("x", i, 50, 12, QColor("red")))
        for _ in range(500):
            self.v.deshacer()
        self.assertEqual((len(self.v.doc.paginas[0].elementos), self.v.sucio), (50, True))

    def test_pdf_movido(self):
        os.makedirs(os.path.join(tmp.name, "a"))
        os.makedirs(os.path.join(tmp.name, "b"))
        p = self.nuevo_pdf("a/libro.pdf")
        d = Documento.abrir(p)
        x = os.path.join(tmp.name, "a", "libro (Trazo).xopp")
        d.escribir(x)
        os.replace(x, os.path.join(tmp.name, "b", "libro (Trazo).xopp"))
        os.replace(p, os.path.join(tmp.name, "b", "libro.pdf"))
        x, nuevo = os.path.join(tmp.name, "b", "libro (Trazo).xopp"), os.path.join(tmp.name, "b", "libro.pdf")
        d = Documento.abrir(x)                 # juntos: lo encuentra solo
        self.assertEqual((os.path.normcase(d.pdf), d.falta_pdf), (os.path.normcase(nuevo), False))
        otro = os.path.join(tmp.name, "otro nombre.pdf")
        os.replace(nuevo, otro)
        self.assertRaises(ValueError, Documento.abrir(x).exportar_pdf, os.path.join(tmp.name, "no.pdf"))
        w = self.otra()
        self.responder(w, 0)
        viejo = ventana.QFileDialog.getOpenFileName
        ventana.QFileDialog.getOpenFileName = lambda *a: (otro, "")
        try:
            w.cargar_ruta(x)
        finally:
            ventana.QFileDialog.getOpenFileName = viejo
        self.assertEqual((w.l.doc.pdf, w.l.sucio), (otro, True))
        self.assertTrue(esperar(lambda: w.l.ren.cache))


def apagon(carpeta, pdf):
    """Proceso aparte: resuelve, empieza un simulacro, escribe cinco trazos y muere sin despedirse."""
    global tmp
    ventana.DIR_CONF, ventana.DIR_AUTO = os.path.join(carpeta, "conf"), os.path.join(carpeta, "auto")
    simulacro.ARCHIVO = os.path.join(carpeta, "datos", "simulacros.json")
    w = Ventana(Tema())
    w.cargar_ruta(pdf)
    poner = lambda y: w.l.insertar(0, Trazo([(50, y), (90, y + 30)], 2, QColor("blue")))
    poner(50)
    w.empezar_sim(0, 60, 1, 5)
    for k in range(5):
        poner(100 + 40 * k)
    w.sim.t -= 100
    w.marcar_sim("hecho")
    w.sim.t -= 12
    w.tic()
    w.hilo_auto.join()
    w.t_auto.timeout.emit()                    # el reloj del autoguardado
    w.hilo_auto.join()
    os._exit(7)


if __name__ == "__main__":
    faulthandler.dump_traceback_later(240, exit=True)     # si algo se cuelga, dice dónde
    cargar()
    if "--apagon" in sys.argv:
        apagon(*sys.argv[-2:])
    r = unittest.main(exit=False, verbosity=2).result
    faulthandler.cancel_dump_traceback_later()
    sys.stdout.flush()
    os._exit(not r.wasSuccessful())
