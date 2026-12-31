"""Reconocimiento de figuras dibujadas a mano: línea, flecha, triángulo,
rectángulo, cuadrilátero, polígono, círculo y elipse."""
import math
import numpy as np

TAM_MIN = 28.0  # en puntos: lo más pequeño (letras) no se toca


def _remuestrear(p, n=96):
    d = np.hypot(*np.diff(p, axis=0).T)
    s = np.concatenate([[0], np.cumsum(d)])
    t = np.linspace(0, s[-1], n)
    return np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])])


def _dist_seg(p, a, b):
    ab = b - a
    L = float(ab @ ab)
    if L < 1e-9:
        return np.hypot(*(p - a).T)
    t = np.clip(((p - a) @ ab) / L, 0, 1)
    return np.hypot(*(p - (a + t[:, None] * ab)).T)


def _rdp(p, eps):
    if len(p) < 3:
        return [0, len(p) - 1]
    d = _dist_seg(p, p[0], p[-1])
    i = int(np.argmax(d))
    if d[i] <= eps:
        return [0, len(p) - 1]
    a, b = _rdp(p[: i + 1], eps), _rdp(p[i:], eps)
    return a[:-1] + [i + x for x in b]


def _elipse(p):
    """Ajuste de elipse por mínimos cuadrados: (centro, a, b, ángulo, error medio)."""
    m = p.mean(0)
    k = np.abs(p - m).max()
    x, y = ((p - m) / k).T
    D1, D2 = np.column_stack([x * x, x * y, y * y]), np.column_stack([x, y, np.ones_like(x)])
    S1, S2, S3 = D1.T @ D1, D1.T @ D2, D2.T @ D2
    try:
        T = -np.linalg.solve(S3, S2.T)
        M = S1 + S2 @ T
        M = np.array([M[2] / 2, -M[1], M[0] / 2])
        _, v = np.linalg.eig(M)
    except np.linalg.LinAlgError:
        return None
    v = np.real(v)
    ok = np.where(4 * v[0] * v[2] - v[1] ** 2 > 0)[0]
    if not len(ok):
        return None
    a1 = v[:, ok[0]]
    A, B, C = a1
    D, E, F = T @ a1
    Q = np.array([[A, B / 2], [B / 2, C]])
    c = np.linalg.solve(-2 * Q, [D, E])
    f = c @ Q @ c + D * c[0] + E * c[1] + F
    w, R = np.linalg.eigh(Q)
    r2 = -f / w
    if (r2 <= 0).any():
        return None
    r = np.sqrt(r2)
    u = (np.column_stack([x, y]) - c) @ R
    err = np.abs(np.hypot(u[:, 0] / r[0], u[:, 1] / r[1]) - 1) * r.min()
    return c * k + m, r[0] * k, r[1] * k, math.atan2(R[1, 0], R[0, 0]), float(err.mean() * k)


def puntos_elipse(cx, cy, a, b, ang=0.0, n=72):
    cx, cy, a, b = float(cx), float(cy), float(a), float(b)
    co, si = math.cos(ang), math.sin(ang)
    out = []
    for i in range(n + 1):
        t = 2 * math.pi * i / n
        x, y = a * math.cos(t), b * math.sin(t)
        out.append((cx + x * co - y * si, cy + x * si + y * co))
    return out


def puntos_flecha(a, b):
    L = math.dist(a, b)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    h = min(max(L * 0.18, 6), 18)
    p = [(b[0] - h * math.cos(ang + s), b[1] - h * math.sin(ang + s)) for s in (0.5, -0.5)]
    return [a, b, p[0], b, p[1]]


def _enderezar(a, b, grados=5):
    """Si la línea es casi horizontal o vertical, la deja exacta."""
    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
    if min(ang, 180 - ang) < grados:
        y = (a[1] + b[1]) / 2
        return (a[0], y), (b[0], y)
    if abs(ang - 90) < grados:
        x = (a[0] + b[0]) / 2
        return (x, a[1]), (x, b[1])
    return a, b


