#!/usr/bin/env python3
"""Vuelve a convertir las canciones YA instaladas en re-wor/mods/songs con el conversor actual.

Solo cambia el contenido de <cancion>_song.pak.xen (notas, animaciones, camaras, cara). No toca la lista de canciones,
los textos, el audio ni la curva de volumen, asi que la partida guardada sigue valiendo.

  python tools/regenerar_canciones.py --src DATA_DE_WT            (o la variable GHWT_DATA); --prueba = no escribe nada
  python tools/regenerar_canciones.py --solo-bucles     (repara la precarga de bucles de las ya instaladas, sin discos)
  python tools/regenerar_canciones.py --src DATA --solo-notas   (solo el chart: tapping y sostenidos solapados)

Antes de escribir guarda los paks en re-wor/user_backups/<fecha>_regenerar_canciones/. Las canciones editadas en
DE Studio se saltan (perderian la edicion); con --editadas se regeneran tambien.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]          # GuitarHeroWOR_DE
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor"), str(ROOT / "tools" / "wormod")]

import anim_origen  # noqa: E402
from build_customs import BS, TEMPLATE, chnk, internal_name, rename_song_pak  # noqa: E402
from wor_pak import dechnk, read_pak, write_pak  # noqa: E402
from qb_io import QbArray, QbFile  # noqa: E402
from wor_song import build_replacement_pak, bucles_sin_precargar, rebuild_perf_lists  # noqa: E402
from wt_chart import qbkey  # noqa: E402
from song_package import motivo_editada, todas  # noqa: E402
from wt_song import find_songs, load_chart  # noqa: E402
from wor_note import chart_to_note  # noqa: E402


def convierte(tarea) -> tuple[str, Path, bytes | None, dict | str]:
    nombre, dst, song, plantilla, ani = tarea
    informe: dict = {}
    try:
        viejo = dst.read_bytes()
        pak = build_replacement_pak(plantilla, TEMPLATE, song, origen=anim_origen.origenes(ani), informe=informe)
        ents, last, first = read_pak(rename_song_pak(pak, TEMPLATE, nombre))
        rms = qbkey(f"songs{BS}{nombre}_rms.qd")
        nuevo = next(e for e in ents if e.fullname == rms)
        nuevo.data = next(e for e in read_pak(dechnk(viejo))[0] if e.fullname == rms).data
        pak = write_pak(ents, header_area=first, last=last)
        return nombre, dst, chnk(pak) if viejo[:4] == b"CHNK" else pak, informe
    except Exception:  # noqa: BLE001 - una cancion rota no impide las demas
        return nombre, dst, None, traceback.format_exc()


def repara_bucles(nombre: str, dst: Path) -> bytes | None:
    """El mismo pak con las listas de precarga del .perf en el bloque de cada musico. None si ya estaba bien."""
    viejo = dst.read_bytes()
    ents, last, first = read_pak(dechnk(viejo) if viejo[:4] == b"CHNK" else viejo)
    perf = next((e for e in ents if e.fullname == qbkey(f"songs{BS}{nombre}.perf")), None)
    eventos = []
    for e in ents:
        if e.type == qbkey(".qb"):
            it = QbFile(e.data).find(qbkey(f"{nombre}_scriptevents"))
            if it is not None and isinstance(it.value, QbArray) and it.value.elem == "struct":
                eventos = it.value.values
    if perf is None or not bucles_sin_precargar(perf.data, eventos):
        return None
    perf.data = rebuild_perf_lists(perf.data, eventos)
    if bucles_sin_precargar(perf.data, eventos):
        raise ValueError("siguen faltando bucles en la precarga")
    pak = write_pak(ents, header_area=first, last=last)
    return chnk(pak) if viejo[:4] == b"CHNK" else pak


def nuevas_notas(tarea) -> tuple[str, Path, bytes | None, str]:
    """El mismo pak con solo el .note convertido otra vez desde el original. None si no cambia."""
    nombre, dst, song = tarea
    try:
        import copy
        viejo = dst.read_bytes()
        ents, last, first = read_pak(dechnk(viejo) if viejo[:4] == b"CHNK" else viejo)
        k = qbkey(f"songs{BS}{nombre}.note")
        e = next((x for x in ents if x.fullname == k), None)
        if e is None:
            return nombre, dst, None, "no tiene .note"
        chart = copy.copy(song.chart or load_chart(song))
        chart.name = nombre
        note = chart_to_note(chart)
        from wor_note import pon_solos
        antes = [x.data for x in ents]
        e.data = note
        pon_solos(ents, nombre, chart)
        if [x.data for x in ents] == antes:
            return nombre, dst, None, "igual"
        taps = sum(len(v) for (i, d), v in chart.tapping.items() if d == "expert")
        solos = sum(len(v) for v in chart.solos.values())
        pak = write_pak(ents, header_area=first, last=last)
        return nombre, dst, chnk(pak) if viejo[:4] == b"CHNK" else pak, f"{taps} frases de tapping en experto, {solos} solos"
    except Exception:  # noqa: BLE001
        return nombre, dst, None, traceback.format_exc()


def guarda(dst: Path, pak: bytes, copia: Path) -> None:
    copia.mkdir(parents=True, exist_ok=True)
    shutil.copy2(dst, copia / dst.name)
    tmp = dst.with_suffix(".tmp")
    tmp.write_bytes(pak)
    tmp.replace(dst)


def solo_bucles(canciones: list[str], prueba: bool, copia: Path) -> int:
    bien = mal = 0
    for c in todas():
        if (canciones and c.id not in canciones) or not c.pak.is_file():
            continue
        try:
            pak = repara_bucles(c.id, c.pak)
            if pak is not None:
                if not prueba:
                    guarda(c.pak, pak, copia)
                bien += 1
        except Exception:  # noqa: BLE001 - una cancion rota no impide las demas
            mal += 1
            print(f"  ! {c.id}: se queda como estaba\n{traceback.format_exc()}")
    print(f"{bien} canciones {'por reparar' if prueba else 'reparadas'}, {mal} con error")
    if bien and not prueba:
        print(f"copia de seguridad: {copia}")
    return 1 if mal else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("canciones", nargs="*", help="solo estas (wt_beatit, wtde_creep...); por defecto, todas")
    ap.add_argument("--src", default=os.environ.get("GHWT_DATA"), help="carpeta DATA del juego (World Tour, Smash Hits...)")
    ap.add_argument("--customs", nargs="*", default=[str(ROOT / "song")], help="carpetas de canciones personalizadas")
    ap.add_argument("--editadas", action="store_true", help="regenerar tambien las editadas en DE Studio")
    ap.add_argument("--solo-bucles", action="store_true", help="solo reparar las listas de bucles; no necesita --src")
    ap.add_argument("--prueba", action="store_true", help="convierte y comprueba, pero no escribe")
    ap.add_argument("--solo-notas", action="store_true", help="solo el chart (.note): no toca animaciones ni camaras")
    ap.add_argument("--procesos", type=int, default=max(1, min(6, (os.cpu_count() or 2) - 1)))
    a = ap.parse_args()
    copia = ROOT / "re-wor" / "user_backups" / f"{dt.datetime.now():%Y%m%d_%H%M%S}_regenerar_canciones"
    if a.solo_bucles:
        return solo_bucles(a.canciones, a.prueba, copia)

    ani = None
    fuentes = {}
    if a.src:
        ident = anim_origen.identifica(Path(a.src))[0]
        ani = anim_origen.carpeta_de(Path(a.src))
        for s in find_songs(Path(a.src)):
            fuentes.setdefault(f"{ident}_{s.name.lower().strip().removeprefix(f'{ident}_')}", s)
    for c in a.customs:
        for s in find_songs(c):
            if s.kind == "custom":
                fuentes.setdefault(internal_name(s.name), s)

    if a.solo_notas:
        bien = mal = igual = 0
        for c in todas():
            n = c.id
            if (a.canciones and n not in a.canciones) or not c.pak.is_file() or n not in fuentes:
                continue
            motivo = "" if a.editadas else motivo_editada(n, c.pak)
            # los efectos (.edfx) van aparte del pak: cambiar solo el .note no los toca
            if motivo and motivo != "tiene efectos de DE Studio":
                print(f"  - {n}: {motivo}; se queda como estaba (--editadas para regenerarla)")
                continue
            n, dst, pak, info = nuevas_notas((n, c.pak, fuentes[n]))
            if pak is None:
                if info == "igual":
                    igual += 1
                else:
                    mal += 1
                    print(f"  ! {n}: se queda como estaba\n{info}")
                continue
            bien += 1
            print(f"  + {n}: {info}")
            if not a.prueba:
                guarda(dst, pak, copia)
        print(f"{bien} canciones con notas {'por cambiar' if a.prueba else 'cambiadas'}, {igual} iguales, {mal} con error")
        if bien and not a.prueba:
            print(f"copia de seguridad: {copia}")
        return 1 if mal else 0

    plantilla = next(p for p in (ROOT / "re-wor/assets/data/songs").iterdir()
                     if p.name.lower() == f"{TEMPLATE}_song.pak.xen").read_bytes()
    tareas = []
    for c in todas():
        n = c.id
        if (a.canciones and n not in a.canciones) or not c.pak.is_file():
            continue
        motivo = "" if a.editadas else motivo_editada(n, c.pak)
        if n not in fuentes:
            print(f"  - {n}: no encuentro el original; se queda como estaba")
        elif motivo:
            print(f"  - {n}: {motivo}; se queda como estaba (--editadas para regenerarla)")
        else:
            tareas.append((n, c.pak, fuentes[n], plantilla, ani))

    mal = bien = 0
    with ProcessPoolExecutor(a.procesos) as ex:
        for n, dst, pak, info in ex.map(convierte, tareas):
            if pak is None:
                mal += 1
                print(f"  ! {n}: se queda como estaba\n{info}")
                continue
            bien += 1
            print(f"  + {n}: {info.get('clips', 0)} clips ({info.get('aproximados', 0)} aproximados), "
                  f"{info.get('cortes', 0)} cortes, {dst.stat().st_size / 1e6:.1f} -> {len(pak) / 1e6:.1f} MB")
            if not a.prueba:
                guarda(dst, pak, copia)
    print(f"{bien} canciones {'comprobadas' if a.prueba else 'regeneradas'}, {mal} con error")
    if bien and not a.prueba:
        print(f"copia de seguridad: {copia}")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
