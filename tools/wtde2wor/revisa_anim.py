#!/usr/bin/env python3
"""Mide la animacion de canciones de WoR ya construidas sin abrir el juego: brazos estirados, clips pisados y camaras.

    python tools/wtde2wor/revisa_anim.py re-wor/mods/songs [--patron "wt_*"] [--detalle]

Un brazo esta estirado si su objetivo de IK queda mas lejos del hombro que wt_clipdefs.limite (en largos de brazo) en algun
momento del tramo que toca el clip (los bucles originales de WoR llegan como mucho a 1.16)."""
from __future__ import annotations

import argparse
import copy
import struct
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anim_origen  # noqa: E402
import camaras_wt  # noqa: E402
from band_loops import MUSICOS, ocupado  # noqa: E402
from pose import Esqueleto, alcance  # noqa: E402
from qb_io import QbArray, QbFile, QbStruct  # noqa: E402
from ska_convert import read_ska  # noqa: E402
from wor_pak import dechnk, read_pak  # noqa: E402
from wor_song import (BS, EXT_QB, K_CHARS, K_CLIP, K_NAME, K_PARAMS, K_SCR, K_SF, K_EF, K_TIME, MUSICO, PLAY_CLIP, PLAY_LOOP,  # noqa: E402
                      SKA_TYPE, clip_windows, tramos_de_clip)
from wt_chart import qbkey  # noqa: E402
from wt_clipdefs import limite  # noqa: E402

ROL = {qbkey(m): m for m in (*MUSICOS, "drummer")}


def esqueletos() -> tuple[Esqueleto, Esqueleto] | None:
    """(normal, baterista de WoR). El cuerpo es el mismo que el de WT; cambia de donde cuelgan las manos."""
    d = anim_origen.origenes().archivo(qbkey(MUSICO))
    if d is None:
        return None
    e = Esqueleto(d)
    b = copy.deepcopy(e)
    for h in (126, 127):
        b.padre[h], b.t[h] = 0, np.zeros(3)
    return e, b


def partes(pak: bytes, nombre: str):
    """(eventos, clips, {anim: .ska}, {pista: cortes}) de un pak de cancion de WoR."""
    eventos, clips, skas, camaras = [], {}, {}, {}
    for e in read_pak(dechnk(pak))[0]:
        if e.type == SKA_TYPE:
            skas[e.fullname] = e.data
        elif e.type == EXT_QB:
            q = QbFile(e.data)
            it = q.find(qbkey(f"{nombre}_scriptevents"))
            if it is not None and isinstance(it.value, QbArray):
                eventos = it.value.values
            clips.update({i.name: i.value for i in q.items if isinstance(i.value, QbStruct)
                          and isinstance(i.value.get(K_CHARS), QbArray) and i.value.get(K_CHARS).elem == "struct"})
        elif e.fullname == qbkey(f"songs{BS}{nombre}.perf"):
            o = 0x1C
            for _ in range(struct.unpack_from(">I", e.data, 8)[0]):
                n, c, t = struct.unpack_from(">III", e.data, o)
                if t == qbkey("gh5_camera_note"):
                    camaras[n] = [struct.unpack_from(">IHB", e.data, o + 12 + 7 * i) for i in range(c)]
                o += 12 + c * (7 if t == qbkey("gh5_camera_note") else 1000)
    return eventos, clips, skas, camaras


