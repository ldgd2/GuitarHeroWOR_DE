"""Animaciones del baterista: del montaje de World Tour al de Warriors of Rock.

La bateria es igual en los dos juegos (mismos huesos 114-125); lo que cambia es quien sujeta a quien:
  WT : las baquetas (112, 113) cuelgan de la RAIZ y los objetivos de las manos (126, 127), de las baquetas. La animacion
       mueve la baqueta y la mano la sigue.
  WoR: las baquetas cuelgan de las PALMAS (10, 14) y los objetivos de las manos, de la RAIZ. La animacion mueve la mano
       y la baqueta la sigue.
Leida tal cual en WoR, la mano va a un punto junto al origen del musico (a 1,8 largos de brazo): el brazo se estira
hasta el suelo. Aqui se calcula donde estan mano y baqueta en WT y se escriben con el montaje de WoR.
Ademas se rellenan codos y palmas (WT los deja al IK): los clips de bateria de WoR los llevan.
"""
from __future__ import annotations

import numpy as np

from pose import empaqueta_q, muestra_q, muestra_t, qinv, qmul, qnorm, qrot
from ska_convert import Ska

# lado: baqueta, objetivo de la mano, biceps, antebrazo, palma
LADOS = {"L": (112, 126, 8, 9, 10), "R": (113, 127, 12, 13, 14)}
# Reposo del montaje de WT: baqueta respecto a la raiz, y objetivo de la mano respecto a la baqueta.
WT_BAQUETA_T = {"L": (0.0, -0.5, 0.1), "R": (0.0, -0.5, -0.1)}
# Reposo del de WoR: baqueta respecto a la palma (el objetivo de la mano esta en el origen de la raiz).
WOR_BAQUETA_T = {"L": (0.07849, -0.07080, 0.03137), "R": (0.07851, -0.07070, -0.03144)}
# La baqueta izquierda esta girada media vuelta sobre su eje largo entre los dos juegos (la baqueta es simetrica).
GIRO = {"L": np.array([1.0, 0.0, 0.0, 0.0]), "R": np.array([0.0, 0.0, 0.0, 1.0])}
BICEPS, ANTEBRAZO = 0.25, 0.327     # iguales en los dos esqueletos


def es_de_wt(s: Ska) -> bool:
    """Usa el montaje de WT: mueve las baquetas respecto a la raiz (en WoR apenas se mueven dentro de la palma) y deja
    los objetivos de las manos pegados a ellas."""
    if s.camera or not all(s.trans.get(b) and s.quats.get(b) for b in (112, 113, 126, 127)):
        return False
    lejos = max(float(np.linalg.norm(k[1:])) for b in (112, 113) for k in s.trans[b])
    mano = max(float(np.linalg.norm(k[1:])) for b in (126, 127) for k in s.trans[b])
    return lejos > 0.5 and mano < 0.4


def _local(s: Ska, esq, b: int, f: float):
    q, t = esq.q[b], esq.t[b]
    if s.quats.get(b):
        q = muestra_q(s.quats[b], f)
    if s.trans.get(b):
        t = t + muestra_t(s.trans[b], f)
    return q, t


def _en_raiz(s: Ska, esq, b: int, f: float):
    """(rotacion, posicion) del hueso respecto a la raiz (hueso 0), que es de donde cuelgan baquetas y objetivos."""
    q, t = _local(s, esq, b, f)
    p = esq.padre[b]
    while p > 0:
        pq, pt = _local(s, esq, p, f)
        q, t = qmul(pq, q), pt + qrot(pq, t)
        p = esq.padre[p]
    return q, t


def _giro_minimo(a, b) -> np.ndarray:
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    w = 1 + float(np.dot(a, b))
    if w < 1e-6:
        eje = np.cross(a, [0.0, 1.0, 0.0])
        return np.array([*(eje / np.linalg.norm(eje)), 0.0])
    return qnorm(np.array([*np.cross(a, b), w]))


def brazo(hombro_q, hombro_t, mano_t) -> tuple[np.ndarray, np.ndarray]:
    """(rotacion del biceps respecto a la raiz, rotacion local del codo) para que la muneca caiga en mano_t. El codo solo se
    dobla sobre su eje z, como en las animaciones de WoR."""
    d = mano_t - hombro_t
    largo = float(np.clip(np.linalg.norm(d), abs(BICEPS - ANTEBRAZO) + 1e-3, BICEPS + ANTEBRAZO - 1e-4))
    c = (largo ** 2 - BICEPS ** 2 - ANTEBRAZO ** 2) / (2 * BICEPS * ANTEBRAZO)
    ang = float(np.arccos(np.clip(c, -1, 1)))
    v = np.array([BICEPS + ANTEBRAZO * np.cos(ang), ANTEBRAZO * np.sin(ang), 0.0])
    return (qnorm(qmul(_giro_minimo(qrot(hombro_q, v), d), hombro_q)),
            np.array([0.0, 0.0, np.sin(ang / 2), np.cos(ang / 2)]))


def a_wor(s: Ska, esq) -> Ska:
    """Reescribe (en la misma Ska) las pistas de brazos y baquetas. esq: esqueleto de baterista de WT (pose.Esqueleto)."""
    nuevas: dict[int, tuple[list, list]] = {}
    for lado, (baq, obj, bic, ant, pal) in LADOS.items():
        tiempos = sorted({int(k[0]) for b in (baq, obj, bic) for k in (*s.quats.get(b, []), *s.trans.get(b, []))})
        pistas = {b: ([], []) for b in (baq, obj, bic, ant, pal)}
        for f in tiempos:
            bq, bt = muestra_q(s.quats[baq], f), np.array(WT_BAQUETA_T[lado]) + muestra_t(s.trans[baq], f)
            oq, ot = muestra_q(s.quats[obj], f), muestra_t(s.trans[obj], f)
            mq, mt = qmul(bq, oq), bt + qrot(bq, ot)                        # la mano respecto a la raiz
            pistas[obj][0].append(empaqueta_q(mq, f))
            pistas[obj][1].append((float(f), *map(float, mt)))
            lq = qmul(qinv(oq), GIRO[lado])                                 # la baqueta dentro de la palma
            lt = -qrot(qinv(oq), ot) - np.array(WOR_BAQUETA_T[lado])
            pistas[baq][0].append(empaqueta_q(lq, f))
            pistas[baq][1].append((float(f), *map(float, lt)))
            hq, ht = _en_raiz(s, esq, bic, f)
            pq, _ = _en_raiz(s, esq, esq.padre[bic], f)
            biq, coq = brazo(hq, ht, mt)
            pistas[bic][0].append(empaqueta_q(qmul(qinv(pq), biq), f))
            pistas[ant][0].append(empaqueta_q(coq, f))
            pistas[pal][0].append(empaqueta_q(qmul(qinv(qmul(biq, coq)), mq), f))
        nuevas.update(pistas)
    for b, (q, t) in nuevas.items():
        s.quats[b] = q
        if t:
            s.trans[b] = t
        if s.partial is not None:
            s.partial[b // 32] |= 1 << (b % 32)
    return s
