"""Pistas con tiempo de la cancion.

  .perf   autocutcameras / momentcameras: [tiempo u32, duracion u16, camara u8] (registros de 7 bytes)
  .mid.qb <cancion>_lightshow_notes, _anim_notes, _crowd_notes: pares [tiempo, vel<<24 | nota<<16 | duracion]
  .note   secciones de 8 bytes [tiempo, duracion] (bandmoment), solo lectura
"""
from __future__ import annotations

import struct

from ..core.names import qbkey

K_CAM_NOTE = qbkey("gh5_camera_note")
NOTE_TRACKS = ("lightshow_notes", "anim_notes", "crowd_notes")
_CAM_KEYS = {qbkey("autocutcameras"): "auto", qbkey("momentcameras"): "moment"}


def perf_tracks(perf: bytes) -> dict[str, list]:
    out = {}
    cnt = struct.unpack_from(">I", perf, 8)[0]
    off = 0x1C
    for _ in range(cnt):
        nm, n, typ = struct.unpack_from(">III", perf, off)
        size = 7 if typ == K_CAM_NOTE else 1000
        if size == 7 and nm in _CAM_KEYS:
            out[_CAM_KEYS[nm]] = [list(struct.unpack_from(">IHB", perf, off + 12 + i * 7)) for i in range(n)]
        off += 12 + n * size
    return out


def perf_write(perf: bytes, tracks: dict[str, list]) -> bytes:
    cnt = struct.unpack_from(">I", perf, 8)[0]
    out = bytearray(perf[:0x1C])
    off = 0x1C
    for _ in range(cnt):
        nm, n, typ = struct.unpack_from(">III", perf, off)
        size = 7 if typ == K_CAM_NOTE else 1000
        key = _CAM_KEYS.get(nm)
        if key and key in tracks:
            cuts = sorted(((int(t), max(1, min(int(ln), 0xFFFF)), int(c) & 0xFF) for t, ln, c in tracks[key]),
                          key=lambda c: c[0])
            out += struct.pack(">III", nm, len(cuts), typ) + b"".join(struct.pack(">IHB", *c) for c in cuts)
        else:
            out += perf[off: off + 12 + n * size]
        off += 12 + n * size
    return bytes(out)


def decode_notes(vals: list[int]) -> list[list[int]]:
    return [[vals[i], (vals[i + 1] >> 16) & 0xFF, vals[i + 1] & 0xFFFF, (vals[i + 1] >> 24) & 0xFF]
            for i in range(0, len(vals) - 1, 2)]


def encode_notes(notes: list) -> list[int]:
    out = []
    for t, note, ln, vel in sorted(notes, key=lambda n: int(n[0])):  # estable: respeta el orden de empates
        out += [int(t), ((int(vel) & 0xFF) << 24) | ((int(note) & 0xFF) << 16) | (int(ln) & 0xFFFF)]
    return out


def note_section(note: bytes, section: str) -> list[list[int]]:
    n = struct.unpack_from(">I", note, 8)[0]
    off = 28
    for _ in range(n):
        name, cnt, _typ, size = struct.unpack_from(">IIII", note, off)
        off += 16
        if name == qbkey(section) and size == 8:
            return [list(struct.unpack_from(">II", note, off + i * 8)) for i in range(cnt)]
        off += cnt * size
    return []


_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def midi_to_name(pitch: int) -> str:
    if pitch < 0 or pitch > 127:
        return ""
    octave = (pitch // 12) - 1
    note = _NOTE_NAMES[pitch % 12]
    return f"{note}{octave}"


def decode_full_chart(note_data: bytes) -> dict:
    """Decodifica un archivo .note completo de WoR a estructuras legibles de todas las dificultades e instrumentos."""
    if not note_data or len(note_data) < 28:
        return {}
    magic, song_key, num_sections, note_key = struct.unpack_from(">IIII", note_data, 0)
    if magic != 0x40C001A3:
        return {}

    off = 28
    sections = {}
    for _ in range(num_sections):
        if off + 16 > len(note_data):
            break
        name_key, cnt, type_key, elem_size = struct.unpack_from(">IIII", note_data, off)
        off += 16
        sections[name_key] = (cnt, elem_size, off)
        off += cnt * elem_size

    def unpack_instr(instr: str, diff: str) -> list[dict]:
        k = qbkey(f"{instr}{diff}instrument")
        if k not in sections:
            return []
        cnt, sz, o = sections[k]
        notes = []
        for i in range(cnt):
            pos = o + i * sz
            if sz == 9:  # expert drums
                t, ln, m, acc, _ = struct.unpack_from(">IHBBB", note_data, pos)
            elif sz >= 8:
                t, ln, m, acc = struct.unpack_from(">IHBB", note_data, pos)
            else:
                continue
            notes.append({
                "t": int(t),
                "len": int(ln),
                "mask": int(m),
                "hopo": bool(m & 64),
                "open": bool(m & 32),
                "accent": int(acc),
            })
        return notes

    out = {
        "fretbars": [],
        "guitar": {},
        "bass": {},
        "drums": {},
        "vocals": [],
        "vocal_phrases": [],
        "star_power": {},
    }

    # Fretbars
    k_fret = qbkey("fretbar")
    if k_fret in sections:
        cnt, sz, o = sections[k_fret]
        out["fretbars"] = [int(struct.unpack_from(">I", note_data, o + i * 4)[0]) for i in range(cnt)]

    # Vocals
    k_voc = qbkey("vocals")
    if k_voc in sections:
        cnt, sz, o = sections[k_voc]
        for i in range(cnt):
            t, ln, p = struct.unpack_from(">IHB", note_data, o + i * 7)
            pitch = int(p)
            out["vocals"].append({
                "t": int(t),
                "len": int(ln),
                "p": pitch,
                "name": midi_to_name(pitch),
            })

    # Vocal phrases
    k_phr = qbkey("vocalphrase")
    if k_phr in sections:
        cnt, sz, o = sections[k_phr]
        out["vocal_phrases"] = [int(struct.unpack_from(">I", note_data, o + i * 4)[0]) for i in range(cnt)]

    # Instruments por dificultad
    for instr in ("guitar", "bass", "drums"):
        out["star_power"][instr] = []
        for diff in ("expert", "hard", "medium", "easy", "beginner"):
            out[instr][diff] = unpack_instr(instr, diff)
            # Star power
            k_star = qbkey(f"{instr}{diff}starpower")
            if k_star in sections:
                cnt, sz, o = sections[k_star]
                if not out["star_power"][instr]:
                    for i in range(cnt):
                        st, ln = struct.unpack_from(">IH", note_data, o + i * 6)
                        out["star_power"][instr].append({"t": int(st), "len": int(ln)})

    return out