def revisa(pak: bytes, nombre: str, esq=None) -> tuple[Counter, list[str]]:
    esq = esq or esqueletos()
    eventos, clips, skas, camaras = partes(pak, nombre)
    c, mal, cache = Counter(), [], {}
    for ev in eventos:
        p = ev.get(K_PARAMS)
        if ev.get(K_SCR) != PLAY_CLIP or p.get(K_CLIP) not in clips:
            continue
        c["clips"] += 1
        a, b = (p.get(K_SF) or 0) / 30, (p.get(K_EF) or 0) / 30
        for ch in clips[p.get(K_CLIP)].get(K_CHARS).values:
            rol, anim = ROL.get(ch.get(K_NAME)), ch.get(qbkey("anim"))
            if rol is None or anim not in skas or esq is None:
                c["musicos sin animacion"] += anim not in skas
                continue
            c["musicos en clips"] += 1
            k = (rol, anim, a, b, ch.get(qbkey("ik_targetl")), ch.get(qbkey("ik_targetr")))
            if k not in cache:
                s = read_ska(skas[anim])
                peor = 0.0      # cuanto se pasa del limite la peor de las dos manos
                for lado, ik in (("L", k[4]), ("R", k[5])):
                    nombre_ik = "guitar" if ik == qbkey("guitar") and rol != "drummer" else "slave"
                    x = max(alcance(esq[rol == "drummer"], s, lado, nombre_ik, a, max(a, b), 0.5), default=0.0)
                    peor = max(peor, x / limite(lado, ik))
                cache[k] = peor
            if cache[k] > 1:
                c[f"brazo estirado: {rol}"] += 1
                mal.append(f"{nombre} {ev.get(K_TIME)} ms {rol} clip {p.get(K_CLIP):08x} anim {anim:08x} x{cache[k]:.2f}")
    tramos = tramos_de_clip(eventos, clips)
    for ev in eventos:
        if ev.get(K_SCR) == PLAY_LOOP:
            c["bucles"] += 1
            quien = ev.get(K_PARAMS).get(K_NAME)
            # al empezar un clip es normal (el clip entra despues); en medio, lo corta
            c["bucle que corta un clip"] += any(x + 300 < ev.get(K_TIME, 0) < y - 300 for x, y in ocupado(tramos, quien))
    auto = camaras.get(qbkey("autocutcameras"), [])
    mom = camaras.get(qbkey("momentcameras"), [])
    fin = max((ev.get(K_TIME, 0) for ev in eventos), default=0) + 60000
    sobran = sum(x[0] > fin for x in (*auto, *mom))
    if sobran:
        c["cortes despues del final"] += sobran
        mal.append(f"{nombre} {sobran} cortes de camara despues del final de la cancion")
        auto, mom = [x for x in auto if x[0] <= fin], [x for x in mom if x[0] <= fin]
    vent = clip_windows(eventos, clips)
    vistos = [x for x in auto if not any(t <= x[0] + x[1] / 2 < t + d for t, d, _ in mom)] + list(mom)
    c["cortes vistos"] += len(vistos)
    c["cortes moviles"] += sum(n in camaras_wt.MOVIL or n in camaras_wt.CLIP or n >= 90 for _, _, n in vistos)
    c["cortes > 7 s"] += sum(d > 7000 for _, d, _ in vistos)
    c["cortes < 0.3 s"] += sum(d < 300 for _, d, _ in vistos)
    c["camara de clip sin clip"] += sum(n in camaras_wt.CLIP and not any(
        a - 100 <= t + d / 2 < b + 100 and n - 3 in s for a, b, s in vent) for t, d, n in mom)
    return c, mal


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path)
    ap.add_argument("--patron", default="*")
    ap.add_argument("--detalle", action="store_true")
    a = ap.parse_args()
    esq = esqueletos()
    if esq is None:
        print("sin re-wor/ani/wt no se pueden medir los brazos (tools/extraer_anim.py)")
    total, n = Counter(), 0
    for p in sorted(a.carpeta.rglob(a.patron + "_song.pak.xen")):
        c, mal = revisa(p.read_bytes(), p.name[:-len("_song.pak.xen")].lower(), esq)
        total.update(c)
        n += 1
        for m in mal if a.detalle else ():
            print("  " + m)
    print(f"{n} canciones")
    for k in sorted(total):
        print(f"  {k:28} {total[k]}")


if __name__ == "__main__":
    main()
