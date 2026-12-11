"""Charts de Clone Hero / Rock Band (notes.mid) a un Chart de WoR (.note).

Lee PART GUITAR, PART BASS, PART DRUMS y PART VOCALS (con letras). Usa las dificultades que trae el MIDI hechas a
mano y genera con diff_reduce solo las que falten (muchos customs traen solo Experto). Principiante va vacio, como en
las canciones de WoR (el juego la saca de Facil).

Formato WoR comprobado contra las canciones del juego (BatCountry, Again, BlackRain):
  * bit 6 de una nota de guitarra/bajo = la nota ES HOPO (WoR no los calcula: van ya resueltos en el .note).
  * bateria: bit0 verde (tom de piso), bit1 rojo (caja), bit2 amarillo (charles), bit3 azul (tom),
    bit4 naranja (crash), bit5 bombo.
  * letras: la silaba que continua palabra lleva "=" delante; voz hablada = tono 26; el tramo de una
    nota deslizada ("+" en Rock Band) es una nota de tono 2 entre las dos notas.

Uso:
  python tools/wtde2wor/midi_chart.py <carpeta con notes.mid> --pak <cancion>_song.pak.xen [--musica <dir>]

Sincronia: el MIDI esta hecho contra song.ogg (mas el "delay" del song.ini, que se aplica). Los audios por
instrumento pueden venir de otro master o con otro arranque, asi que se mide el desfase real comparando los golpes
de bateria (o bajo) del audio con las notas, y se mueve el chart si hace falta (--desfase lo fuerza a mano).
"""
from __future__ import annotations

import argparse
import bisect
import configparser
import shutil
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from diff_reduce import reduce_chart  # noqa: E402
from wt_chart import DIFFS, Chart, Note, ajusta_solos, qbkey, solos_de_secciones  # noqa: E402

BS = "\\"
NOTE_MAGIC = b"\x40\xc0\x01\xa3"
DIFF_BASE = {"easy": 60, "medium": 72, "hard": 84, "expert": 96}
STAR_NOTE = 116
TAP_NOTE = 104          # frase de tapping/slider (Clone Hero / Rock Band)
SOLO_NOTE = 103         # seccion de solo (Clone Hero / Rock Band)
EXT_MIN_MS = 100        # una cola que pasa menos que esto de la nota siguiente es la de una nota normal
FILL_NOTES = range(120, 125)
TOM_MARK = {110: 2, 111: 3, 112: 4}          # carril RB (amarillo, azul, verde) que pasa a tom
PHRASE_NOTES = (105, 106)
VOCAL_PITCH = range(36, 85)
TALKY, SLIDE = 26, 2


# --------------------------------------------------------------------------- MIDI


def _vlq(d: bytes, i: int) -> tuple[int, int]:
    v = 0
    while True:
        b = d[i]
        i += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, i


@dataclass
class Track:
    name: str
    notes: list[tuple[int, int, int, int]]    # (tick, duracion, nota, velocidad)
    texts: list[tuple[int, int, str]]          # (tick, tipo meta, texto)


