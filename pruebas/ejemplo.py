"""Hoja de ejercicios inventada, para las pruebas y las capturas."""
from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QPageSize, QPainter, QPdfWriter, QPen


def crear_pdf(ruta, paginas=6):
    w = QPdfWriter(ruta)
    w.setPageSize(QPageSize(QSizeF(420, 595), QPageSize.Unit.Point))
    w.setResolution(72 * 4)
    g = QPainter(w)
    for n in range(paginas):
        if n:
            w.newPage()
        g.save()
        g.resetTransform()
        g.scale(4, 4)
        g.translate(-w.pageLayout().marginsPoints().left(), -w.pageLayout().marginsPoints().top())

        def texto(x, y, t, tam=11, negrita=False):
            f = QFont("Sans")
            f.setPointSizeF(tam / 4)
            f.setBold(negrita)
            g.setFont(f)
            g.drawText(QPointF(x, y), t)
        g.setPen(QColor("#1d3557"))
        texto(36, 48, f"Práctica de geometría · Hoja {n + 1}", 15, True)
        g.setPen(QPen(QColor("#1d3557"), 1.2))
        g.drawLine(QPointF(36, 58), QPointF(384, 58))
        for k in range(3):
            y = 84 + k * 165
            g.setPen(QColor("#222"))
            texto(36, y, f"{n * 3 + k + 1}.  " + ("Halla x en el triángulo.", "Calcula el área del rectángulo.", "Halla la longitud de la circunferencia.")[k])
            g.setPen(QPen(QColor("#222"), 1.3))
            if k == 0:
                g.drawPolygon([QPointF(60, y + 115), QPointF(190, y + 115), QPointF(105, y + 25)])
                g.setPen(QColor("#222"))
                texto(72, y + 110, "70°", 9)
                texto(160, y + 110, "50°", 9)
                texto(101, y + 46, "x", 10)
            elif k == 1:
                g.drawRect(QRectF(60, y + 25, 130, 80))
                texto(118, y + 118, "13", 9)
                texto(194, y + 68, "8", 9)
            else:
                g.drawEllipse(QPointF(115, y + 70), 45, 45)
                g.drawLine(QPointF(115, y + 70), QPointF(160, y + 70))
                texto(132, y + 66, "5", 9)
        g.restore()
    g.end()
