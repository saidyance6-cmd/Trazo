"""Modo noche: invierte la claridad sin cambiar el tono (el rojo sigue rojo). Solo afecta a la pantalla."""
from PySide6.QtGui import QColor, QImage


def imagen_noche(im, n):
    """n = ((r,g,b) del papel, (r,g,b) de la tinta)."""
    import numpy as np                    # solo se carga si se usa
    alfa = im.hasAlphaChannel()
    im = im.convertToFormat(QImage.Format_ARGB32 if alfa else QImage.Format_RGB32)
    a = np.frombuffer(im.bits(), np.uint8).reshape(im.height(), im.width(), 4)
    c = a[..., :3].astype(np.int16)
    c += (255 - c.max(2) - c.min(2))[..., None]
    for k in range(3):                                   # memoria en orden B, G, R
        o, t = n[0][2 - k], n[1][2 - k]
        a[..., k] = np.interp(np.arange(256), (0, 255), (o, t)).astype(np.uint8)[np.clip(c[..., k], 0, 255)]
    return im


def color_noche(q, n):
    if not n:
        return QColor(q)
    c = (q.red(), q.green(), q.blue())
    s = 255 - max(c) - min(c)
    return QColor(*(round(o + (v + s) * (t - o) / 255) for v, o, t in zip(c, *n)), q.alpha())