def read_midi(path: Path) -> tuple[int, list[tuple[int, int]], list[tuple[int, int, int]], list[Track]]:
    """(ticks por negra, tempos [(tick, us por negra)], compases [(tick, num, den)], pistas)."""
    d = path.read_bytes()
    if d[:4] != b"MThd":
        raise ValueError(f"{path} no es un MIDI")
    _, ntr, tpq = struct.unpack(">HHH", d[8:14])
    i = 8 + struct.unpack(">I", d[4:8])[0]
    tempos, sigs, tracks = [], [], []
    for _ in range(ntr):
        if d[i:i + 4] != b"MTrk":
            raise ValueError("pista MIDI rota")
        end = i + 8 + struct.unpack(">I", d[i + 4:i + 8])[0]
        j, t, run = i + 8, 0, 0
        name, texts, on, notes = "", [], {}, []
        while j < end:
            dt, j = _vlq(d, j)
            t += dt
            st = d[j]
            if st == 0xFF:
                typ = d[j + 1]
                ln, j = _vlq(d, j + 2)
                data = d[j:j + ln]
                j += ln
                if typ == 0x03 and not name:
                    name = data.decode("latin1")
                elif typ in (0x01, 0x05):
                    texts.append((t, typ, data.decode("utf-8", "replace")))
                elif typ == 0x51:
                    tempos.append((t, int.from_bytes(data, "big")))
                elif typ == 0x58:
                    sigs.append((t, data[0], 2 ** data[1]))
                continue
            if st in (0xF0, 0xF7):
                ln, j = _vlq(d, j + 1)
                j += ln
                continue
            if st & 0x80:
                run = st
                j += 1
            kind = run & 0xF0
            if kind in (0xC0, 0xD0):
                j += 1
                continue
            a, b = d[j], d[j + 1]
            j += 2
            if kind == 0x90 and b > 0:
                if a in on:                       # nota repetida sin apagar: cerrar la anterior
                    t0, v0 = on.pop(a)
                    notes.append((t0, t - t0, a, v0))
                on[a] = (t, b)
            elif kind in (0x80, 0x90) and a in on:
                t0, v0 = on.pop(a)
                notes.append((t0, t - t0, a, v0))
        for a, (t0, v0) in on.items():
            notes.append((t0, 0, a, v0))
        notes.sort()
        tracks.append(Track(name, notes, texts))
        i = end
    tempos.sort()
    if not tempos or tempos[0][0] != 0:
        tempos.insert(0, (0, 500000))
    if not sigs or sigs[0][0] != 0:
        sigs.insert(0, (0, 4, 4))
    return tpq, tempos, sorted(sigs), tracks


class TempoMap:
    def __init__(self, tpq: int, tempos: list[tuple[int, int]]):
        self.tpq = tpq
        self.ticks, self.ms, self.us = [], [], []
        acc = 0.0
        for n, (t, us) in enumerate(tempos):
            if n:
                pt, pus = tempos[n - 1]
                acc += (t - pt) * pus / tpq / 1000.0
            self.ticks.append(t)
            self.ms.append(acc)
            self.us.append(us)

    def __call__(self, tick: int) -> int:
        return round(self.f(tick))

    def f(self, tick: float) -> float:
        k = bisect.bisect_right(self.ticks, tick) - 1
        return self.ms[k] + (tick - self.ticks[k]) * self.us[k] / self.tpq / 1000.0


# --------------------------------------------------------------------------- pistas


def _song_ini(folder: Path) -> dict[str, str]:
    p = folder / "song.ini"
    if not p.exists():
        return {}
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.read_string(p.read_text(encoding="utf-8", errors="replace"))
    sec = next((s for s in cp.sections() if s.lower() == "song"), None)
    return {k.lower(): v.strip() for k, v in cp[sec].items()} if sec else {}


def _ranges(notes, pitch) -> list[tuple[int, int]]:
    return [(t, t + max(ln, 1)) for t, ln, n, _ in notes if n == pitch]


def _inside(ranges: list[tuple[int, int]], tick: int) -> bool:
    return any(a <= tick < b for a, b in ranges)


def _sustain(tm: TempoMap, t: int, ln: int, cut: int) -> int:
    """Duracion en ms (0 si es nota corta: en Rock Band las notas sin cola se escriben de 1/16 o menos)."""
    return 0 if ln <= cut else max(0, tm(t + ln) - tm(t))


def _trim_sustains(notes: list[Note], gap_ms: int = 60) -> None:
    """Corta la cola de cada nota antes de la siguiente que usa uno de sus trastes (o una abierta). Las notas de
    otros trastes dentro de la cola la dejan seguir: es un sostenido solapado (mantener una y rasguear otras), que
    wor_note marca para que el juego no exija soltarla."""
    for i, a in enumerate(notes):
        if not a.length:
            continue
        end = a.time + a.length
        for b in notes[i + 1:]:
            if b.time >= end + gap_ms:
                break
            choca = (a.mask & b.mask & 0x3F) or ((a.mask | b.mask) & 0x20)
            if choca or end - b.time < EXT_MIN_MS:
                end = min(end, b.time - gap_ms)
                break
        a.length = max(0, end - a.time)


