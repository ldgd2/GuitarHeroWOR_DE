#!/usr/bin/env python3
"""
================================================================================
convert_ghwt.py - Convertidor Oficial de Guitar Hero: World Tour para GHWoR DE
================================================================================
Convierte las 86 canciones de Guitar Hero World Tour (PC / Xenon) al formato nativo
de Guitar Hero: Warriors of Rock DE:
  - Chart completo (.note con todas las dificultades: Expert, Hard, Medium, Easy, Beginner)
  - Audio multi-canal Xenon re-cifrado (_1, _2, _3, _preview)
  - Animaciones faciales, cámaras (.perf), momentos de banda y loops de escenario
  - Curvas de volumen de mezcla (_rms.qd)
  - Registro en gh6_songlist y gh6_songlist_props (sobre lo que ya tenga el mod: no quita ni reordena)
  - Categorización oficial con album_title = 0x5b7eab5e ("Guitar Hero World Tour")
    para que al pulsar Amarillo (Yellow) en la lista de canciones aparezcan
    todas agrupadas bajo la sección "Guitar Hero World Tour".
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import struct
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools" / "wtde2wor"))
sys.path.insert(0, str(REPO_ROOT / "tools"))

from ghwt_metadata import GHWT_SONGS
from build_customs import (
    TEMPLATE,
    M_CHECKSUM,
    M_NAME,
    M_TITLE,
    M_ARTIST,
    M_YEAR,
    M_DURATION,
    K_PROPS,
    K_LIST,
    QS_FILES,
    _load,
    _pak_index,
    qbkey,
    qskey,
    rename_song_pak,
    set_rms,
    build_audio,
    patch_qs,
    patch_qb_pab,
    pak_base,
    guard_song_list,
    write_mod_toml,
    source_hash,
    chnk,
)
from fsb_crypto import load_key_table
from qb_io import QbFile, QbMember, QbStruct
from wt_song import find_songs, load_chart
from wor_song import build_replacement_pak

BS = "\\"
M_ALBUM_TITLE = 0xA271CDB2       # album_title (campo de categoría / importación en Neversoft)
QS_GHWT = 0x5B7EAB5E             # "\LGuitar Hero World Tour" (ya presente en qs*.pak.xen de WoR)


def ghwt_props_entry(template: QbStruct, name: str, song_info: dict, duration_s: int) -> tuple[QbStruct, list[str]]:
    st = copy.deepcopy(template)
    raw_title = song_info.get("title", name)
    raw_artist = song_info.get("artist", "Guitar Hero World Tour")
    year = int(song_info.get("year", 2008))

    title_str = BS + "L" + raw_title.replace('"', "'").strip()
    artist_str = BS + "L" + raw_artist.replace('"', "'").strip()

    title_key = qskey(title_str)
    artist_key = qskey(artist_str)

    found_album_title = False
    for m in st.members:
        if m.name == M_CHECKSUM:
            m.value = qbkey(name)
        elif m.name == M_NAME:
            m.value = name.encode()
        elif m.name == M_TITLE:
            m.value = title_key
        elif m.name == M_ARTIST:
            m.value = artist_key
        elif m.name == M_YEAR:
            m.value = year
        elif m.name == M_DURATION and duration_s > 0:
            m.value = duration_s
        elif m.name == M_ALBUM_TITLE:
            m.value = QS_GHWT
            found_album_title = True

    # Si la plantilla no traía album_title, añadirlo explícitamente para la sección de ordenación
    if not found_album_title:
        st.members.append(QbMember("qskey", M_ALBUM_TITLE, QS_GHWT))

    lines = [
        f'{title_key:08x} "{title_str}"',
        f'{artist_key:08x} "{artist_str}"',
    ]
    return st, lines


def convert_ghwt(
    ghwt_data_dir: Path,
    out_dir: Path,
    assets_dir: Path,
    keys_path: Path,
    force: bool = False,
    limit: int | None = None,
):
    print("================================================================================")
    print(" Convertidor de Guitar Hero World Tour -> Guitar Hero: Warriors of Rock DE")
    print("================================================================================")
    print(f" Origen GHWT:  {ghwt_data_dir}")
    print(f" Destino Mod:  {out_dir}")
    print(f" Assets WoR:   {assets_dir}")
    print("================================================================================\n")

    if not ghwt_data_dir.exists():
        raise FileNotFoundError(f"No existe el directorio de GHWT: {ghwt_data_dir}")

    # 1. Cargar llaves y plantillas
    table = load_key_table(keys_path)
    tmpl_pak_path = next(
        p for p in (assets_dir / "data" / "songs").iterdir()
        if p.name.lower() == f"{TEMPLATE}_song.pak.xen"
    )
    tmpl_pak = tmpl_pak_path.read_bytes()

    # Cargar plantilla base de props desde qb.pak
    pak_d = _load(assets_dir / "data" / "pak" / "qb.pak.xen")
    pab_d = _load(assets_dir / "data" / "pak" / "qb.pab.xen")
    tmpl_entry = None
    for f in _pak_index(pak_d)[:-1]:
        data = pab_d[f[1] : f[1] + f[2]]
        if K_PROPS.to_bytes(4, "big") in data:
            q = QbFile(data)
            it = q.find(K_PROPS)
            if it is not None:
                tmpl_entry = it.value.get(qbkey(TEMPLATE))
                break
    if tmpl_entry is None:
        raise RuntimeError("No se encontró la plantilla lasso en gh6_songlist_props")

    # 2. Descubrir canciones en GHWT
    print("[1/4] Escaneando archivos de canciones de Guitar Hero World Tour...")
    discovered = find_songs(ghwt_data_dir)
    print(f"      Archivos detectados: {len(discovered)}")

    # Filtrar solo canciones jugables que coincidan con el catálogo oficial
    playable_songs = []
    for s in discovered:
        clean_name = s.name.lower().strip()
        if clean_name.startswith("wt_"):
            clean_name = clean_name[3:]
        if clean_name in GHWT_SONGS:
            s.name = clean_name   # sin prefijo: el nombre interno es wt_<nombre> (nunca wt_wt_)
            s.info = dict(GHWT_SONGS[clean_name])
            s.title = s.info["title"]
            s.artist = s.info["artist"]
            s.year = str(s.info["year"])
            playable_songs.append(s)

    # Eliminar duplicados
    seen = set()
    unique_songs = []
    for s in playable_songs:
        if s.name not in seen:
            seen.add(s.name)
            unique_songs.append(s)

    unique_songs.sort(key=lambda x: x.name)
    if limit and limit > 0:
        unique_songs = unique_songs[:limit]

    print(f"      Canciones oficiales a procesar: {len(unique_songs)}")

    # 3. Preparar directorios de salida
    out_songs = out_dir / "data" / "songs"
    out_music = out_dir / "data" / "music"
    out_pak = out_dir / "data" / "pak"
    out_songs.mkdir(parents=True, exist_ok=True)
    out_music.mkdir(parents=True, exist_ok=True)
    out_pak.mkdir(parents=True, exist_ok=True)

    state_path = out_dir / "ghwt_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() and not force else {}

    # 4. Procesar y convertir canciones
    print("\n[2/4] Convirtiendo charts, audio multi-canal y animaciones...")
    entries: list[QbStruct] = []
    names: list[str] = []
    qs_lines: list[str] = []

    t_start = time.time()
    for idx, song in enumerate(unique_songs, 1):
        target_name = f"wt_{song.name}"
        meta = song.info

        # Comprobar si ya está convertida
        h = source_hash(song)
        pak_out = out_songs / f"{target_name}_song.pak.xen"
        audio_preview = out_music / f"{target_name}_preview.fsb.xen"
        already_done = (state.get(target_name) == h) and pak_out.exists() and audio_preview.exists()

        try:
            chart = load_chart(song)
            end_ms = max((n.time + n.length for v in chart.notes.values() for n in v), default=0)
            dur = max(1, round(end_ms / 1000) + 3)
        except Exception as ex:
            print(f"      [!] Error cargando chart de {song.name}: {ex}")
            dur = 210

        st, lines = ghwt_props_entry(tmpl_entry, target_name, meta, dur)
        entries.append(st)
        names.append(target_name)
        qs_lines.extend(lines)

        if already_done and not force:
            print(f"  [{idx:2d}/{len(unique_songs)}] {meta['title']} ({meta['artist']}) -> Ya convertido [OK]")
            continue

        s_t0 = time.time()
        # A. Construir PAK de la canción
        pak = build_replacement_pak(tmpl_pak, TEMPLATE, song)
        pak = rename_song_pak(pak, TEMPLATE, target_name)
        pak, _rms_how = set_rms(pak, target_name, song)
        pak_out.write_bytes(pak)

        # B. Construir Audio Multi-canal FSB Xenon
        build_audio(song, target_name, assets_dir, table, out_music)

        state[target_name] = h
        elapsed = time.time() - s_t0
        print(f"  [{idx:2d}/{len(unique_songs)}] {meta['title']} ({meta['artist']}) -> Convertido en {elapsed:.2f}s [OK]")

    state_path.write_text(json.dumps(state, indent=2))
    total_conv_time = time.time() - t_start
    print(f"\n      Conversión de canciones completada en {total_conv_time:.1f} segundos.")

    # 5. Parchear qb.pak.xen y qb.pab.xen (gh6_songlist_props y gh6_songlist)
    print("\n[3/4] Registrando canciones en gh6_songlist_props con sección 'Guitar Hero World Tour'...")
    # Si el mod ya tiene qb.pak / qb.pab (customs de build_customs, ejecucion anterior) se parte de ahi:
    # la lista solo crece y en el mismo orden (si cambia, la partida queda corrupta)
    qb_src_assets = pak_base(out_dir, assets_dir, "qb.pab.xen")
    guard_song_list(REPO_ROOT, qb_src_assets, names, "ghwt")
    new_pak, new_pab = patch_qb_pab(qb_src_assets, entries, names, K_PROPS, K_LIST)
    (out_pak / "qb.pak.xen").write_bytes(chnk(new_pak))
    (out_pak / "qb.pab.xen").write_bytes(chnk(new_pab))
    print("      qb.pak.xen y qb.pab.xen generados exitosamente (comprimidos CHNK).")

    # 6. Parchear textos qs (título, artista y categoría en español y otros idiomas)
    print("\n[4/4] Inyectando textos localizados en qs.pak.xen (ES, EN, FR, DE, IT)...")
    for qf in QS_FILES:
        src = pak_base(out_dir, assets_dir, qf) / "data" / "pak" / qf
        (out_pak / qf).write_bytes(patch_qs(src, qs_lines))
    print("      Archivos qs*.pak.xen actualizados.")

    # songstat.pak NO se toca: anadir entradas .stat hace crashear al entrar a quickplay (ver build_customs).
    # Una version anterior de este script lo escribia: se borra para que el juego use el original.
    (out_pak / "songstat.pak.xen").unlink(missing_ok=True)

    # mod.toml comun con build_customs (las dos herramientas escriben este mismo mod)
    write_mod_toml(out_dir)

    print("\n================================================================================")
    print(" ¡CONVERSIÓN COMPLETADA CON ÉXITO!")
    print(f" Total de canciones añadidas: {len(names)}")
    print(" Sección en el juego (Botón Amarillo / Sort): 'Guitar Hero World Tour'")
    print(f" Mod listo en: {out_dir}")
    print("================================================================================\n")


def main():
    parser = argparse.ArgumentParser(description="Convertidor de GHWT a Warriors of Rock DE")
    parser.add_argument(
        "--src",
        default=os.environ.get("GHWT_DATA"),
        help="Ruta de la carpeta DATA de tu copia de GHWT (o la variable de entorno GHWT_DATA)",
    )
    parser.add_argument(
        "--out",
        default=str(REPO_ROOT / "re-wor" / "mods" / "_wtde_customs"),
        help="Directorio de destino del mod",
    )
    parser.add_argument(
        "--assets",
        default=str(REPO_ROOT / "re-wor" / "assets"),
        help="Directorio de assets de WoR",
    )
    parser.add_argument(
        "--keys",
        default=str(REPO_ROOT / "re-wor" / "mods" / "_cache" / "wor_fsb_keys.bin"),
        help="Tabla de llaves XOR de FSB de WoR",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Fuerza la reconversión de todas las canciones",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Límite de canciones a convertir (para pruebas)",
    )

    args = parser.parse_args()
    if not args.src:
        parser.error("falta la carpeta DATA de GHWT: --src RUTA o la variable de entorno GHWT_DATA")
    convert_ghwt(
        ghwt_data_dir=Path(args.src),
        out_dir=Path(args.out),
        assets_dir=Path(args.assets),
        keys_path=Path(args.keys),
        force=args.force,
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
