"""Pruebas de Trazo en Linux, Windows y macOS:  python pruebas/probar.py"""
import faulthandler
import math
import os
import random
import sys
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(AQUI), AQUI]


def cargar():
    """Las importaciones van aquí: el proceso del PDF también lee este archivo al arrancar."""
    global QApplication, QColor, QEvent, QImage, QMouseEvent, QPdfDocument, QPoint, QPointF, QPointingDevice, QTabletEvent, QTest, Qt
    global Documento, Tema, Ventana, crear_pdf, app, plataforma, reconocer, simulacro, tmp, ventana
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QColor, QImage, QMouseEvent, QPointingDevice, QTabletEvent
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from ejemplo import crear_pdf
    from trazo import plataforma, simulacro, ventana
    from trazo.documento import Documento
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


def diferencia(a, b):
    """Puntos distintos a un cuarto de tamaño: ignora el suavizado de los bordes."""
    a, b = (q.scaled(a.width() // 4, a.height() // 4, Qt.IgnoreAspectRatio, Qt.SmoothTransformation) for q in (a, b))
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
            from PySide6.QtGui import QPainter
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

    def test_recuperacion(self):
        self.w.elegir("lapiz")
        self.arrastrar([(300, 300), (330, 380), (380, 310)])
        self.w.autoguardar()
        self.w.hilo_auto.join()
        self.assertIsNone(self.w.error_auto)
        self.assertEqual(len(Documento.abrir(self.w._auto()).paginas[0].elementos), 1)
        self.w._quitar_auto(self.w._auto())


if __name__ == "__main__":
    faulthandler.dump_traceback_later(240, exit=True)     # si algo se cuelga, dice dónde
    cargar()
    r = unittest.main(exit=False, verbosity=2).result
    faulthandler.cancel_dump_traceback_later()
    sys.stdout.flush()
    os._exit(not r.wasSuccessful())