def guitar_part(tr: Track, tm: TempoMap, diff: str, hopo_ticks: int, cut: int, opens: bool) -> list[Note]:
    base = DIFF_BASE[diff]
    chords: dict[int, list] = {}
    for t, ln, n, _ in tr.notes:
        lane = n - base
        if 0 <= lane <= 4 or (opens and lane == -1):
            c = chords.setdefault(t, [0, 0])
            c[0] |= 32 if lane == -1 else 1 << lane
            c[1] = max(c[1], ln)
    forced_on = _ranges(tr.notes, base + 5)
    forced_off = _ranges(tr.notes, base + 6)
    taps = _ranges(tr.notes, TAP_NOTE)
    out, prev_t, prev_m = [], None, 0
    for t in sorted(chords):
        m, ln = chords[t]
        single = bin(m & 0x3F).count("1") == 1
        hopo = (prev_t is not None and t - prev_t <= hopo_ticks and single and (m & prev_m) != m)
        if _inside(forced_on, t) or _inside(taps, t):
            hopo = prev_t is not None
        if _inside(forced_off, t):
            hopo = False
        out.append(Note(tm(t), _sustain(tm, t, ln, cut), m | (0x40 if hopo else 0), 0x1F))
        prev_t, prev_m = t, m
    _trim_sustains(out)
    return out


def drum_part(tr: Track, tm: TempoMap, diff: str, pro: bool) -> list[Note]:
    base = DIFF_BASE[diff]
    toms = {lane: _ranges(tr.notes, n) for n, lane in TOM_MARK.items()}
    hits: dict[int, int] = {}
    for t, _, n, _ in tr.notes:
        lane = n - base
        if not 0 <= lane <= 4:
            continue
        m = hits.get(t, 0)
        if lane == 0:
            m |= 32                                               # bombo
        elif lane == 1:
            m |= 2                                                # caja
        else:
            tom = _inside(toms[lane], t) if pro else lane == 3    # sin pro: azul = tom, amarillo/verde = platos
            if lane == 2:
                m |= 8 if tom else 4                              # tom alto -> azul, charles -> amarillo
            elif lane == 3:
                m |= (1 if m & 8 else 8) if tom else 16           # tom medio -> azul (verde si ya hay), ride -> naranja
            else:
                m |= 1 if tom else (4 if m & 16 else 16)          # tom de piso -> verde, crash -> naranja
        hits[t] = m
    return [Note(tm(t), 0, m, 0) for t, m in sorted(hits.items())]


def phrases(tr: Track, tm: TempoMap, pitch: int) -> list[tuple[int, int]]:
    return [(tm(a), tm(b) - tm(a)) for a, b in _ranges(tr.notes, pitch)]


def drum_fills(tr: Track, tm: TempoMap, coda: int | None) -> list[tuple[int, int]]:
    seen, out = set(), []
    for t, ln, n, _ in tr.notes:
        if n in FILL_NOTES and t not in seen and (coda is None or t < coda):
            seen.add(t)
            out.append((tm(t), tm(t + ln)))
    return out


def _lyric(text: str) -> tuple[str, bool, bool]:
    """(texto limpio, une con la siguiente, hablada)."""
    talky = text.endswith(("#", "^"))
    text = text.rstrip("#^$*%/")
    join = text.endswith("-")
    if join:
        text = text[:-1]
    return text.replace("=", "-").strip(), join, talky


