"""Cortes de camara de una cancion de la familia de World Tour para el .perf de WoR.

Los dos juegos numeran igual las tomas (CameraCuts_NoteMapping: 8 guitarrista de cerca, 10/11 camaras moviles que lo
siguen, 28 plano largo, 43 publico...), asi que cada corte pasa con su instante, su duracion y su toma. Diferencias:

  * WoR separa dos pistas. autocutcameras lleva la cancion entera con tomas normales; momentcameras, solo los tramos
    en los que manda la camara de un clip (3..6 = camara 0..3 del clip que suena) o el plano de un solo (33, 35, 36).
    El juego lee la de momento y, cuando no tiene nada, la otra.
    (Antes la de momento cubria toda la cancion, donde las tomas moviles 10, 11, 15... no se pueden usar: se
    cambiaban por planos fijos y la cancion entera se veia estatica.)
  * Una camara 3..6 sin su clip sonando cae al origen, bajo el escenario: ahi se usan tomas normales.
  * La toma movil de un musico sigue a su BUCLE: mientras esta en un clip no tiene nada que seguir (en las canciones
    de WoR se evita: 75 casos de 2759) y se cambia por su plano de cerca o de escenario.
  * Si los clips no se tocan (grupo con dos guitarras, opciones), WoR usa la otra pista, que por eso no tiene huecos.
"""
from __future__ import annotations

import struct

from wt_chart import qbkey

Corte = tuple[int, int, int]        # (instante ms, duracion ms, toma)

# Tomas que usan las canciones de WoR en cada pista (medido en todas las del juego).
AUTOCUT = {8, 9, 10, 11, 13, 14, 15, 16, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 38, 43, 45, 46, 48, 57, 58,
           60, 61, 62, 63, 68, 69, 74, 75}
MOMENTO = {3, 4, 5, 6, 8, 9, 13, 14, 18, 19, 23, 24, 26, 28, 29, 31, 33, 35, 36, 43, 45, 57, 60, 62, 63, 64, 65, 68,
           69, 75, 94, 95, 96, 97, 98}
CLIP = {3, 4, 5, 6}
# Notas que no son tomas (Smash Hits, Metallica y Van Halen): activar camaras, filtros de pantalla para el corte
# siguiente, desenfoques, destello y fundidos. No se traducen.
NO_TOMA = {0, 1, *range(81, 89), *range(101, 128)}
SOLOS = {33, 35, 36}                # planos de solo: van a la pista de momento
# Tomas de WT sin equivalente en autocut: solos -> musico de cerca; un solo jugador -> guitarrista; especiales -> orbita
EQUIVALE = {33: 8, 34: 13, 35: 23, 36: 18, 38: 10, 40: 74, 41: 74}
# toma movil -> (musico al que sigue, toma cuando esta en un clip)
MOVIL = {10: ("guitarist", 8), 11: ("guitarist", 9), 15: ("vocalist", 13), 16: ("vocalist", 14),
         20: ("bassist", 18), 21: ("bassist", 19), 25: ("drummer", 23), 26: ("drummer", 24)}
RELLENO = (28, 13, 29, 8, 43, 25, 31, 18, 30)     # rotacion para los huecos: general y detalle alternados
MINIMO = 500                        # un trozo mas corto no merece corte: se une al de al lado
LARGO = 6500                        # ninguna toma de WoR dura mas: las mas largas se parten
TROZO = 2600
COLA = 15000                        # cortes utiles despues de la ultima nota (la despedida)


def de_notas(valores: list[int]) -> list[Corte]:
    """<cancion>_cameras_notes de WT: pares (instante, toma << 16 | duracion)."""
    cortes = ((valores[i], valores[i + 1] & 0xFFFF, (valores[i + 1] >> 16) & 0xFF)
              for i in range(0, len(valores) - 1, 2))
    return sorted(c for c in cortes if c[2] not in NO_TOMA)


class _Relleno:
    def __init__(self):
        self.i = 0

    def toma(self, evita: int | None) -> int:
        while True:
            n = RELLENO[self.i % len(RELLENO)]
            self.i += 1
            if n != evita:
                return n


