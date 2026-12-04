"""Pose de un musico a partir de su esqueleto (.ske) y una animacion (.ska): cinematica directa y alcance de brazos.

Sirve para dos cosas:
  * medir sin abrir el juego si una animacion estira los brazos (alcance())
  * pasar animaciones de un montaje de huesos a otro (ver ska_bateria.py)

Convenciones (comprobadas contra las matrices inversas de los .ske, error < 1e-4):
  * En .ske y .ska la rotacion guardada es la INVERSA (cuaternion conjugado), local al padre. Aqui se usa siempre ya
    conjugada: mundo = mundo del padre @ local (vectores columna).
  * .ska: la rotacion sustituye a la de reposo; la traslacion es un
    desplazamiento que se SUMA a la de reposo. Tiempos en fotogramas a 60 fps.
"""
from __future__ import annotations

import struct

import numpy as np

import ske
from ska_convert import Ska

# cadena de cada brazo: biceps, antebrazo, palma, objetivo de IK suelto (slave) y de guitarra
BRAZOS = {"L": (8, 9, 10, 126, 114), "R": (12, 13, 14, 127, 115)}
CADERA, CUERPO_GUITARRA, MICRO = 1, 112, 125


def qmul(a, b) -> np.ndarray:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])


def qinv(q) -> np.ndarray:
    return np.array([-q[0], -q[1], -q[2], q[3]])


def qrot(q, v) -> np.ndarray:
    u = np.asarray(q[:3])
    t = 2 * np.cross(u, v)
    return np.asarray(v) + q[3] * t + np.cross(u, t)


def qnorm(q) -> np.ndarray:
    return np.asarray(q) / np.linalg.norm(q)


class Esqueleto:
    def __init__(self, data: bytes):
        t, q, self.nombres, padres = ske._read(data)
        idx = {n: i for i, n in enumerate(self.nombres)}
        self.t, self.q = t[:, :3], q * [-1, -1, -1, 1] / np.linalg.norm(q, axis=1)[:, None]
        self.padre = [idx.get(p, -1) if idx.get(p, -1) != i else -1 for i, p in enumerate(padres)]
        self.inv_reposo = np.array(struct.unpack_from(">2048f", data, ske.M)).reshape(128, 4, 4)
        self.largo = {k: (np.linalg.norm(self.t[b[1]]), np.linalg.norm(self.t[b[2]])) for k, b in BRAZOS.items()}


def muestra_q(keys, f: float) -> np.ndarray:
    """Cuaternion (ya conjugado) en el fotograma f (60 fps)."""
    i = _tramo(keys, f)
    a = _quat(keys[i])
    if i + 1 >= len(keys) or f <= keys[i][0]:
        return a
    b = _quat(keys[i + 1])
    if np.dot(a, b) < 0:
        b = -b
    k = (f - keys[i][0]) / max(keys[i + 1][0] - keys[i][0], 1e-9)
    return qnorm(a + (b - a) * min(k, 1.0))


def muestra_t(keys, f: float) -> np.ndarray:
    i = _tramo(keys, f)
    a = np.array(keys[i][1:])
    if i + 1 >= len(keys) or f <= keys[i][0]:
        return a
    k = (f - keys[i][0]) / max(keys[i + 1][0] - keys[i][0], 1e-9)
    return a + (np.array(keys[i + 1][1:]) - a) * min(k, 1.0)


def _tramo(keys, f: float) -> int:
    lo, hi = 0, len(keys) - 1
    while lo < hi:
        m = (lo + hi + 1) // 2
        if keys[m][0] <= f:
            lo = m
        else:
            hi = m - 1
    return lo


def _quat(k) -> np.ndarray:
    x, y, z = k[1] / 32768.0, k[2] / 32768.0, k[3] / 32768.0
    return np.array([-x, -y, -z, max(0.0, 1 - x * x - y * y - z * z) ** 0.5])


def empaqueta_q(q, f: int) -> tuple[int, int, int, int]:
    """Cuaternion -> clave del .ska (conjugado, w >= 0, i16)."""
    q = qnorm(q)
    if q[3] < 0:
        q = -q
    x, y, z = (int(np.clip(round(-c * 32768.0), -32768, 32767)) for c in q[:3])
    return int(f), x, y, z


def local(e: Esqueleto, s: Ska | None, b: int, f: float) -> tuple[np.ndarray, np.ndarray]:
    q, t = e.q[b], e.t[b]
    if s is not None:
        if s.quats.get(b):
            q = muestra_q(s.quats[b], f)
        if s.trans.get(b):
            t = t + muestra_t(s.trans[b], f)
    return q, t


def mundo(e: Esqueleto, s: Ska | None, b: int, f: float) -> tuple[np.ndarray, np.ndarray]:
    """(cuaternion, posicion) del hueso b respecto al nodo del musico, sin IK."""
    q, t = local(e, s, b, f)
    p = e.padre[b]
    while p >= 0:
        pq, pt = local(e, s, p, f)
        q, t = qmul(pq, q), pt + qrot(pq, t)
        p = e.padre[p]
    return q, t


def alcance(e: Esqueleto, s: Ska, lado: str, ik: str, desde: float = 0.0, hasta: float | None = None,
            paso: float = 0.25) -> list[float]:
    """Distancia hombro -> objetivo de la mano dividida por el largo del brazo, muestreada cada `paso` segundos.
    Mas de 1 = la mano no llega: en el juego el brazo se ve estirado. ik: 'slave' o 'guitar'."""
    bic, _fa, _pa, esclavo, guitarra = BRAZOS[lado]
    obj = guitarra if ik == "guitar" else esclavo
    largo = sum(e.largo[lado])
    hasta = s.duration if hasta is None else min(hasta, s.duration)
    out, t = [], desde
    while t <= hasta:
        out.append(float(np.linalg.norm(mundo(e, s, obj, t * 60)[1] - mundo(e, s, bic, t * 60)[1]) / largo))
        t += paso
    return out
