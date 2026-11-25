"""Rutas HTTP de Auto-Chart: inspección de pistas de audio y generación de notas."""
from __future__ import annotations

import os
from pathlib import Path

from ..core import paths
from ..song import autochart as AC
from ..song.library import song_path
from .http import router


def _inspect_impl(folder_or_files: str):
    if not folder_or_files:
        return {"error": "Debes especificar la ruta de la carpeta o archivos de pistas (Moises)", "stems": {}, "count": 0}

    stems = AC.discover_stems(folder_or_files)
    result = {}
    for key, p in stems.items():
        try:
            stat = p.stat()
            size_mb = round(stat.st_size / (1024 * 1024), 2)
            result[key] = {
                "name": p.name,
                "path": str(p),
                "ext": p.suffix.lower(),
                "size_mb": size_mb,
            }
        except Exception:  # noqa: BLE001
            result[key] = {"name": p.name, "path": str(p)}

    return {"stems": result, "count": len(result)}


@router.post("/api/chart/inspect_stems")
def inspect_stems(req):
    """Inspecciona una carpeta o archivos para detectar pistas separadas de audio (POST)."""
    try:
        body = req.json() or {}
    except Exception:
        body = {}
    folder_or_files = body.get("path") or body.get("stems") or body.get("folder") or req.query.get("path") or "" or body.get("folder") or req.query.get("path") or ""
    return _inspect_impl(folder_or_files)


@router.get("/api/chart/inspect_stems")
def inspect_stems_get(req):
    """Inspecciona una carpeta o archivos para detectar pistas separadas de audio (GET)."""
    folder_or_files = req.query.get("path") or req.query.get("stems") or req.query.get("folder") or ""
    return _inspect_impl(folder_or_files)


@router.get("/api/chart/full")
def chart_full(req):
    """Devuelve las notas completas de todos los instrumentos y dificultades."""
    song_id = req.arg("id")
    p_song = song_path(song_id)
    name = p_song.stem.replace("_song.pak", "").replace(".pak", "").lower()
    from ..song.library import load_pak
    from ..song.tracks import decode_full_chart
    from wt_chart import qbkey
    ents = load_pak(p_song)[0]
    BS = "\\"
    k_note = qbkey(f"songs{BS}{name}.note")
    for e in ents:
        if e.fullname == k_note:
            return decode_full_chart(e.data)
    return {}


@router.post("/api/chart/autochart")
def generate_autochart(req):
    """Ejecuta la transcripción completa de las pistas y genera el chart en Experto

    con derivación automática a Hard, Medium, Easy y Beginner, tonos y frases vocales.
    """
    body = req.json() or {}
    song_id = body.get("song_id")
    if not song_id:
        return {"error": "Falta el ID de la canción"}

    folder_or_files = body.get("path") or body.get("stems") or body.get("folder") or req.query.get("path") or ""
    if not folder_or_files:
        return {"error": "Faltan las pistas de audio"}

    stems = AC.discover_stems(folder_or_files)
    if not stems:
        return {"error": "No se encontraron pistas válidas (guitar, bass, drums, vocal) en la ruta indicada"}

    p_song = song_path(song_id)
    song_name = p_song.stem.replace("_song.pak", "").replace(".pak", "").lower()
    if song_name.startswith("a") and len(song_name) > 3:
        song_name = song_name[1:]

    # Cargar fretbars existentes si los hay en el PAK
    fretbars = None
    try:
        from band_loops import wor_note_times
        from wor_pak import dechnk, read_pak
        raw = p_song.read_bytes()
        ents = read_pak(dechnk(raw) if raw[:4] == b"CHNK" else raw)[0]
        for e in ents:
            if "note" in e.name if hasattr(e, "name") else False or e.fullname == AC.qbkey(f"songs\\{song_name}.note"):
                fretbars = wor_note_times(e.data, "fretbar")
                break
    except Exception:  # noqa: BLE001
        pass

    # Ejecutar transcripción con IA ligera y procesamiento espectral
    chart, stats = AC.process_autochart(
        stems_dict=stems,
        song_name=song_name,
        existing_fretbars=fretbars,
        bpm=float(body.get("bpm", 120.0)),
        folder_hint=folder_or_files,
    )

    # Escribir en el PAK de la canción para que sea jugable de inmediato
    apply_to_game = body.get("apply_to_game", True)
    if apply_to_game:
        AC.apply_chart_to_pak(song_id, chart)

    # Exportar archivo .chart estándar de Moonscraper para depuración e inspección directa
    chart_out_path = paths.CACHE / f"{song_name}.chart"
    try:
        proj_dir = paths.PROJECTS / song_name
        if proj_dir.is_dir():
            chart_out_path = proj_dir / f"{song_name}.chart"
        AC.export_to_chart_file(chart, song_name=song_name, out_path=chart_out_path, bpm=stats.get("bpm", 120.0))
    except Exception:  # noqa: BLE001
        pass

    guitar_exp = chart.notes.get(("guitar", "expert"), [])
    drums_exp = chart.notes.get(("drums", "expert"), [])
    bass_exp = chart.notes.get(("bass", "expert"), [])

    return {
        "ok": True,
        "song": song_name,
        "written_to_pak": apply_to_game,
        "chart_file": str(chart_out_path),
        "stats": stats,
        "gems": [n.time for n in guitar_exp],
        "summary": {
            "guitar": {
                "expert": len(guitar_exp),
                "hard": len(chart.notes.get(("guitar", "hard"), [])),
                "medium": len(chart.notes.get(("guitar", "medium"), [])),
                "easy": len(chart.notes.get(("guitar", "easy"), [])),
                "beginner": len(chart.notes.get(("guitar", "beginner"), [])),
            },
            "drums": {
                "expert": len(drums_exp),
                "hard": len(chart.notes.get(("drums", "hard"), [])),
                "medium": len(chart.notes.get(("drums", "medium"), [])),
                "easy": len(chart.notes.get(("drums", "easy"), [])),
                "beginner": len(chart.notes.get(("drums", "beginner"), [])),
            },
            "bass": {
                "expert": len(bass_exp),
                "hard": len(chart.notes.get(("bass", "hard"), [])),
                "medium": len(chart.notes.get(("bass", "medium"), [])),
                "easy": len(chart.notes.get(("bass", "easy"), [])),
                "beginner": len(chart.notes.get(("bass", "beginner"), [])),
            },
            "vocals": {
                "notes": len(chart.vocals),
                "phrases": len(chart.vocal_phrases),
            },
        },
    }