def pistas(cortes: list[Corte], ventanas: list[tuple[int, int, set[int]]],
           ocupados: dict[str, list[tuple[int, int]]], fin: int) -> tuple[list[Corte], list[Corte]]:
    """(autocutcameras, momentcameras). ventanas: [(inicio, fin, {slots de camara})] de los clips;
    ocupados: {musico: [(inicio, fin)]} cuando esta en un clip."""
    # hay canciones personalizadas con cortes hasta horas despues del final
    cortes = [c for c in cortes if c[0] < fin + COLA]
    # 1) que se quiere ver en cada instante: tramos (inicio, fin, toma o None si hay que rellenar, camara de momento)
    tramos: list[list] = []
    for i, (t, ms, nota) in enumerate(cortes):
        sig = cortes[i + 1][0] if i + 1 < len(cortes) else max(fin, t + ms)
        if sig <= t:
            continue
        hasta = sig if sig - (t + ms) < 2 * MINIMO else t + ms
        if nota in CLIP:
            tramos += _tramos_de_clip(t, hasta, nota, ventanas)
        else:
            tramos.append([t, hasta, EQUIVALE.get(nota, nota), nota if nota in SOLOS else None])
        if hasta < sig:
            tramos.append([hasta, sig, None, None])
    if not tramos:
        return [], []
    if tramos[0][0] > 0:
        tramos.insert(0, [0, tramos[0][0], None, None])
    _une_cortos(tramos)

    # 2) pista normal: toda la cancion, cortando tambien donde empiezan y acaban los de momento
    auto: list[Corte] = []
    momento: list[Corte] = []
    rel = _Relleno()
    for a, b, toma, mom in tramos:
        if mom is not None:
            momento.append((a, min(b - a, 0xFFFF), mom))
        if toma in MOVIL and any(x < b and a < y and min(b, y) - max(a, x) > 0.25 * (b - a)
                                 for x, y in ocupados.get(MOVIL[toma][0], [])):
            toma = MOVIL[toma][1]
        if toma not in AUTOCUT:
            toma = None
        partes = 1 if toma is not None and b - a <= LARGO else max(1, round((b - a) / TROZO))
        for k in range(partes):
            x, y = a + (b - a) * k // partes, a + (b - a) * (k + 1) // partes
            n = toma if k == 0 and toma is not None else rel.toma(auto[-1][2] if auto else None)
            auto.append((x, y - x, n))
    return auto, momento


def _tramos_de_clip(a: int, b: int, nota: int, ventanas) -> list[list]:
    """Parte el corte 3..6 de [a, b) en lo que cubre un clip con esa camara y lo que no."""
    out, t = [], a
    for ini, fin, slots in sorted(ventanas, key=lambda v: v[:2]):
        x, y = max(t, ini), min(b, fin)
        if nota - 3 not in slots or y - x < MINIMO:
            continue
        if x > t:
            out.append([t, x, None, None])
        out.append([x, y, None, nota])
        t = y
    if t < b:
        out.append([t, b, None, None])
    return out


def _une_cortos(tramos: list[list]) -> None:
    """Quita los tramos de relleno minimos (un corte de 30 ms se ve como un parpadeo): los toma el vecino."""
    i = 0
    while i < len(tramos):
        a, b, _toma, mom = tramos[i]
        if b - a >= MINIMO or mom is not None or len(tramos) == 1:
            i += 1
            continue
        ant = tramos[i - 1] if i else None
        sig = tramos[i + 1] if i + 1 < len(tramos) else None
        # la camara de un clip solo vale mientras dura: mejor alargar una toma normal
        if ant is not None and (ant[3] is None or sig is None or sig[3] is not None):
            ant[1] = b
        else:
            sig[0] = a
        tramos.pop(i)


def escribe(perf: bytes, auto: list[Corte], momento: list[Corte]) -> bytes:
    """El .perf con las dos pistas cambiadas (lo demas, igual)."""
    nuevas = {qbkey("autocutcameras"): auto, qbkey("momentcameras"): momento}
    nota = qbkey("gh5_camera_note")
    out = bytearray(perf[:0x1C])
    off = 0x1C
    for _ in range(struct.unpack_from(">I", perf, 8)[0]):
        name, n, typ = struct.unpack_from(">III", perf, off)
        fin = off + 12 + n * (7 if typ == nota else 1000)
        cuerpo = perf[off + 12:fin]
        if typ == nota and name in nuevas and (nuevas[name] or name == qbkey("momentcameras")):
            n, cuerpo = len(nuevas[name]), b"".join(struct.pack(">IHB", *c) for c in nuevas[name])
        out += struct.pack(">III", name, n, typ) + cuerpo
        off = fin
    if off != len(perf):
        raise ValueError(f".perf con formato inesperado ({off} != {len(perf)})")
    return bytes(out)