def _vertices_cerrados(p, eps):
    """Vértices de un trazo cerrado, sin depender de dónde se empezó."""
    q = p[:-1]
    i0 = int(np.argmax(np.hypot(*(q - q.mean(0)).T)))  # lo más lejano es una esquina
    q = np.roll(q, -i0, axis=0)
    q = np.vstack([q, q[:1]])
    mitad = int(np.argmax(np.hypot(*(q - q[0]).T)))
    idx = _rdp(q[: mitad + 1], eps)[:-1] + [mitad + i for i in _rdp(q[mitad:], eps)][:-1]
    v = [q[i] for i in idx]
    diag = float(np.hypot(*np.ptp(p, axis=0)))
    cambio = True
    while cambio and len(v) > 3:
        cambio = False
        for i in range(len(v)):
            a, b, c = v[i - 1], v[i], v[(i + 1) % len(v)]
            if math.dist(b, c) < 0.13 * diag:      # dos esquinas pegadas: una sola
                v[i] = (b + c) / 2
                v.pop((i + 1) % len(v))
                cambio = True
                break
            u, w = b - a, c - b
            giro = abs(math.degrees(math.atan2(u[0] * w[1] - u[1] * w[0], u @ w)))
            if giro < 22:                          # casi recto: no es esquina
                v.pop(i)
                cambio = True
                break
    return v


def _ajustar_lados(p, v):
    """Refina las esquinas: recta por mínimos cuadrados en cada lado y sus cortes."""
    n = len(v)
    d = np.array([_dist_seg(p, v[i], v[(i + 1) % n]) for i in range(n)])
    cual = d.argmin(0)
    rectas = []
    for i in range(n):
        a, b = v[i], v[(i + 1) % n]
        q = p[cual == i]
        t = ((q - a) @ (b - a)) / max((b - a) @ (b - a), 1e-9)
        q = q[(t > 0.12) & (t < 0.88)]
        if len(q) < 4:
            rectas.append((a, b - a))
            continue
        c = q.mean(0)
        rectas.append((c, np.linalg.svd(q - c)[2][0]))
    out = []
    for i in range(n):
        (c1, d1), (c2, d2) = rectas[i - 1], rectas[i]
        det = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(det) < 1e-6:
            out.append(v[i])
            continue
        r = c2 - c1
        x = c1 + d1 * ((r[0] * d2[1] - r[1] * d2[0]) / det)
        largo = max(math.dist(v[i], v[i - 1]), math.dist(v[i], v[(i + 1) % n]))
        out.append(x if math.dist(x, v[i]) < 0.25 * largo else v[i])
    return out


def _error_poligono(p, v):
    n = len(v)
    return float(np.min([_dist_seg(p, v[i], v[(i + 1) % n]) for i in range(n)], axis=0).mean())


def _rectangulo(p, v):
    """Rectángulo si los cuatro ángulos rondan los 90°."""
    ang, pesos = [], []
    for i in range(4):
        u, w = v[i] - v[i - 1], v[(i + 1) % 4] - v[i]
        giro = abs(math.degrees(math.atan2(u[0] * w[1] - u[1] * w[0], u @ w)))
        if abs(giro - 90) > 14:
            return None
        ang.append(4 * math.atan2(w[1], w[0]))
        pesos.append(math.hypot(*w))
    t = math.atan2(sum(l * math.sin(a) for a, l in zip(ang, pesos)),
                   sum(l * math.cos(a) for a, l in zip(ang, pesos))) / 4
    if abs(math.degrees(t)) < 8:
        t = 0.0
    R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    q = np.array(v) @ R
    c = q.mean(0)
    lados = np.abs(q - c).mean(0)
    if abs(lados[0] - lados[1]) / lados.max() < 0.10:   # casi cuadrado: cuadrado
        lados[:] = lados.mean()
    e = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1], [-1, -1]]) * lados + c
    return e @ R.T


