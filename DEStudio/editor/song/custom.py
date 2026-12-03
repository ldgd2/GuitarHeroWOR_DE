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

    # 2b. Audio que suena en el juego (<id>_1/_2/_3/_preview.fsb.xen): los .mp3 sueltos solo los usa el editor.
    # La cancion NO entra sola en la lista del juego: anadirla reinicia la partida (ver
    # tools/wtde2wor/register_song.py, que se lanza a mano).
    if stems_copied:
        try:
            from midi_chart import build_fsb
            build_fsb(stems_copied, song_id, music_dir, Path(str(stems_folder).strip().strip('"')))
        except Exception as ex:
            print(f"[CustomSong] Advertencia: no se pudo crear el audio del juego (.fsb): {ex}")

    # 3. Preparar PAK base
    template_path, old_name = find_template_pak()
    raw = template_path.read_bytes()
    if raw[:4] == b"CHNK":
        raw = dechnk(raw)
    ents, last, first = read_pak(raw)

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

    # Renombrado completo de la plantilla (rutas, contexto, nombre de cada entrada, items de los .qb, secciones del
    # .perf y el .qb de scriptevents), igual que las customs de GHWT:DE. Renombrar solo las rutas dejaba el
    # nombre de las entradas y los .mid.qs/_rms.qd con el de la plantilla: el juego cargaba el audio pero no
    # encontraba las notas (pista vacia).
    from build_customs import rename_song_pak
    renamed = rename_song_pak(write_pak(ents, header_area=first, last=last), old_name, song_id)
    ents, last, first = read_pak(renamed)
    k_note = qbkey(f"songs{BS}{song_id}.note")
    note_e = next((e for e in ents if e.fullname == k_note), None)
    if note_e is None:
        raise RuntimeError(f"la plantilla {template_path.name} no tiene .note")
    note_e.data = note_bytes

    out_pak = songs_dir / f"{song_id}_song.pak.xen"
    pak_bytes = write_pak(ents, header_area=first, last=last)
    out_pak.write_bytes(pak_bytes)
    # La curva de volumen lleva dentro la clave <id>_RMS_MAP: con la de la plantilla el juego crashea al empezar
    # la cancion (GetRMSData). Se rehace con el audio del juego si se pudo crear.
    if all((music_dir / f"{song_id}_{k}.fsb.xen").exists() for k in ("1", "2", "3")):
        try:
            from midi_chart import update_rms
            update_rms(out_pak, song_id, music_dir)
        except Exception as ex:
            print(f"[CustomSong] Advertencia: no se pudo rehacer la curva de volumen: {ex}")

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