def vocal_part(tr: Track, tm: TempoMap, ch: Chart) -> None:
    lyr = {t: s for t, typ, s in tr.texts if not s.startswith("[")}
    joined = False
    prev = None                                        # ultima nota de voz [tiempo, duracion, tono]
    for t, ln, n, _ in tr.notes:
        if n not in VOCAL_PITCH:
            continue
        t0, dur = tm(t), max(1, tm(t + ln) - tm(t))
        text = lyr.get(t, "")
        if text.strip() == "+":                        # deslizamiento: tramo de tono 2 hasta la nota nueva
            if prev is not None:
                gap = t0 - (prev[0] + prev[1])
                if gap < 40:
                    cut = min(48, prev[1] // 3)
                    prev[1] -= cut
                    gap += cut
                if gap > 0:
                    ch.vocals.append((prev[0] + prev[1], gap, SLIDE))
            prev = [t0, dur, n]
            ch.vocals.append(prev)
            continue
        word, join, talky = _lyric(text)
        prev = [t0, dur, TALKY if talky else n]
        ch.vocals.append(prev)
        if word:
            ch.lyrics.append((t0, ("=" if joined else "") + word))
        joined = join
    ch.vocals = [tuple(v) for v in ch.vocals]
    starts = sorted({a for a, _ in phrases(tr, tm, 105)} | {a for a, _ in phrases(tr, tm, 106)})
    ch.vocal_phrases = [0] + [s for s in starts if s > 0]


def fretbars(tm: TempoMap, sigs, end_tick: int) -> tuple[list[int], list[tuple[int, int, int]]]:
    bars, ts = [], []
    for k, (t, num, den) in enumerate(sigs):
        stop = sigs[k + 1][0] if k + 1 < len(sigs) else end_tick
        step = tm.tpq * 4 // den
        ts.append((tm(t), num, den))
        tick = t
        while tick < stop:
            bars.append(tm(tick))
            tick += step
    return bars, ts


def _expert_count(tr: Track | None) -> int:
    return len({t for t, _, n, _ in tr.notes if 96 <= n <= 100}) if tr else 0


def load_midi_chart(folder: Path, name: str, guitar_from: str = "auto") -> tuple[Chart, dict]:
    """Chart de WoR desde notes.mid; el informe dice que dificultades venian hechas y cuales se generaron.

    guitar_from: "guitar", "keys" o "auto" (teclado si la guitarra casi no toca: en el pop el instrumento que
    lleva la cancion suele ser el teclado/sintetizador, que en los stems sale como "Other")."""
    ini = _song_ini(folder)
    tpq, tempos, sigs, tracks = read_midi(folder / "notes.mid")
    tm = TempoMap(tpq, tempos)
    by = {t.name.upper(): t for t in tracks}
    ch = Chart(name=name.lower())
    report = {"hechas": {}, "generadas": {}}

    events = by.get("EVENTS")
    coda = next((t for t, _, s in events.texts if s.strip("[] ").lower() == "coda"), None) if events else None
    end_tick = next((t for t, _, s in events.texts if s.strip("[] ").lower() == "end"), None) if events else None
    last = max((t + ln for tr in tracks for t, ln, _, _ in tr.notes), default=0)
    end_tick = end_tick or last + tpq * 4
    ch.fretbars, ch.timesig = fretbars(tm, sigs, end_tick + tpq)

    hopo_ticks = int(ini.get("hopo_frequency") or 0) or round(tpq * 65 / 192)
    if ini.get("eighthnote_hopo", "").lower() in ("1", "true"):
        hopo_ticks = tpq // 2 + 1
    cut = int(ini.get("sustain_cutoff_threshold") or 0) or tpq // 3
    pro = ini.get("pro_drums", "").lower() in ("1", "true") or any(
        n in TOM_MARK for t in tracks if t.name.upper() == "PART DRUMS" for _, _, n, _ in t.notes)

    if guitar_from == "auto":
        g, kk = _expert_count(by.get("PART GUITAR")), _expert_count(by.get("PART KEYS"))
        guitar_from = "keys" if kk > 2 * g and g < 300 else "guitar"
    report["guitarra_desde"] = guitar_from
    parts = {"guitar": "PART KEYS" if guitar_from == "keys" else "PART GUITAR", "bass": "PART BASS",
             "drums": "PART DRUMS"}
    for instr, track_name in parts.items():
        tr = by.get(track_name)
        if tr is None:
            continue
        opens = any("ENHANCED_OPENS" in s for _, _, s in tr.texts)
        stars = phrases(tr, tm, STAR_NOTE)
        taps = phrases(tr, tm, TAP_NOTE) if instr != "drums" else []
        for diff in DIFFS:
            ch.notes[(instr, diff)] = []
            ch.star[(instr, diff)] = []
        made = []
        for diff in DIFF_BASE:
            notes = drum_part(tr, tm, diff, pro) if instr == "drums" else \
                guitar_part(tr, tm, diff, hopo_ticks, cut, opens)
            if notes:
                ch.notes[(instr, diff)] = notes
                made.append(diff)
        report["hechas"][instr] = made
        if instr == "drums":
            fills = drum_fills(tr, tm, coda)
            for diff in DIFFS[1:]:
                ch.drumfill[diff] = list(fills)
        if "expert" in made:
            gen = reduce_chart(ch, instr, [d for d in DIFF_BASE if d not in made])
            report["generadas"][instr] = gen
        for diff in DIFF_BASE:
            ns = ch.notes[(instr, diff)]
            ch.star[(instr, diff)] = [(t, ln) for t, ln in stars if any(t <= n.time <= t + ln for n in ns)]
            ch.tapping[(instr, diff)] = [(t, ln) for t, ln in taps if any(t <= n.time < t + ln for n in ns)]
        if taps:
            report.setdefault("tapping", {})[instr] = len(taps)
        ch.solos[instr] = [(t, t + ln) for t, ln in phrases(tr, tm, SOLO_NOTE)]

    # sin nota 103: las secciones de EVENTS que se llaman solo ([section guitar_solo_1], [prc_solo_a]...)
    secs = []
    for t, _, txt in (events.texts if events else []):
        x = txt.strip("[] ")
        for pre in ("section ", "prc_"):
            if x.lower().startswith(pre):
                secs.append((tm(t), x[len(pre):].replace("_", " ")))
    ajusta_solos(ch)
    solos_de_secciones(ch, secs)
    if any(ch.solos.values()):
        report["solos"] = {k: len(v) for k, v in ch.solos.items() if v}

    min_lengths(ch)
    voc = by.get("PART VOCALS")
    if voc is not None:
        vocal_part(voc, tm, ch)
    report["letras"] = len(ch.lyrics)
    report["notas_voz"] = len(ch.vocals)
    report["duracion_ms"] = tm(end_tick)
    delay = int(float(ini.get("delay") or 0))
    if delay:
        shift_chart(ch, delay)
    report["delay_ini"] = delay
    return ch, report


def min_lengths(ch: Chart) -> None:
    """Las notas sin cola no pueden durar 0: con duracion 0 el juego las cuenta pero NO las dibuja (se toca a
    ciegas). Las canciones de WoR les dan 1/16 de compas (Again: 96 ms a 384 ms el pulso; customs de GHWT:DE
    50-72 ms), sin pisar la nota siguiente."""
    from diff_reduce import Grid
    grid = Grid(ch.fretbars, ch.timesig)
    for ns in ch.notes.values():
        for i, n in enumerate(ns):
            if n.length:
                continue
            want = max(1, round(grid.beat_ms(n.time) / 4))
            if i + 1 < len(ns):
                want = min(want, max(1, ns[i + 1].time - n.time - 1))
            n.length = want


def shift_chart(ch: Chart, ms: int) -> None:
    """Mueve todo el chart ms milisegundos (positivo = mas tarde). Lo que quedaria antes de 0 se descarta."""
    def mv(t):
        return t + ms
    for key, ns in ch.notes.items():
        ch.notes[key] = [Note(mv(n.time), n.length, n.mask, n.accent) for n in ns if mv(n.time) >= 0]
    for key, st in ch.star.items():
        ch.star[key] = [(mv(t), ln) for t, ln in st if mv(t) >= 0]
    for key, tp in ch.tapping.items():
        ch.tapping[key] = [(mv(t), ln) for t, ln in tp if mv(t) >= 0]
    for key, fl in ch.drumfill.items():
        ch.drumfill[key] = [(mv(a), mv(b)) for a, b in fl if mv(a) >= 0]
    for key, sl in ch.solos.items():
        ch.solos[key] = [(mv(a), mv(b)) for a, b in sl if mv(a) >= 0]
    ch.fretbars = [mv(t) for t in ch.fretbars if mv(t) >= 0]
    ch.timesig = [(max(0, mv(t)), a, b) for t, a, b in ch.timesig]
    ch.vocals = [(mv(t), ln, p) for t, ln, p in ch.vocals if mv(t) >= 0]
    ch.lyrics = [(mv(t), x) for t, x in ch.lyrics if mv(t) >= 0]
    ch.vocal_phrases = [0] + [mv(t) for t in ch.vocal_phrases if mv(t) > 0]


# --------------------------------------------------------------------------- sincronia con el audio

STEM_RE = {
    "guitar": r"guitar|gtr|lead|other|keys|synth|piano",
    "bass": r"bass|rhythm",
    "drums": r"drum",
    "vocal": r"vocal|voice|vox",
}
AUDIO_EXT = (".mp3",)


def find_stems(folder: Path) -> dict[str, Path]:
    """{rol: archivo} de los audios por instrumento (Moises: 'song-Drums-A major-107bpm-431hz.mp3'; Clone Hero:
    'drums.mp3'). 'Other' es la guitarra. La guitarra se busca la ultima para no quedarse con otro stem."""
    import re
    files = sorted(f for f in folder.iterdir() if f.suffix.lower() in AUDIO_EXT)
    out: dict[str, Path] = {}
    for role in ("drums", "bass", "vocal", "guitar"):
        for f in files:
            if f not in out.values() and re.search(STEM_RE[role], f.stem, re.I):
                out[role] = f
                break
    return out


def audio_offset(stems: dict[str, Path], ch: Chart, search_ms: int = 6000) -> tuple[int | None, dict]:
    """ms que hay que sumar al chart para que cuadre con el audio, y lo medido por instrumento.

    Se mide por separado bateria y bajo (notas de Experto contra los ataques de su audio). Solo se da por bueno si
    los dos coinciden (+-20 ms): con un solo instrumento, la musica ritmica puede dar un pico falso a uno o
    varios pulsos de distancia. None = no se pudo asegurar."""
    got = {r: _instrument_offset(stems[r], ch, r, search_ms) for r in ("drums", "bass")
           if r in stems and ch.notes.get((r, "expert"))}
    vals = [o for o, conf in got.values() if conf >= 2]
    if len(vals) == 2 and abs(vals[0] - vals[1]) <= 20:
        return round(sum(vals) / 2), got
    return None, got


def _instrument_offset(path: Path, ch: Chart, role: str, search_ms: int) -> tuple[int, float]:
    """(desfase en ms, confianza = lo afilado del pico frente a desplazar 30-60 ms)."""
    import miniaudio
    import numpy as np
    sr, hop = 22050, 64
    stems = {role: path}
    a = miniaudio.decode_file(str(stems[role]), output_format=miniaudio.SampleFormat.FLOAT32, nchannels=1,
                              sample_rate=sr)
    x = np.frombuffer(a.samples, dtype=np.float32)
    n = (len(x) - 1024) // hop
    frames = np.lib.stride_tricks.as_strided(x, (n, 1024), (x.strides[0] * hop, x.strides[0])) * np.hanning(1024)
    spec = np.log1p(np.abs(np.fft.rfft(frames, axis=1)) * 10)
    flux = np.concatenate([[0.0], np.maximum(np.diff(spec, axis=0), 0).sum(1)])
    flux = (flux - np.median(flux)) / (flux.std() + 1e-9)
    peak = np.maximum(np.maximum(flux, np.roll(flux, 1)), np.roll(flux, -1))
    sel = [nn.time for nn in ch.notes[(role, "expert")] if role != "drums" or nn.mask & 34]
    idx = ((np.array(sel) / 1000 * sr - 512) / hop).astype(int)
    span = int(search_ms / 1000 * sr / hop)
    shifts = np.arange(-span, span + 1)
    score = np.full(len(shifts), -1e9)
    for k, sh in enumerate(shifts):
        j = idx + sh
        j = j[(j >= 0) & (j < len(peak))]
        if len(j) > 0.8 * len(idx):
            score[k] = peak[j].mean()
    best = int(np.argmax(score))
    dist = np.abs(shifts - shifts[best]) * hop / sr * 1000
    side = score[(dist >= 30) & (dist <= 60) & (score > -1e9)]
    conf = float(score[best] / max(1e-3, side.mean())) if len(side) else 0.0
    return round(shifts[best] * hop / sr * 1000), conf


# --------------------------------------------------------------------------- escribir en el mod


def write_note_into_pak(pak_path: Path, chart: Chart, backup_dir: Path) -> Path:
    from wor_note import chart_to_note, pon_solos
    from wor_pak import chnk, dechnk, read_pak, write_pak

    raw = pak_path.read_bytes()
    chunked = raw[:4] == b"CHNK"
    ents, last, first = read_pak(dechnk(raw) if chunked else raw)
    notes = [e for e in ents if e.data[:4] == NOTE_MAGIC]
    if len(notes) != 1:
        raise SystemExit(f"{pak_path.name}: se esperaba un .note, hay {len(notes)}")
    song_key = struct.unpack_from(">I", notes[0].data, 4)[0]
    if song_key != qbkey(chart.name):
        raise SystemExit(f"{pak_path.name}: el .note es de otra cancion (nombre interno distinto de '{chart.name}')")
    notes[0].data = chart_to_note(chart)
    pon_solos(ents, chart.name, chart)
    backup_dir.mkdir(parents=True, exist_ok=True)
    bk = backup_dir / (pak_path.name + ".antes_midi")
    if not bk.exists():
        shutil.copy2(pak_path, bk)
    out = write_pak(ents, header_area=first, last=last)
    pak_path.write_bytes(chnk(out) if chunked else out)
    return bk


def copy_stems(stems: dict[str, Path], music_dir: Path, song: str, backup_dir: Path) -> list[str]:
    """Pone los audios por instrumento en data/music del mod (<cancion>_<rol>.mp3), con copia de los que habia."""
    done = []
    music_dir.mkdir(parents=True, exist_ok=True)
    for role, src in stems.items():
        dst = music_dir / f"{song}_{role}.mp3"
        if dst.exists():
            bk = backup_dir / (dst.name + ".antes_midi")
            if not bk.exists():
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, bk)
        shutil.copy2(src, dst)
        done.append(f"{src.name} -> {dst.name}")
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta", type=Path, help="carpeta de la cancion de Clone Hero (notes.mid, song.ini)")
    ap.add_argument("--pak", type=Path, required=True, help="<cancion>_song.pak.xen del mod a actualizar")
    ap.add_argument("--nombre", help="nombre interno de la cancion (por defecto, el del pak)")
    ap.add_argument("--musica", type=Path, help="carpeta data/music del mod: copia ahi los MP3 por instrumento")
    ap.add_argument("--respaldo", type=Path, help="carpeta de copias de seguridad (por defecto, junto al mod)")
    ap.add_argument("--guitarra", choices=("auto", "guitar", "keys"), default="auto",
                    help="pista del MIDI para la guitarra (auto: teclado si la guitarra casi no toca)")
    ap.add_argument("--desfase", type=int, help="ms a sumar al chart (por defecto se mide contra el audio)")
    ap.add_argument("--seco", action="store_true", help="solo informar, sin escribir nada")
    a = ap.parse_args(argv)
    name = a.nombre or a.pak.name[: -len("_song.pak.xen")]
    ch, rep = load_midi_chart(a.carpeta, name, a.guitarra)
    print(f"{name}: {rep['duracion_ms'] / 1000:.1f} s, {len(ch.fretbars)} pulsos, "
          f"{rep['notas_voz']} notas de voz, {rep['letras']} silabas de letra, guitarra desde {rep['guitarra_desde']}"
          + (f", delay del song.ini {rep['delay_ini']} ms" if rep["delay_ini"] else ""))
    stems = find_stems(a.carpeta)
    print("  audios:", {r: f.name for r, f in stems.items()} or "ninguno")
    if a.desfase is not None:
        off = a.desfase
    elif stems:
        off, got = audio_offset(stems, ch)
        print("  sincronia medida contra el audio:",
              ", ".join(f"{r} {o:+d} ms (confianza {c:.1f})" for r, (o, c) in got.items()) or "sin bateria ni bajo")
        if off is None:
            print("  [!] bateria y bajo no coinciden: el chart NO se mueve; revisa el audio o usa --desfase")
            off = 0
        elif abs(off) < 15:
            off = 0
    else:
        off = 0
    if off:
        shift_chart(ch, off)
        print(f"  chart movido {off:+d} ms para cuadrar con el audio")
    for instr in ("guitar", "bass", "drums"):
        counts = " ".join(f"{d}={len(ch.notes.get((instr, d), []))}" for d in DIFFS[1:])
        print(f"  {instr:6} hechas a mano {rep['hechas'].get(instr, [])}, generadas {rep['generadas'].get(instr, [])}: {counts}")
    if a.seco:
        return 0
    # fuera de mods/ (el gestor de mods cargaria cualquier carpeta de ahi como un mod)
    backup = a.respaldo or Path(__file__).resolve().parents[5] / "re-wor" / "user_backups" / "midi" / name
    bk = write_note_into_pak(a.pak, ch, backup)
    print(f"  .note escrito en {a.pak} (copia: {bk})")
    if a.musica:
        print("  audio:", copy_stems(stems, a.musica, name, backup) or "nada que copiar")
        # lo que suena en el juego: FSB con MP3 (los .mp3 sueltos solo los usa DE Studio)
        print("  audio del juego:", [p.name for p in build_fsb(stems, name, a.musica, a.carpeta)])
        print("  curva de volumen:", update_rms(a.pak, name, a.musica))
    return 0


