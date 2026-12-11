"""Dificultades Dificil, Medio y Facil a partir de Experto, como las reduce un charter.

No recorta por milisegundos: cada nota se coloca en la rejilla del compas (pulsos de fretbar) y se puntua por su
peso ritmico (tiempo fuerte del compas > pulso > corchea > semicorchea), por empezar frase tras un silencio, por
tener cola y por ser acorde. Luego, por orden de importancia, se aceptan las notas que no chocan con otra ya
aceptada dentro del espacio minimo de esa dificultad (en pulsos, y algo mas abierto en tempos lentos).

Trastes: la melodia se reparte por frases (cortadas en los silencios) y se mueve al rango de la dificultad
conservando la forma: si la frase cabe, se desplaza entera; si no, se comprime por orden de altura, y donde Experto
cambia de traste la reduccion tambien cambia en la misma direccion. Acordes de dos notas como mucho; Facil sin
acordes ni HOPO. Bateria: menos extremidades a la vez (2 en Medio, 1 en Facil) y bombo solo en los pulsos.

Los parametros se calibraron contra las reducciones hechas a mano de 42 canciones de WoR y de un chart de Rock Band
(python diff_reduce.py <canciones>_song.pak.xen ... compara lo generado con lo hecho a mano).
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass

from wt_chart import Note

# espacio minimo entre notas, en pulsos: (normal, tempo lento >= SLOW_MS por pulso, tempo rapido <= FAST_MS)
SLOW_MS, FAST_MS = 450, 330
# tramo (en pulsos) en el que se mide la densidad, y escalones del espacio minimo para bajarla
WINDOW = 16
STEPS = (1.0, 1.5, 2.0, 3.0, 4.0)


@dataclass(frozen=True)
class Level:
    gap: tuple[float, float, float]
    lanes: int
    chord: int
    hopo: bool
    limbs: int = 3           # bateria: extremidades a la vez
    kick_on_beat: bool = False
    cap: float = 1.0         # maximo de notas respecto a Experto en cada tramo de WINDOW pulsos


GUITAR = {
    "hard": Level((0.5, 0.25, 0.5), 5, 2, True),
    "medium": Level((0.5, 0.5, 1.0), 4, 2, True, cap=0.75),
    "easy": Level((1.0, 0.5, 1.0), 3, 1, False, cap=0.55),
}
DRUMS = {
    "hard": Level((0.25, 0.25, 0.5), 5, 3, False, limbs=3),
    "medium": Level((1.0, 0.5, 1.0), 5, 2, False, limbs=2, kick_on_beat=True, cap=0.75),
    "easy": Level((1.0, 0.5, 1.0), 5, 1, False, limbs=1, kick_on_beat=True, cap=0.55),
}
# el bajo de Medio no lleva tope: en WoR y en Rock Band queda casi como Dificil
BASS_MEDIUM = Level((0.5, 0.5, 1.0), 4, 2, True)
# prioridad de los pads al quitar extremidades: crash, caja, tom de piso, tom, charles
PAD_ORDER = (16, 2, 1, 8, 4)


class Grid:
    """Posicion en pulsos (fraccionaria) de un tiempo en ms, a partir de los fretbars."""

    def __init__(self, fretbars: list[int], timesig: list[tuple[int, int, int]]):
        self.fb = fretbars if len(fretbars) > 1 else [0, 500]
        self.sig = sorted(timesig) or [(0, 4, 4)]

    def beat(self, t: float) -> float:
        fb = self.fb
        k = min(max(bisect.bisect_right(fb, t) - 1, 0), len(fb) - 2)
        return k + (t - fb[k]) / max(1, fb[k + 1] - fb[k])

    def beat_ms(self, t: float) -> float:
        fb = self.fb
        k = min(max(bisect.bisect_right(fb, t) - 1, 0), len(fb) - 2)
        return fb[k + 1] - fb[k]

    def strength(self, t: float) -> float:
        b = self.beat(t)
        frac = b - int(b)
        near = lambda x: abs(frac - x) < 0.07
        if near(0) or near(1):
            k = bisect.bisect_right([s[0] for s in self.sig], t) - 1
            num = self.sig[max(k, 0)][1] or 4
            start = self.beat(self.sig[max(k, 0)][0])
            idx = round(b - start)
            if idx % num == 0:
                return 4.0
            return 3.0 if num % 2 == 0 and idx % num == num // 2 else 2.6
        if near(0.5):
            return 2.0
        if near(1 / 3) or near(2 / 3):
            return 1.3
        if near(0.25) or near(0.75):
            return 1.0
        return 0.3


def _gap_beats(level: Level, beat_ms: float) -> float:
    normal, slow, fast = level.gap
    return slow if beat_ms >= SLOW_MS else fast if beat_ms <= FAST_MS else normal


def _greedy(beats: list[float], gaps: list[float], order: list[int]) -> list[int]:
    kept: list[float] = []      # posiciones en pulsos, ordenadas
    keep = []
    for i in order:
        b = beats[i]
        k = bisect.bisect_left(kept, b)
        if k > 0 and b - kept[k - 1] < gaps[i]:
            continue
        if k < len(kept) and kept[k] - b < gaps[i]:
            continue
        kept.insert(k, b)
        keep.append(i)
    return keep


def _select(times: list[int], score: list[float], grid: Grid, level: Level) -> list[int]:
    """Indices de las notas que se quedan: de mas a menos importante, sin chocar dentro del espacio minimo. En
    cada tramo de WINDOW pulsos el espacio crece por escalones hasta no pasar de level.cap de las notas de
    Experto (un estribillo de semicorcheas se aclara mas que una estrofa tranquila)."""
    beats = [grid.beat(t) for t in times]
    base = [_gap_beats(level, grid.beat_ms(t)) for t in times]
    order = sorted(range(len(times)), key=lambda i: (-score[i], times[i]))
    windows: dict[int, list[int]] = {}
    for i in order:
        windows.setdefault(int(beats[i] // WINDOW), []).append(i)
    keep = []
    for idx in windows.values():
        for step in STEPS:
            got = _greedy(beats, [base[i] * step - 0.02 for i in range(len(times))], idx)
            if len(got) <= level.cap * len(idx) + 0.5:
                break
        keep += got
    return sorted(keep)


def _score(notes: list[Note], grid: Grid, chordy) -> list[float]:
    out = []
    for i, n in enumerate(notes):
        s = grid.strength(n.time)
        rest = grid.beat(n.time) - grid.beat(notes[i - 1].time) if i else 99
        if rest >= 1.0:
            s += 1.5                    # empieza frase o vuelve tras un silencio
        if n.length:
            s += 1.0
        s += 0.4 * (chordy(n.mask) - 1)
        out.append(s)
    return out


def _lanes(mask: int) -> list[int]:
    return [i for i in range(5) if mask & (1 << i)]


def _segments(notes: list[Note], grid: Grid, rest: float = 1.5) -> list[list[int]]:
    segs, cur = [], []
    for i, n in enumerate(notes):
        if cur and grid.beat(n.time) - grid.beat(notes[cur[-1]].time + notes[cur[-1]].length) >= rest:
            segs.append(cur)
            cur = []
        cur.append(i)
    if cur:
        segs.append(cur)
    return segs


def _fit_lanes(notes: list[Note], grid: Grid, lanes: int) -> dict[int, int]:
    """Traste destino de cada traste de Experto, por frase, conservando la forma de la melodia."""
    mapping: dict[int, dict[int, int]] = {}
    for seg in _segments(notes, grid):
        used = sorted({l for i in seg for l in _lanes(notes[i].mask)})
        if not used:
            continue
        if used[-1] - used[0] < lanes:
            shift = max(0, used[-1] - (lanes - 1))
            m = {l: l - shift for l in used}
        else:
            span = len(used) - 1
            m = {l: round(r * (lanes - 1) / span) for r, l in enumerate(used)} if span else {used[0]: 0}
        for i in seg:
            mapping[i] = m
    return mapping


def reduce_guitar(notes: list[Note], grid: Grid, level: Level, is_bass: bool = False) -> list[Note]:
    if not notes:
        return []
    size = lambda m: max(1, len(_lanes(m)))
    keep = _select([n.time for n in notes], _score(notes, grid, size), grid, level)
    kept = [notes[i] for i in keep]
    maps = _fit_lanes(kept, grid, level.lanes)
    out: list[Note] = []
    prev_src = prev_dst = None
    for j, n in enumerate(kept):
        src = _lanes(n.mask)
        if not src:                                       # nota al aire (bajo): se queda si cabe
            mask = 32 if level.lanes >= 4 else 1
        else:
            dst = sorted({maps[j][l] for l in src})
            if level.chord == 1 or len(dst) == 1:
                dst = [dst[0]]
            else:
                dst = dst[:2]                             # las dos mas graves (forma de power chord)
            if prev_src is not None and len(dst) == 1 and len(src) == 1:
                # misma direccion que Experto: si alli sube/baja y aqui se queda igual, se mueve un traste
                d = (src[0] > prev_src) - (src[0] < prev_src)
                if d and dst[0] == prev_dst:
                    dst = [min(level.lanes - 1, max(0, dst[0] + d))]
                elif not d:
                    dst = [prev_dst]
            mask = sum(1 << l for l in dst)
            prev_src, prev_dst = src[0], dst[0]
        hopo = False
        if level.hopo and n.mask & 0x40 and out:
            idx = keep[j]
            hopo = keep[j - 1] == idx - 1 and (out[-1].mask & 0x3F) != mask and len(_lanes(mask)) == 1
        out.append(Note(n.time, n.length, mask | (0x40 if hopo else 0), n.accent))
    for a, b in zip(out, out[1:]):
        if a.length and a.time + a.length > b.time - 60:
            a.length = max(0, b.time - 60 - a.time)
    return out


def _limit_pads(mask: int, limbs: int, kick_ok: bool) -> int:
    kick = mask & 32 if kick_ok else 0
    hands = [p for p in PAD_ORDER if mask & p]
    room = limbs - (1 if kick else 0)
    if room <= 0 and hands:                 # una sola extremidad: la mano gana al bombo
        kick, room = 0, limbs
    hands = hands[:min(2, room)]
    out = kick | sum(hands)
    return out or (mask & 32)


def reduce_drums(notes: list[Note], grid: Grid, level: Level) -> list[Note]:
    if not notes:
        return []
    hands = lambda m: len([p for p in PAD_ORDER if m & p]) + (0.5 if m & 32 else 0)
    keep = _select([n.time for n in notes], _score(notes, grid, hands), grid, level)
    out = []
    for i in keep:
        n = notes[i]
        kick_ok = not level.kick_on_beat or grid.strength(n.time) >= 2.6 or not (n.mask & 0x1F)
        m = _limit_pads(n.mask & 0x3F, level.limbs, kick_ok)
        if m:
            out.append(Note(n.time, 0, m, 0))
    return out


def reduce_chart(ch, instr: str, diffs: list[str]) -> list[str]:
    """Rellena ch.notes[(instr, d)] para cada d de diffs a partir de Experto. Devuelve las que genero."""
    expert = ch.notes.get((instr, "expert"), [])
    if not expert:
        return []
    grid = Grid(ch.fretbars, ch.timesig)
    made = []
    for d in diffs:
        if instr == "drums":
            ch.notes[(instr, d)] = reduce_drums(expert, grid, DRUMS[d])
        else:
            lv = GUITAR[d]
            if instr == "bass" and d == "medium":
                lv = BASS_MEDIUM
            ch.notes[(instr, d)] = reduce_guitar(expert, grid, lv, instr == "bass")
        made.append(d)
    return made


# --------------------------------------------------------------------------- evaluacion


def read_note(data: bytes):
    """(fretbars, timesig, {(instr, diff): [Note]}) de un .note de WoR."""
    import struct
    from wt_chart import qbkey
    n = struct.unpack_from(">I", data, 8)[0]
    off, sec = 28, {}
    for _ in range(n):
        k, cnt, _, size = struct.unpack_from(">IIII", data, off)
        sec[k] = (cnt, size, off + 16)
        off += 16 + cnt * size
    get = lambda name: sec.get(qbkey(name), (0, 0, 0))
    cnt, size, o = get("fretbar")
    fb = [struct.unpack_from(">I", data, o + 4 * i)[0] for i in range(cnt)]
    cnt, size, o = get("timesig")
    ts = [struct.unpack_from(">IBB", data, o + 6 * i) for i in range(cnt)]
    notes = {}
    for instr in ("guitar", "bass", "drums"):
        for d in ("easy", "medium", "hard", "expert"):
            cnt, size, o = get(f"{instr}{d}instrument")
            notes[(instr, d)] = [Note(*struct.unpack_from(">IHBB", data, o + size * i)) for i in range(cnt)]
    return fb, ts, notes


def compare(gen: list[Note], ref: list[Note], tol: int = 30) -> dict:
    rt = [n.time for n in ref]
    match, used = [], set()
    for g in gen:
        k = bisect.bisect_left(rt, g.time - tol)
        while k < len(rt) and rt[k] <= g.time + tol:
            if k not in used:
                used.add(k)
                match.append((g, ref[k]))
                break
            k += 1
    p = len(match) / max(1, len(gen))
    r = len(match) / max(1, len(ref))
    same = sum((a.mask & 0x3F) == (b.mask & 0x3F) for a, b in match) / max(1, len(match))
    sgn = lambda x: (x > 0) - (x < 0)
    low = lambda m: min(_lanes(m) or [5])
    dirs = [sgn(low(a2.mask) - low(a1.mask)) == sgn(low(b2.mask) - low(b1.mask))
            for (a1, b1), (a2, b2) in zip(match, match[1:])]
    return {"n": len(gen), "ref": len(ref), "f1": 2 * p * r / max(1e-9, p + r), "traste": same,
            "forma": sum(dirs) / max(1, len(dirs))}


if __name__ == "__main__":
    import sys
    from pathlib import Path
    import wor_pak
    from wt_chart import Chart
    tot: dict = {}
    for path in sys.argv[1:]:
        raw = Path(path).read_bytes()
        d = wor_pak.dechnk(raw) if raw[:4] == b"CHNK" else raw
        e = next(x for x in wor_pak.read_pak(d)[0] if x.data[:4] == b"\x40\xc0\x01\xa3")
        fb, ts, notes = read_note(e.data)
        ch = Chart(name="x", fretbars=fb, timesig=list(ts))
        for instr in ("guitar", "bass", "drums"):
            ch.notes[(instr, "expert")] = notes[(instr, "expert")]
            reduce_chart(ch, instr, ["hard", "medium", "easy"])
            for diff in ("hard", "medium", "easy"):
                if not notes[(instr, diff)] or not notes[(instr, "expert")]:
                    continue
                c = compare(ch.notes.get((instr, diff), []), notes[(instr, diff)])
                acc = tot.setdefault((instr, diff), [])
                acc.append(c)
    for (instr, diff), cs in tot.items():
        avg = lambda k: sum(c[k] for c in cs) / len(cs)
        ratio = sum(c["n"] for c in cs) / max(1, sum(c["ref"] for c in cs))
        print(f"{instr:6} {diff:6} notas gen/mano {ratio:5.2f}  F1 ritmo {avg('f1'):.2f}  traste igual {avg('traste'):.2f}  forma {avg('forma'):.2f}")
