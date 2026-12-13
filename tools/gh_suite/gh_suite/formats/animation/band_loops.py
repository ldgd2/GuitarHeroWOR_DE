"""Bucles de la banda (Band_PlayLoop) para una cancion de la familia de World Tour.

World Tour elige solo los bucles: cada cancion dice un juego de animaciones por musico (car_male_anim_struct_<cancion>,
p. ej. L_GUIT_Dan_Joker) y el motor lo toca al tempo de la cancion. En WoR hay que pedirlos con eventos.

WoR conserva casi todos esos juegos con el mismo interprete y estilo (guit_dan_joker_100...), asi que se usa el mismo que
pide la cancion o, si no existe, otro del mismo estilo, al tempo mas cercano. Para que no se repita siempre lo mismo,
en cada seccion se alterna con otros parecidos, como hacen las canciones originales de WoR (un cambio cada 20-30 s y
3-4 bucles distintos por musico). El cantante usa bucles de cantar mientras canta y de esperar en los huecos largos.

Solo se usan bucles con los que WoR ya toca a ese musico y de los que se conocen los acompanantes (camaras y manos).
"""
from __future__ import annotations

import bisect
import copy
import json
import re
import statistics
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from qb_io import QbArray, QbMember, QbStruct
from wt_chart import qbkey

K_TIME, K_SCR, K_PARAMS, K_NAME = qbkey("time"), qbkey("scr"), qbkey("params"), qbkey("name")
PLAY_LOOP = qbkey("Band_PlayLoop")
MOOD = 0x5B3942DC        # cambio de expresion facial ('_happy', '_rocking'...)
MUSICOS = ("guitarist", "bassist", "vocalist")      # el baterista lo mueve el juego con los golpes
TEMPOS = (75, 100, 120, 150, 200)
ALIAS = {"damnit": "dammit", "jeffs": "jeff", "chrisv": "chrisvance", "dvdicus": "davidicus", "davdics": "davidicus",
         "strnglhld": "stranglehold", "strangle": "stranglehold", "bleedingme": "bleedme", "bleeding": "bleedme",
         "bleed": "bleedme", "4horse": "4horsemen", "fourhorse": "4horsemen", "areyougonna": "areyou",
         "hotblooded": "hot", "demolition": "lowkey"}
HUECO_VOZ = 7000         # ms sin voz a partir de los cuales el cantante pasa a un bucle de no cantar
MIN_BUCLE = 6000         # no se cambia de bucle antes de esto
SECCION = 14000          # una seccion mas larga se parte para cambiar de bucle


def wor_note_times(note: bytes, section: str = "guitarexpertinstrument") -> list[int]:
    n = struct.unpack_from(">I", note, 8)[0]
    off = 28
    want = qbkey(section)
    for _ in range(n):
        name, cnt, _typ, size = struct.unpack_from(">IIII", note, off)
        off += 16
        if name == want:
            return sorted(struct.unpack_from(">I", note, off + i * size)[0] for i in range(cnt))
        off += cnt * size
    return []


@dataclass(frozen=True)
class Bucle:
    clave: int
    interprete: str
    estilo: str
    tempo: int | None
    canta: bool


def _partes(nombre: str) -> tuple[str, str, bool, int | None]:
    """(interprete, estilo, canta, tempo) de guit_dan_joker_100, sing_morgan_bleedme_120_ns_m o L_GUIT_Dan_Joker_anims_set."""
    t = [x for x in re.split(r"_+", nombre.lower()) if x not in ("l", "guit", "sing", "anims", "set")]
    tempo = next((int(x) for x in t if x.isdigit() and int(x) in TEMPOS), None)
    ns = "ns" in t or any(x.startswith(("nonsing", "nsjoker", "notplaying")) or x.endswith("ns") for x in t)
    t = [x for x in t if not x.isdigit() and x not in ("ns", "m", "f")]
    t = [re.sub(r"\d+$", "", x) or x for x in t]
    t = [ALIAS.get(x, x) for x in t]
    estilo = re.sub(r"^ns|ns$", "", t[1]) if len(t) > 1 else ""
    return (t[0] if t else ""), ALIAS.get(estilo, estilo), not ns, tempo


@lru_cache(None)
def _nombres() -> tuple[dict[int, str], dict[int, str]]:
    d = json.loads((Path(__file__).resolve().parent / "data" / "bucles_nombres.json").read_text(encoding="utf-8"))
    return {int(k, 16): v for k, v in d["bucles_wor"].items()}, {qbkey(n): n for n in d["juegos"]}


IDLE_LOOPS = {0x3A62B2D2, 0xA36BE368, 0xFF130351, 0x6451B814}  # notempo / notplaying: no son bucles de actuacion


@lru_cache(None)
def catalogo(musico: str) -> tuple[Bucle, ...]:
    from wor_song import loop_companions, wor_role_loops
    con_camaras = loop_companions()["A"]
    nombres = _nombres()[0]
    out = []
    for k in wor_role_loops().get(qbkey(musico), {}):
        if k in IDLE_LOOPS:
            continue
        n = nombres.get(k, "")
        inter, estilo, canta, tempo = _partes(n)
        if k in con_camaras and n.startswith(("guit_", "sing_")) and estilo:
            out.append(Bucle(k, inter, estilo, tempo, canta))
    return tuple(sorted(out, key=lambda b: b.clave))