def update_rms(pak_path: Path, name: str, music: Path) -> str:
    """Rehace songs/<name>_rms.qd del pak con el audio de la cancion. El juego busca dentro la clave
    <name>_RMS_MAP: si se queda la de la plantilla, GetRMSData lee un puntero basura y el juego crashea al
    empezar la cancion."""
    from audio_rms import build_qd, rms_curve
    from fsb_crypto import load_key_table, wor_decrypt
    from wor_pak import chnk, dechnk, read_pak, write_pak
    root = Path(__file__).resolve().parents[5]
    table = load_key_table(str(root / "re-wor" / "mods" / "_cache" / "wor_fsb_keys.bin"))
    fsbs = [wor_decrypt((music / f"{name}_{k}.fsb.xen").read_bytes(), table)[0] for k in ("1", "2", "3")]
    vals = rms_curve(fsbs)
    raw = pak_path.read_bytes()
    chunked = raw[:4] == b"CHNK"
    ents, last, first = read_pak(dechnk(raw) if chunked else raw)
    k_rms = qbkey(f"songs{BS}{name}_rms.qd")
    e = next((x for x in ents if x.fullname == k_rms), None)
    if e is None:
        return f"el pak no tiene songs\\{name}_rms.qd"
    e.data = build_qd(name, vals)
    out = write_pak(ents, header_area=first, last=last)
    pak_path.write_bytes(chnk(out) if chunked else out)
    return f"{len(vals)} valores ({len(vals) / 20:.0f} s)"


def build_fsb(stems: dict[str, Path], name: str, music: Path, folder: Path) -> list[Path]:
    from build_customs import TEMPLATE
    from fsb_crypto import load_key_table, wor_decrypt
    from stems_fsb import build_song_audio
    root = Path(__file__).resolve().parents[5]
    table = load_key_table(str(root / "re-wor" / "mods" / "_cache" / "wor_fsb_keys.bin"))
    van = root / "re-wor" / "assets" / "data" / "music"
    trailers = {k: wor_decrypt((van / f"{TEMPLATE}_{k}.fsb.xen").read_bytes(), table)[1]
                for k in ("1", "2", "3", "preview")}
    ini = _song_ini(folder)
    start = int(float(ini.get("preview_start_time") or 30000))
    end = int(float(ini.get("preview_end_time") or 0)) or start + 30000
    return build_song_audio(stems, name, music, table, trailers, (start, end))


if __name__ == "__main__":
    raise SystemExit(main())