def _flecha(p, diag):
    for eps in (0.045, 0.03, 0.02, 0.06):
        f = _flecha_eps(p, eps * diag)
        if f:
            return f
    return None


def _flecha_eps(p, eps):
    q = p[_rdp(p, eps)]
    if not 4 <= len(q) <= 7:
        return None
    a, punta = q[0], q[1]
    L = math.dist(a, punta)
    if L < TAM_MIN:
        return None
    eje = (punta - a) / L
    resto = q[2:] - punta
    if np.hypot(*resto.T).max() > 0.5 * L:
        return None
    lejos = resto[np.hypot(*resto.T) > 0.06 * L]
    if len(lejos) < 2:
        return None
    atras = lejos @ eje
    lado = eje[0] * lejos[:, 1] - eje[1] * lejos[:, 0]
    if atras.max() > 0.10 * L or not (lado.max() > 0.03 * L and lado.min() < -0.03 * L):
        return None
    return _enderezar(tuple(a), tuple(punta))


def reconocer(puntos):
    """Devuelve (nombre, puntos) o None si no se parece a ninguna figura."""
    p = np.array(puntos, float)
    if len(p) < 4:
        return None
    p = p[np.concatenate([[True], np.hypot(*np.diff(p, axis=0).T) > 1e-6])]
    if len(p) < 4:
        return None
    diag = float(np.hypot(*np.ptp(p, axis=0)))
    if diag < TAM_MIN:
        return None
    p = _remuestrear(p)
    largo = float(np.hypot(*np.diff(p, axis=0).T).sum())
    cuerda = math.dist(p[0], p[-1])
    tup = lambda v: [(float(x), float(y)) for x, y in v]

    if cuerda > 0.88 * largo and _dist_seg(p, p[0], p[-1]).max() < 0.07 * cuerda:
        return "línea", tup(_enderezar(tuple(p[0]), tuple(p[-1])))
    f = _flecha(p, diag)
    if f:
        return "flecha", tup(puntos_flecha(*f))
    if cuerda > 0.22 * diag or largo < 1.8 * diag or largo > 4.2 * diag:
        return None
    c = np.vstack([p, p[:1]])
    c = _remuestrear(c)
    mejor = None
    v = _vertices_cerrados(c, 0.055 * diag)
    if 3 <= len(v) <= 6:
        v = _ajustar_lados(c, v)
        mejor = (_error_poligono(c, v), v)
    el = _elipse(c)
    if el and max(el[1], el[2]) < diag:
        err = el[4]
        # con 5-6 «esquinas» casi siempre era un círculo algo torcido
        margen = 1.6 if mejor and len(mejor[1]) > 4 else 1.0
        if err < 0.05 * diag and (mejor is None or err < mejor[0] * margen):
            (cx, cy), a, b, ang, _ = el
            if min(a, b) / max(a, b) > 0.86:
                r = (a + b) / 2
                return "círculo", puntos_elipse(cx, cy, r, r)
            g = math.degrees(ang) % 90
            if min(g, 90 - g) < 8:
                ang = round(ang / (math.pi / 2)) * math.pi / 2
            return "elipse", tup(puntos_elipse(cx, cy, a, b, ang))
    if mejor is None or mejor[0] > 0.03 * diag:
        return None
    v = mejor[1]
    if len(v) == 4:
        r = _rectangulo(c, v)
        if r is not None:
            return "rectángulo", tup(r)
    if len(v) <= 4:                                      # base recta si casi lo está
        for i in range(len(v)):
            a, b = _enderezar(tuple(v[i]), tuple(v[(i + 1) % len(v)]), 4)
            if a[1] == b[1] or a[0] == b[0]:
                v[i], v[(i + 1) % len(v)] = np.array(a), np.array(b)
                break
    nombre = {3: "triángulo", 4: "cuadrilátero"}.get(len(v), "polígono")
    return nombre, tup(v + [v[0]])