def _tempos(bpm: float) -> list[int]:
    """Tempos de bucle adecuados, medido en las canciones de WoR: en las rapidas conviven 120 y la mitad de tempo."""
    if bpm < 86:
        return [75, 100]
    if bpm < 112:
        return [100, 75] if bpm < 98 else [100, 120]
    if bpm < 150:
        return [120, 100]
    return [120, 75 if bpm / 2 < 88 else 100, 150]


def elige(musico: str, juego: int | None, bpm: float, canta: bool, cuantos: int) -> list[Bucle]:
    """Los bucles que mejor encajan, de mejor a peor, sin repetir interprete y estilo."""
    quiere = _partes(_nombres()[1].get(juego or 0, "")) if juego else ("", "", True, None)
    tempos = _tempos(bpm)

    def nota(b: Bucle) -> tuple:
        # un mismo estilo son variantes del mismo movimiento: mejor que cambiar de estilo
        parecido = (0 if (b.interprete, b.estilo) == quiere[:2] else 1 if b.estilo == quiere[1] else
                    2 if b.interprete == quiere[0] else 3)
        t = tempos.index(b.tempo) if b.tempo in tempos else len(tempos)
        return (t >= 2, parecido, t, b.clave)

    out, vistos = [], set()
    for b in sorted((b for b in catalogo(musico) if b.canta == canta or musico != "vocalist" and b.canta), key=nota):
        if (b.interprete, b.estilo) not in vistos:
            vistos.add((b.interprete, b.estilo))
            out.append(b)
        if len(out) == cuantos:
            break
    return out


def evento(t: int, musico: str, clave: int) -> QbStruct:
    """Band_PlayLoop con los mismos parametros (version de mujer incluida) que usan las canciones de WoR."""
    from wor_song import wor_role_loops
    combo = wor_role_loops()[qbkey(musico)][clave][0]
    params = [QbMember("qbkey", K_NAME, qbkey(musico))] + [QbMember(k, n, v) for k, n, v in combo]
    return QbStruct([QbMember("int", K_TIME, int(t)), QbMember("qbkey", K_SCR, PLAY_LOOP),
                     QbMember("struct", K_PARAMS, QbStruct(params))])


def _huecos_de_voz(vocals: list, ini: int, fin: int) -> list[tuple[int, int]]:
    """Tramos largos sin voz dentro de [ini, fin]."""
    out, t = [], ini
    for a, ln, _ in sorted(vocals):
        if a - t >= HUECO_VOZ:
            out.append((t, a))
        t = max(t, a + ln)
    if fin - t >= HUECO_VOZ:
        out.append((t, fin))
    return out


