"""Creación de proyectos de canciones personalizadas (Custom Songs) para Warriors of Rock DE."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from ..core import paths
from ..core.names import qbkey
from qb_io import QbFile
from wor_note import chart_to_note
from wor_pak import PakEntry, dechnk, read_pak, write_pak
from wt_chart import Chart
from .autochart import apply_chart_to_pak, discover_stems, process_autochart

BS = chr(92)


def slugify_song_id(title: str) -> str:
    """Convierte un título en un identificador seguro para el archivo de canción (ej: 'Take Me Out' -> 'takemeout')."""
    s = re.sub(r"[^\w\s-]", "", title.lower())
    s = re.sub(r"[-\s]+", "_", s).strip("-_")
    if not s:
        s = "custom_song"
    if s[0].isdigit():
        s = "c_" + s
    return s[:36]


def find_template_pak() -> tuple[Path, str]:
    """Encuentra un PAK de canción existente para usarlo como plantilla de metadatos y animaciones base."""
    # 1. Preferir allstar de wtde_customs por ser completo y compatible
    preferred = paths.MODS / "_wtde_customs" / "data" / "songs" / "wtde_allstar_song.pak.xen"
    if preferred.exists():
        return preferred, "wtde_allstar"

    # 2. takemeout
    tmo = paths.MODS / "takemeout" / "data" / "songs" / "aTakeMeOut_song.pak.xen"
    if tmo.exists():
        return tmo, "takemeout"

    # 3. Cualquier mod song pak
    for mod in paths.MODS.iterdir():
        if mod.is_dir():
            for f in (mod / "data" / "songs").glob("*_song.pak.xen"):
                old_name = f.name[:-13]
                if old_name.startswith("a") and len(old_name) > 1 and old_name[1].isupper():
                    old_name = old_name[1:]
                return f, old_name.lower()

    raise FileNotFoundError("No se encontró ningún PAK de canción para usar como plantilla base.")


def create_custom_song(metadata: dict) -> dict:
    """Crea la estructura del mod y el PAK de una nueva canción personalizada.

    metadata:
      name / title: Nombre de la canción (ej: 'In The End')
      artist: Artista o banda (ej: 'Linkin Park')
      year: Año (ej: '2001')
      genre: Género (ej: 'Rock')
      song_id: ID técnico opcional (si no se proporciona se deriva del título)
      mod_name: Nombre de la carpeta del mod (por defecto igual a song_id)
      bpm: Tempo inicial en BPM (por defecto 120.0)
      stems_folder: Carpeta con stems de Moises (opcional)
      auto_chart: Booleano para generar el chart inmediatamente si hay stems
    """
    title = str(metadata.get("name") or metadata.get("title") or "Custom Song").strip()
    artist = str(metadata.get("artist") or "Custom Artist").strip()
    year = str(metadata.get("year") or "2024").strip()
    genre = str(metadata.get("genre") or "Rock").strip()

    raw_id = metadata.get("song_id") or ""
    song_id = slugify_song_id(raw_id if raw_id.strip() else title)
    mod_name = slugify_song_id(metadata.get("mod_name") or song_id)

    try:
        bpm = float(metadata.get("bpm") or 120.0)
        if bpm < 40 or bpm > 320:
            bpm = 120.0
    except (TypeError, ValueError):
        bpm = 120.0

    stems_folder = metadata.get("stems_folder")
    auto_chart = bool(metadata.get("auto_chart", False))

    # Rutas del mod
    mod_dir = paths.MODS / mod_name
    songs_dir = mod_dir / "data" / "songs"
    music_dir = mod_dir / "data" / "music"
    songs_dir.mkdir(parents=True, exist_ok=True)
    music_dir.mkdir(parents=True, exist_ok=True)

    # 1. Escribir mod.toml
    mod_toml = mod_dir / "mod.toml"
    mod_content = f"""# Mod para Guitar Hero: Warriors of Rock - Definitive Edition
