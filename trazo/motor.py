"""Proceso aparte que dibuja páginas del PDF para que la ventana nunca se congele."""
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPdf import QPdfDocument, QPdfDocumentRenderOptions

from .noche import imagen_noche
from .plataforma import bajar_prioridad


def bucle(con, ruta, noche):
    """Recibe (pag, W, H, x, y, w, h) y responde con los píxeles RGB32: w*h*4 bytes."""
    bajar_prioridad()
    doc = QPdfDocument()
    doc.load(ruta)
    while True:
        try:
            pag, W, H, x, y, w, h = con.recv()
        except (EOFError, OSError, KeyboardInterrupt):   # la ventana se cerró
            break
        op = QPdfDocumentRenderOptions()
        op.setScaledSize(QSize(W, H))
        op.setScaledClipRect(QRect(x, y, w, h))
        out = QImage(w, h, QImage.Format_RGB32)
        out.fill(Qt.white)
        im = doc.render(pag, QSize(w, h), op)
        if not im.isNull():
            g = QPainter(out)
            g.drawImage(0, 0, im)
            g.end()
        if noche:
            out = imagen_noche(out, noche)
        try:
            con.send_bytes(out.constBits())
        except (OSError, ValueError):
            break
    doc.close()