def _limites(secciones: list[int], ini: int, fin: int) -> list[int]:
    """Instantes de cambio: las secciones de la cancion, sin tramos cortisimos ni eternos."""
    out = [ini]
    for s in sorted(secciones):
        if s - out[-1] >= MIN_BUCLE and fin - s >= MIN_BUCLE:
            out.append(s)
    res = []
    for a, b in zip(out, out[1:] + [fin]):
        n = max(1, round((b - a) / SECCION))
        res += [a + (b - a) * i // n for i in range(n)]
    return res


def linea_de_bucles(juegos: dict[str, int], notas: list[int], vocals: list, secciones: list[int],
                    fretbars: list[int]) -> dict[str, list[tuple[int, int]]]:
    """{musico: [(instante, clave del bucle)]} para toda la cancion."""
    marcas = sorted(notas) or [v[0] for v in sorted(vocals)] or fretbars[:1]
    if not marcas:
        return {}
    ini = max(0, min([marcas[0]] + [v[0] for v in vocals]) - 1500)
    fin = max(marcas[-1], max((v[0] + v[1] for v in vocals), default=0)) + 2000
    pasos = [b - a for a, b in zip(fretbars, fretbars[1:]) if b > a]
    bpm = 60000 / statistics.median(pasos) if pasos else 120.0
    out: dict[str, list[tuple[int, int]]] = {}
    for i, musico in enumerate(MUSICOS):
        tocar = elige(musico, juegos.get(musico), bpm, True, 4)
        if not tocar:
            continue
        pl = [(t, tocar[(j + i) % len(tocar)] if j else tocar[0]) for j, t in enumerate(_limites(secciones, ini, fin))]
        if ini > 2500:
            if musico == "vocalist":
                esp0 = elige(musico, juegos.get(musico), bpm, False, 1)
                if esp0:
                    pl.insert(0, (500, esp0[0]))
            else:
                pl.insert(0, (500, tocar[(i + 1) % len(tocar)]))
        if musico == "vocalist":
            esperar = elige(musico, juegos.get(musico), bpm, False, 2)
            for j, (a, b) in enumerate(_huecos_de_voz(vocals, ini, fin) if vocals and esperar else []):
                sigue = [x for t, x in pl if t <= b][-1]
                # medio segundo antes de volver a cantar ya esta en el bucle de cantar
                pl = ([x for x in pl if not a <= x[0] <= b] + [(a, esperar[j % len(esperar)])]
                      + ([(b - 500, sigue)] if b < fin else []))
                pl.sort(key=lambda x: x[0])
        # seguidos iguales no se repiten
        out[musico] = [(t, b.clave) for j, (t, b) in enumerate(pl) if j == 0 or pl[j - 1][1] != b]
    return out


LOOP_A = 0xAA721F56      # parametro con el bucle (el de hombre) en Band_PlayLoop


def de_la_cancion(eventos: list) -> dict[str, list[tuple[int, int]]]:
    """Los bucles que la propia cancion elige con Band_PlayLoop (Band Hero lo hace en todas: baladas con bucles
    tranquilos...), en el mismo formato que linea_de_bucles. Solo los que WoR tiene; uno que no tiene, o un
    Band_PlayLoop sin bucle, sigue con el anterior. Los musicos que la cancion no elige no salen."""
    from wor_song import wor_role_loops
    rl = wor_role_loops()
    por_clave = {qbkey(m): m for m in MUSICOS}
    out: dict[str, list[tuple[int, int]]] = {}
    ult: dict[str, int] = {}
    for ev in sorted((e for e in eventos if e.get(K_SCR) == PLAY_LOOP), key=lambda e: e.get(K_TIME, 0)):
        p = ev.get(K_PARAMS)
        m = por_clave.get(p.get(K_NAME)) if isinstance(p, QbStruct) else None
        if m is None:
            continue
        a = p.get(LOOP_A)
        if a is not None and a not in IDLE_LOOPS and a in rl.get(qbkey(m), {}):
            ult[m] = a
        if m in ult:
            pl = out.setdefault(m, [])
            if not pl or pl[-1][1] != ult[m]:
                pl.append((int(ev.get(K_TIME, 0)), ult[m]))
    return {m: pl for m, pl in out.items() if any(b not in IDLE_LOOPS for _, b in pl)}


def coloca(linea: dict[str, list[tuple[int, int]]], clips: list[tuple[int, int, set[int]]],
           paradas: list[tuple[int, int | None]]) -> list[QbStruct]:
    """Eventos Band_PlayLoop de la linea de bucles respetando los clips.

    Un Band_PlayLoop corta lo que este haciendo el musico, asi que los cambios que caen dentro de un clip se retrasan
    hasta que acaba; y al acabar cada clip se vuelve a pedir el bucle (sin eso se queda tieso en la ultima pose).
    clips: [(inicio, fin, {musicos})]; paradas: [(instante, musico o None)] donde WT mandaba volver a la espera."""
    out = []
    for musico, pl in linea.items():
        k = qbkey(musico)
        tramos = ocupado(clips, k, paradas)
        momentos = {t: b for t, b in pl if not any(a <= t < f for a, f in tramos)}
        for a, f in tramos:
            b = next((b for t, b in reversed(pl) if t <= f), None)
            if b is not None:
                momentos[f] = b
        out += [evento(t, musico, b) for t, b in momentos.items()]
    return sorted(out, key=lambda e: e.get(K_TIME))


def ocupado(clips: list[tuple[int, int, set[int]]], musico: int,
            paradas: list[tuple[int, int | None]] = ()) -> list[tuple[int, int]]:
    """Tramos en los que un musico esta en algun clip. Los pegados (menos de 400 ms) cuentan como uno."""
    out: list[list[int]] = []
    for a, f, quienes in sorted(clips, key=lambda c: c[:2]):
        if musico not in quienes:
            continue
        f = min([f] + [t for t, m in paradas if m in (None, musico) and a + 200 < t < f])
        if out and a - out[-1][1] < 400:
            out[-1][1] = max(out[-1][1], f)
        else:
            out.append([a, f])
    return [(a, f) for a, f in out]


def eventos_de_animo(template_events: list, t: int) -> list:
    """Caras de animo con las que empieza la cancion plantilla, en el instante t."""
    tiempos = sorted({e.get(K_TIME, 0) for e in template_events if e.get(K_TIME, 0) > 0})
    out = []
    for e in template_events if tiempos else []:
        if e.get(K_TIME, 0) == tiempos[0] and e.get(K_SCR) == MOOD:
            e = copy.deepcopy(e)
            for m in e.members:
                if m.name == K_TIME:
                    m.value = t
            out.append(e)
    return out


def wt_sections(wt_qb, wt_name: str, fretbars: list[int]) -> list[int]:
    """Inicios de seccion de la cancion de WT (marcadores de guitarra; si no hay, cada 32 marcas de compas)."""
    it = wt_qb.find(qbkey(f"{wt_name}_guitar_markers"))
    if it is not None and isinstance(it.value, QbArray) and it.value.elem == "struct":
        ts = sorted(s.get(K_TIME, 0) for s in it.value.values)
        if ts:
            return ts
    return fretbars[::32]