name = "{title}"
artist = "{artist}"
year = "{year}"
genre = "{genre}"
author = "{artist}"
version = "1.0"
type = "music"
description = "{title} - {artist} ({year})"
"""
    mod_toml.write_text(mod_content, encoding="utf-8")

    # 2. Descubrir stems si se proporcionaron
    discovered = {}
    stems_copied = {}
    if stems_folder:
        try:
            discovered = discover_stems(stems_folder)
            for role, src_path in discovered.items():
                dest_file = music_dir / f"{song_id}_{role}{src_path.suffix.lower()}"
                try:
                    shutil.copy2(src_path, dest_file)
                    stems_copied[role] = dest_file
                except Exception:
                    pass
        except Exception as ex:
            print(f"[CustomSong] Advertencia al escanear stems: {ex}")

    # 3. Preparar PAK base
    template_path, old_name = find_template_pak()
    raw = template_path.read_bytes()
    if raw[:4] == b"CHNK":
        raw = dechnk(raw)
    ents, last, first = read_pak(raw)

    new_ctx = qbkey(song_id)

    # Calcular duración en ms
    duration_ms = 180000  # 3 minutos por defecto
    if stems_copied:
        try:
            import miniaudio
            for p in stems_copied.values():
                info = miniaudio.get_file_info(str(p))
                if info.duration > 0:
                    duration_ms = max(duration_ms, int(info.duration * 1000) + 2000)
        except Exception:
            pass

    # Generar fretbars iniciales para el BPM especificado
    beat_ms = 60000.0 / bpm
    fretbars = [int(i * beat_ms) for i in range(int(duration_ms / beat_ms) + 1)]

    # Construir chart inicial
    initial_chart = Chart(song_id)
    initial_chart.fretbars = fretbars
    note_bytes = chart_to_note(initial_chart)

    k_old_note = qbkey(f"songs{BS}{old_name}.note")
    k_old_perf = qbkey(f"songs{BS}{old_name}.perf")
    k_old_mid = qbkey(f"songs{BS}{old_name}.mid.qb")

    k_new_note = qbkey(f"songs{BS}{song_id}.note")
    k_new_perf = qbkey(f"songs{BS}{song_id}.perf")
    k_new_mid = qbkey(f"songs{BS}{song_id}.mid.qb")

    new_ents = []
    found_note = False

    for e in ents:
        if e.fullname == k_old_note:
            new_ents.append(PakEntry(e.type, new_ctx, k_new_note, k_new_note, 0, 0, note_bytes))
            found_note = True
        elif e.fullname == k_old_perf:
            new_ents.append(PakEntry(e.type, new_ctx, k_new_perf, k_new_perf, 0, 0, e.data))
        elif e.fullname == k_old_mid:
            try:
                q = QbFile(e.data)
                for it in q.items:
                    for suffix in ["_fretbars", "_anim_notes", "_drums_notes", "_crowd_notes", "_lightshow_notes"]:
                        if it.name == qbkey(f"{old_name}{suffix}"):
                            it.name = qbkey(f"{song_id}{suffix}")
                e_data = q.build()
            except Exception:
                e_data = e.data
            new_ents.append(PakEntry(e.type, new_ctx, k_new_mid, k_new_mid, 0, 0, e_data))
        elif e.type == 0xCD452536 and len(e.data) > 0:
            try:
                q = QbFile(e.data)
                changed = False
                for it in q.items:
                    if it.name == qbkey(f"{old_name}_scriptevents"):
                        it.name = qbkey(f"{song_id}_scriptevents")
                        changed = True
                    elif it.name == qbkey(f"{old_name}_facial"):
                        it.name = qbkey(f"{song_id}_facial")
                        changed = True
                e_data = q.build() if changed else e.data
            except Exception:
                e_data = e.data
            new_ents.append(PakEntry(e.type, new_ctx, e.fullname, e.fullname, 0, 0, e_data))
        else:
            new_ents.append(PakEntry(e.type, new_ctx, e.fullname, e.fullname, 0, 0, e.data))

    if not found_note:
        # Añadir entrada .note si no existía con el nombre de plantilla
        new_ents.append(PakEntry(0xA7F505C4, new_ctx, k_new_note, k_new_note, 0, 0, note_bytes))

    out_pak = songs_dir / f"{song_id}_song.pak.xen"
    pak_bytes = write_pak(new_ents, header_area=first, last=last)
    out_pak.write_bytes(pak_bytes)

    song_pak_id = f"mod:{mod_name}/{song_id}_song.pak.xen"

    # 4. Si se solicitó auto-chart con stems
    chart_summary = None
    if auto_chart and discovered:
        try:
            chart, _stats = process_autochart(discovered, song_id, existing_fretbars=fretbars, bpm=bpm, folder_hint=stems_folder or "")
            apply_chart_to_pak(song_pak_id, chart)
            chart_summary = {
                "guitar": len(chart.notes.get(("guitar", "expert"), [])),
                "bass": len(chart.notes.get(("bass", "expert"), [])),
                "drums": len(chart.notes.get(("drums", "expert"), [])),
                "vocals": len(chart.vocals),
                "phrases": len(chart.vocal_phrases),
            }
        except Exception as ex:
            print(f"[CustomSong] Advertencia al generar auto-chart inicial: {ex}")

    return {
        "ok": True,
        "id": song_pak_id,
        "mod": mod_name,
        "name": song_id,
        "title": title,
        "artist": artist,
        "year": year,
        "genre": genre,
        "file": str(out_pak),
        "stems_count": len(discovered),
        "chart_summary": chart_summary,
    }
