"""Construccion de un PAK de cancion de WoR a partir de una cancion de World Tour / WTDE.

Modo "reemplazo": se toma el PAK de una cancion vanilla de WoR como plantilla y se sustituyen
  songs\\<destino>.note     <- chart convertido (wor_note)
  songs\\<destino>.mid.qb   <- notas de animacion / bateria / publico / luces de WT (traducidas)
                               + animaciones faciales (Band_PlayFacialAnim de <cancion>_performance)
  songs\\<destino>.perf     <- autocutcameras = cameras_notes de WT; momentcameras vacio
  scriptevents             <- solo los eventos de inicio (t=0) de la plantilla: se quitan los clips
                               (momentos de banda) de la cancion original
  .ska de WT               <- se anaden al PAK los que usan las animaciones faciales

Como funciona en WoR:
  * Camaras: seccion autocutcameras del .perf (gh5_camera_note = u32 tiempo ms, u16 duracion,
    u8 numero de camara). La numeracion es la misma que la de las notas de camara de WT.
  * Momentos de banda: clips (structs: musico + .ska + frames + camara) disparados por
    Band_PlayClip en scriptevents. Las definiciones de clips de WT no viajan en el PAK de la
    cancion (son globales del juego), asi que no se pueden reconstruir.
  * Bateria / guitarrista / publico / luces: arrays <cancion>_*_notes del .mid.qb, pares
    (tiempo, velocidad<<24 | nota<<16 | duracion).
"""
from __future__ import annotations

import copy
import struct

from qb_io import QbArray, QbFile, QbItem, QbMember, QbStruct
import anim_origen
import band_loops
import camaras_wt
from pose import Esqueleto
from ska_bateria import es_de_wt
from ska_convert import read_ska
from wt_clipdefs import adapta_ska, clip_baterista, wt_clips
from wt_clips import PLAY_CLIP, build_clip_structs, ska_info
from wor_note import chart_to_note, solos_en_mid_qb
from wor_pak import dechnk, read_pak, write_pak
from wt_chart import qbkey
from wt_song import EXT_QB, WtSong, load_chart, pak_entries

BS = chr(92)
SKA_TYPE = 0x745DCD45

# Notas que WoR usa en cada array (medido sobre las 167 canciones vanilla). Las de WT que caen
# fuera no tienen equivalente y se descartan.
WOR_NOTES = {
    "anim_notes": {36, 72, 74, 75, 76, 77, 78, 79, *range(85, 104), *range(109, 128)},
    "crowd_notes": {*range(81, 90), 95, 96, 97},
    "lightshow_notes": {19, *range(21, 28), *range(29, 38), *range(39, 54), 57, 58, 59, *range(61, 70),
                        *range(71, 86), 87, 88, *range(90, 108)},
}
SHARED_ANIM = ("anim_notes", "drums_notes", "crowd_notes", "lightshow_notes")

# Bateria: WT usa 60-70 (+13: 73-83) y WoR 30-50 (+56: 86-106). Tabla obtenida comparando nota a
# nota que pieza suena en el chart en ese instante (bombo 60->30, caja 64->35, hi-hat 65/66->39/40,
# platillos 67-69->42/44/45, toms 61-63->32-34).
_DRUM_LOW = {60: 30, 61: 32, 62: 33, 63: 34, 64: 35, 65: 39, 66: 40, 67: 42, 68: 44, 69: 45, 70: 49}
DRUM_MAP = {**_DRUM_LOW, **{k + 13: v + 56 for k, v in _DRUM_LOW.items()}}

# Tomas de cada pista de camaras de WoR (las usa tambien tools/wormod/validate.py)
WOR_CAMERAS, WOR_MOMENT_TRACK = camaras_wt.AUTOCUT, camaras_wt.MOMENTO


def filter_events(values: list[int], allowed: set[int]) -> list[int]:
    out: list[int] = []
    for i in range(0, len(values) - 1, 2):
        if (values[i + 1] >> 16) & 0xFF in allowed:
            out += values[i:i + 2]
    return out


def map_drums(values: list[int]) -> list[int]:
    out: list[int] = []
    for i in range(0, len(values) - 1, 2):
        v = values[i + 1]
        n = DRUM_MAP.get((v >> 16) & 0xFF)
        if n is not None:
            out += [values[i], (v & 0xFF00FFFF) | (n << 16)]
    return out


def _wt_mid_qb(song: WtSong) -> QbFile:
    key = qbkey(f"songs{BS}{song.name}.mid.qb")
    for t, data in pak_entries(dechnk(song.pak_path.read_bytes())):
        if t == EXT_QB and len(data) > 28:
            q = QbFile(data)
            if q.file_key == key or q.find(qbkey(f"{song.name}_fretbars")):
                return q
    raise ValueError(f"No se encontro {song.name}.mid.qb en {song.pak_path}")


def wt_facial_events(wt: QbFile, wt_name: str) -> list:
    it = wt.find(qbkey(f"{wt_name}_performance"))
    if it is None or not isinstance(it.value, QbArray) or it.value.elem != "struct":
        return []
    k_scr = qbkey("scr")
    return [copy.deepcopy(e) for e in it.value.values if e.get(k_scr) == qbkey("Band_PlayFacialAnim")]


def build_mid_qb(template: bytes, target: str, wt: QbFile, wt_name: str) -> bytes:
    """Mantiene el orden/estructura del .mid.qb vanilla y rellena cada array con los datos de WT."""
    q = QbFile(template)
    for it in q.items:
        if it.kind != "array":
            continue
        suffix = next((s for s in SHARED_ANIM if it.name == qbkey(f"{target}_{s}")), None)
        if suffix is not None:
            src = wt.find(qbkey(f"{wt_name}_{suffix}"))
            vals: list[int] = []
            if src is not None and isinstance(src.value, QbArray) and src.value.elem == "int":
                if suffix == "drums_notes":
                    vals = map_drums(src.value.values)
                else:
                    vals = filter_events(src.value.values, WOR_NOTES[suffix])
            it.value = QbArray("int", vals) if vals else QbArray("empty", [])
        elif it.name == qbkey(f"{target}_lightshow"):
            src = wt.find(qbkey(f"{wt_name}_lightshow"))
            ok = src is not None and isinstance(src.value, QbArray) and src.value.elem == "struct"
            it.value = copy.deepcopy(src.value) if ok and src.value.values else QbArray("empty", [])
        elif it.name == qbkey(f"{target}_facial"):
            ev = wt_facial_events(wt, wt_name)
            it.value = QbArray("struct", ev) if ev else QbArray("empty", [])
        else:
            # Cualquier otro array temporizado de la cancion original quedaria desfasado.
            it.value = QbArray("empty", [])
    return q.build()


def clip_windows(events: list, clips: dict) -> list[tuple[int, int, set]]:
    """[(inicio, fin, {slots de camara})] de cada Band_PlayClip de los eventos finales."""
    out = []
    for ev in events:
        p = ev.get(K_PARAMS)
        if ev.get(K_SCR) != PLAY_CLIP or not isinstance(p, QbStruct):
            continue
        st = clips.get(p.get(K_CLIP))
        if not isinstance(st, QbStruct):
            continue
        cams = st.get(qbkey("cameras"))
        slots = ({c.get(qbkey("slot"), i) for i, c in enumerate(cams.values)}
                 if isinstance(cams, QbArray) and cams.elem == "struct" else set())
        n = len(slots)
        sf = p.get(qbkey("startframe"), 0) or 0
        ef = p.get(K_EF)
        if ef is None:
            ch = st.get(K_CHARS)
            ef = ch.values[0].get(K_EF) if isinstance(ch, QbArray) and ch.values else None
        if not ef or ef <= sf or n == 0:
            continue
        t = ev.get(K_TIME, 0)
        out.append((t, t + round((ef - sf) * 1000 / 30), slots))
    return out


K_SCR, K_TIME, K_PARAMS = qbkey("scr"), qbkey("time"), qbkey("params")
K_CLIP, K_EF, K_TF, K_NAME = qbkey("clip"), qbkey("endframe"), qbkey("timefactor"), qbkey("name")
K_CHARS, K_SF = qbkey("characters"), qbkey("startframe")
PLAY_LOOP = qbkey("Band_PlayLoop")


def completa_clips(events: list, clips: dict) -> list:
    """Deja los Band_PlayClip como los de WoR: startframe y endframe siempre presentes e iguales a los del clip (sin
    endframe el clip no tiene final y el musico queda sin animacion) y timefactor = 1."""
    out = []
    for ev in events:
        p = ev.get(K_PARAMS)
        if ev.get(K_SCR) == PLAY_CLIP and isinstance(p, QbStruct):
            ev = copy.deepcopy(ev)
            p = ev.get(K_PARAMS)
            st = clips.get(p.get(K_CLIP))
            c = st.get(K_CHARS).values[0] if st is not None else None
            for k, v in ((K_SF, c and (c.get(K_SF) or 0)), (K_EF, c and c.get(K_EF)), (K_TF, 1)):
                if p.get(k) is None and v is not None:
                    p.members.append(QbMember("int", k, v))
        out.append(ev)
    return out


def tramos_de_clip(events: list, clips: dict) -> list[tuple[int, int, set[int]]]:
    """[(inicio, fin, {musicos})] de cada Band_PlayClip."""
    out = []
    for ev in events:
        p = ev.get(K_PARAMS)
        st = clips.get(p.get(K_CLIP)) if ev.get(K_SCR) == PLAY_CLIP and isinstance(p, QbStruct) else None
        if st is None:
            continue
        sf, ef = p.get(K_SF) or 0, p.get(K_EF) or 0
        if ef > sf:
            t = ev.get(K_TIME, 0)
            out.append((t, t + round((ef - sf) * 1000 / 30), {c.get(K_NAME) for c in st.get(K_CHARS).values}))
    return out


def filter_scriptevents(data: bytes, target: str, extra_events: list | None = None,
                        clips: dict | None = None, loop_builder=None) -> bytes:
    """Deja solo los eventos de arranque (t=0) de la plantilla, anade los eventos de la cancion de WT
    (clips, etc.) y las definiciones de clip reconstruidas como structs globales."""
    q = QbFile(data)
    k_time = qbkey("time")
    it = q.find(qbkey(f"{target}_scriptevents"))
    if it is not None and isinstance(it.value, QbArray) and it.value.elem == "struct":
        keep = [s for s in it.value.values if s.get(k_time, 0) == 0]
        keep += [copy.deepcopy(e) for e in (extra_events or [])]
        if loop_builder is not None:
            keep += loop_builder(it.value.values)
        keep.sort(key=lambda e: e.get(k_time, 0))
        it.value = QbArray("struct", keep) if keep else QbArray("empty", [])
    for name, st in (clips or {}).items():
        old = q.find(name)
        if old is not None:
            old.kind, old.value = "struct", st
        else:
            q.items.insert(0, QbItem("struct", name, st))
    return q.build()


# Scripts de banda de WT que WoR tambien define (comprobado en qb.pab) y que pasan tal cual. Los que NO pasan:
#   Band_PlayIdle, Band_ForceAllToIdle, Band_SetAnimTempo: WoR los tiene, pero ninguna cancion suya los usa porque con
#     bucles elegidos por evento dejan al musico quieto en la pose de espera (cantante tieso, con la mano estirada
#     hacia el microfono). Se traducen a volver a pedir su bucle (band_loops.coloca).
#   Band_PlaySimpleAnim: asi mueve WT al baterista; se traduce a un clip solo para el (simples_a_clips).
#   Band_PlayFacialAnim va al array _facial; Band_PlayLoop se trata en normalize_wt_loop.
WOR_EVENT_SCRIPTS = {PLAY_CLIP} | {qbkey(n) for n in (
    "Band_ChangeFacialAnims", "CameraCutsEffect_FOVPulse", "SetSongHandCamParams", "Band_ShowMic",
    "Band_HideMic", "Band_ShowMic_Stand", "Band_HideMic_stand", "Band_ShowMicStand", "Band_HideMicStand",
    "Band_ShowMic_microphone", "Band_HideMic_microphone", "Band_EnableAutoChords", "Band_DisableAutoChords",
    "Band_EnableAutoFret", "Band_DisableAutoFret", "Band_EnableAutoStrums", "Band_DisableAutoStrums",
    "Band_SetIKChainTarget", "Band_MoveToNode", "Band_PlayRockinFacialAnim")} | {
    0x754E711B, 0x3B948900, 0x4EF6985B}  # sin nombre conocido; presentes en vanilla / qb.pab
VUELVE_A_ESPERA = {qbkey("Band_PlayIdle"), qbkey("Band_ForceAllToIdle"), qbkey("bandforcealltoidle")}
SIMPLE_ANIM = qbkey("Band_PlaySimpleAnim")
_LOOP_A, _LOOP_B = 0xAA721F56, 0xB58B7593
_WOR_LOOPS: set | None = None


def wor_loop_anims(assets_songs=None) -> set:
    """Animaciones de loop que existen en WoR (las que usan sus canciones). Se cachean en disco."""
    global _WOR_LOOPS
    if _WOR_LOOPS is not None:
        return _WOR_LOOPS
    import json
    from pathlib import Path
    cache = Path(__file__).resolve().parents[3] / "formats" / "animation" / "data" / "wor_loops.json"
    if cache.exists():
        _WOR_LOOPS = set(json.loads(cache.read_text()))
        return _WOR_LOOPS
    root = Path(assets_songs) if assets_songs else (
        Path(__file__).resolve().parents[6] / "re-wor" / "assets" / "data" / "songs")
    found = set()
    for p in root.glob("*_song.pak.xen"):
        try:
            d = p.read_bytes()
            ents = read_pak(dechnk(d) if d[:4] == b"CHNK" else d)[0]
        except Exception:
            continue
        for e in ents:
            if e.type != EXT_QB:
                continue
            try:
                items = QbFile(e.data).items
            except Exception:
                continue
            for it in items:
                if isinstance(it.value, QbArray) and it.value.elem == "struct":
                    for ev in it.value.values:
                        if ev.get(qbkey("scr")) == qbkey("Band_PlayLoop") and isinstance(ev.get(qbkey("params")), QbStruct):
                            pr = ev.get(qbkey("params"))
                            found.update(x for x in (pr.get(_LOOP_A), pr.get(_LOOP_B)) if x)
    if found:
        cache.write_text(json.dumps(sorted(found)))
    _WOR_LOOPS = found
    return found


_ROLE_LOOPS: dict | None = None


def wor_role_loops(assets_songs=None) -> dict:
    """{musico: {anim_A: [[(tipo, nombre, valor)...], ...]}}: para cada musico y cada animacion que WoR
    usa como cuerpo (slot A) de un Band_PlayLoop, TODAS las combinaciones de parametros vanilla (anim B
    que la acompana, mezcla...), la mas frecuente primero. Se cachea en wor_role_loops.json."""
    global _ROLE_LOOPS
    if _ROLE_LOOPS is not None:
        return _ROLE_LOOPS
    import json
    from collections import Counter
    from pathlib import Path
    cache = Path(__file__).resolve().parents[3] / "formats" / "animation" / "data" / "wor_role_loops.json"
    if cache.exists():
        raw = json.loads(cache.read_text())
        _ROLE_LOOPS = {int(r): {int(a): [[tuple(m) for m in combo] for combo in combos]
                                for a, combos in d.items()} for r, d in raw.items()}
        return _ROLE_LOOPS
    root = Path(assets_songs) if assets_songs else (
        Path(__file__).resolve().parents[6] / "re-wor" / "assets" / "data" / "songs")
    count: dict = {}
    k_name = qbkey("name")
    for p in root.glob("*_song.pak.xen"):
        try:
            d = p.read_bytes()
            ents = read_pak(dechnk(d) if d[:4] == b"CHNK" else d)[0]
        except Exception:
            continue
        for e in ents:
            if e.type != EXT_QB:
                continue
            try:
                items = QbFile(e.data).items
            except Exception:
                continue
            for it in items:
                if not (isinstance(it.value, QbArray) and it.value.elem == "struct"):
                    continue
                for ev in it.value.values:
                    pr = ev.get(qbkey("params"))
                    if ev.get(qbkey("scr")) != PLAY_LOOP or not isinstance(pr, QbStruct):
                        continue
                    who, a = pr.get(k_name), pr.get(_LOOP_A)
                    if who is None or a is None:
                        continue
                    key = tuple((m.kind, m.name, m.value) for m in pr.members if m.name != k_name)
                    count.setdefault(who, {}).setdefault(a, Counter())[key] += 1
    out = {who: {a: [list(k) for k, _ in c.most_common()] for a, c in d.items()} for who, d in count.items()}
    if out:
        cache.write_text(json.dumps({str(r): {str(a): ms for a, ms in d.items()} for r, d in out.items()}))
    _ROLE_LOOPS = out
    return out


def normalize_wt_loop(ev):
    """Band_PlayLoop de WT para WoR, o None.

    Los parametros son {name: musico, male: anim, female: anim}: la animacion para un musico hombre y
    la de una mujer. Se respetan las de la cancion; si una de las dos no existe en WoR se usa la otra
    para ambos, y si no existe ninguna el loop se descarta (lo cubren los loops de la plantilla)."""
    pr = ev.get(qbkey("params"))
    if not isinstance(pr, QbStruct) or pr.get(qbkey("name")) is None:
        return None
    known = wor_loop_anims()
    male, female = pr.get(_LOOP_A), pr.get(_LOOP_B)
    ok_m, ok_f = male in known, female in known
    if not ok_m and not ok_f:
        return None
    ev = copy.deepcopy(ev)
    pr = ev.get(qbkey("params"))
    have_f = False
    for m in pr.members:
        if m.name == _LOOP_A and not ok_m:
            m.value = female
        elif m.name == _LOOP_B:
            have_f = True
            if not ok_f:
                m.value = male
    if not have_f:
        pr.members.append(QbMember("qbkey", _LOOP_B, male if ok_m else female))
    return ev


def wt_event_ok(ev, clips: dict) -> bool:
    scr = ev.get(qbkey("scr"))
    params = ev.get(qbkey("params"))
    if scr == PLAY_CLIP:
        return isinstance(params, QbStruct) and params.get(qbkey("clip")) in clips
    if scr == qbkey("Band_PlayLoop"):
        return normalize_wt_loop(ev) is not None
    return scr in WOR_EVENT_SCRIPTS


_LOOP_COMPANIONS: dict | None = None


def loop_companions(assets_songs=None) -> dict:
    """Para cada animacion de loop, las que la acompanan en las listas de precarga del .perf.

    El .perf de WoR tiene 4 listas (250 claves): 0, 2 y 3 identicas con los loops 'A' (primer
    parametro de Band_PlayLoop) seguidos de sus acompanantes; la 1 con los 'B'. En las 94 canciones
    vanilla, el 100% de los loops que usan los eventos esta en esas listas: es lo que el juego precarga
    del archivo de loops. Los acompanantes son siempre los mismos para cada animacion (0 conflictos),
    asi que se aprenden de las canciones del juego del usuario y se cachean en disco."""
    global _LOOP_COMPANIONS
    if _LOOP_COMPANIONS is not None:
        return _LOOP_COMPANIONS
    import json
    from pathlib import Path
    cache = Path(__file__).resolve().parents[3] / "formats" / "animation" / "data" / "wor_loop_companions.json"
    if cache.exists():
        raw = json.loads(cache.read_text())
        _LOOP_COMPANIONS = {k: {int(a, 16): v for a, v in raw[k].items()} for k in ("A", "B")}
        return _LOOP_COMPANIONS
    root = Path(assets_songs) if assets_songs else (
        Path(__file__).resolve().parents[6] / "re-wor" / "assets" / "data" / "songs")
    songs = []
    for pth in root.glob("*_song.pak.xen"):
        name = pth.name[: -len("_song.pak.xen")].lower()
        try:
            d = pth.read_bytes()
            ents = read_pak(dechnk(d) if d[:4] == b"CHNK" else d)[0]
        except Exception:
            continue
        perf = next((e.data for e in ents if e.fullname == qbkey(f"songs{BS}{name}.perf")), None)
        evs = None
        for e in ents:
            if e.type == EXT_QB:
                try:
                    it = QbFile(e.data).find(qbkey(f"{name}_scriptevents"))
                except Exception:
                    it = None
                if it is not None and isinstance(it.value, QbArray):
                    evs = it.value.values
        if perf is None or evs is None:
            continue
        songs.append((perf_lists(perf), loop_pairs(evs)))
    heads = {"A": {a for _, ev in songs for a, _ in ev}, "B": {b for _, ev in songs for _, b in ev}}
    comp: dict = {"A": {}, "B": {}}
    for lists, _ in songs:
        if len(lists) < 2:
            continue
        for key, lst in (("A", lists[0]), ("B", lists[1])):
            cur = None
            for x in lst:
                if x in heads[key]:
                    cur = comp[key].setdefault(x, [])
                    cur.clear()
                elif cur is not None:
                    cur.append(x)
            # (cada cabeza vuelve a escribir sus acompanantes: en vanilla siempre son los mismos)
    if comp["A"]:
        cache.write_text(json.dumps({k: {"%08x" % a: v for a, v in comp[k].items()} for k in comp}))
    _LOOP_COMPANIONS = comp
    return comp


_K_CAM_NOTE = qbkey("gh5_camera_note")


def perf_lists(perf: bytes) -> list[list[int]]:
    out, off = [], 0x1C
    for _ in range(struct.unpack_from(">I", perf, 8)[0]):
        name, n, typ = struct.unpack_from(">III", perf, off)
        if typ != _K_CAM_NOTE:
            out.append([x for x in struct.unpack_from(">250I", perf, off + 12) if x])
        off += 12 + n * (7 if typ == _K_CAM_NOTE else 1000)
    return out


def loop_pairs(events) -> list[tuple[int, int]]:
    out = []
    for ev in events:
        if ev.get(qbkey("scr")) == qbkey("Band_PlayLoop") and isinstance(ev.get(qbkey("params")), QbStruct):
            p = ev.get(qbkey("params"))
            out.append((p.get(0xAA721F56), p.get(0xB58B7593)))
    return out


# Cada lista gh6_actor_loops son 5 bloques de 50 claves, uno por instrumento, en este orden (sub_821981A0 del juego; el
# cuarto, bateria, y el quinto van vacios en las 94 canciones de WoR). Cada musico solo carga los de su bloque: un bucle
# en el bloque de otro no existe para el, y se queda tieso con los brazos estirados hacia el instrumento o el microfono.
BLOQUE, BLOQUES_PERF = 50, (qbkey("guitarist"), qbkey("bassist"), qbkey("vocalist"))


def perf_blocks(perf: bytes) -> list[list[list[int]]]:
    """Las listas del .perf (hombre, mujer y sus dos alternativas), cada una partida en sus 5 bloques."""
    out, off = [], 0x1C
    for _ in range(struct.unpack_from(">I", perf, 8)[0]):
        _name, n, typ = struct.unpack_from(">III", perf, off)
        if typ != _K_CAM_NOTE:
            v = struct.unpack_from(">250I", perf, off + 12)
            out.append([[x for x in v[i:i + BLOQUE] if x] for i in range(0, 250, BLOQUE)])
        off += 12 + n * (7 if typ == _K_CAM_NOTE else 1000)
    return out


def bucles_sin_precargar(perf: bytes, events) -> list[tuple[int, int]]:
    """[(musico, animacion)] de los Band_PlayLoop que no estan en el bloque de ese musico."""
    listas = perf_blocks(perf)[:2]
    out = set()
    for ev in events:
        p = ev.get(K_PARAMS)
        if ev.get(K_SCR) != PLAY_LOOP or not isinstance(p, QbStruct) or p.get(K_NAME) not in BLOQUES_PERF:
            continue
        i = BLOQUES_PERF.index(p.get(K_NAME))
        out |= {(p.get(K_NAME), p.get(par)) for par, l in zip((_LOOP_A, _LOOP_B), listas)
                if p.get(par) and p.get(par) not in l[i]}
    return sorted(out)


def rebuild_perf_lists(perf: bytes, events) -> bytes:
    """Rehace las listas de precarga del .perf con los bucles que usa cada musico en los eventos."""
    comp = loop_companions()
    built = {}
    for key, par in (("A", _LOOP_A), ("B", _LOOP_B)):
        lista: list[int] = []
        for musico in BLOQUES_PERF:
            cabezas = dict.fromkeys(ev.get(K_PARAMS).get(par) for ev in events if ev.get(K_SCR) == PLAY_LOOP
                                    and isinstance(ev.get(K_PARAMS), QbStruct) and ev.get(K_PARAMS).get(K_NAME) == musico)
            seq = [x for h in cabezas if h for x in (h, *comp[key].get(h, []))]
            if len(seq) > BLOQUE:
                raise ValueError(f"demasiados bucles distintos para un musico ({len(seq)} > {BLOQUE} animaciones)")
            lista += seq + [0] * (BLOQUE - len(seq))
        built[key] = struct.pack(">250I", *(lista + [0] * (250 - len(lista))))
    d = bytearray(perf)
    off, j = 0x1C, 0
    for _ in range(struct.unpack_from(">I", d, 8)[0]):
        name, n, typ = struct.unpack_from(">III", d, off)
        if typ != _K_CAM_NOTE:
            if n == 1:
                d[off + 12:off + 1012] = built["B" if j == 1 else "A"]
            j += 1
        off += 12 + n * (7 if typ == _K_CAM_NOTE else 1000)
    return bytes(d)


def simples_a_clips(perf_events: list, ska) -> tuple[list, dict, dict]:
    """Band_PlaySimpleAnim del baterista -> Band_PlayClip: (eventos, {clip: struct}, {anim: .ska})."""
    evs, clips, skas = [], {}, {}
    for ev in perf_events:
        p = ev.get(K_PARAMS)
        if ev.get(K_SCR) != SIMPLE_ANIM or not isinstance(p, QbStruct) or p.get(K_NAME) != qbkey("drummer"):
            continue
        anim = p.get(qbkey("anim"))
        data = ska(anim) if anim else None
        if data is None:
            continue
        name = qbkey(f"de_drummer_{anim:08x}")
        clips[name], skas[anim] = clip_baterista(anim, data), data
        evs.append(QbStruct([QbMember("int", K_TIME, ev.get(K_TIME, 0)), QbMember("qbkey", K_SCR, PLAY_CLIP),
                             QbMember("struct", K_PARAMS, QbStruct([QbMember("qbkey", K_CLIP, name)]))]))
    return evs, clips, skas


_ESQUELETOS: dict[tuple, Esqueleto | None] = {}


def _esqueleto(origen, nombre: str) -> Esqueleto | None:
    """Esqueleto del juego de origen. El normal es igual en WT y WoR; el de baterista, no (ver ska_bateria)."""
    k = (id(origen), nombre)
    if k not in _ESQUELETOS:
        d = origen.archivo(qbkey(nombre)) if origen else None
        _ESQUELETOS[k] = Esqueleto(d) if d else None
    return _ESQUELETOS[k]


def _quita_falsos_bateristas(clips: dict, skas: dict) -> None:
    """Los clips aproximados reparten las animaciones a ojo: al baterista solo le vale una de bateria (con la de otro, los
    brazos se le van al suelo)."""
    for k in list(clips):
        chars = clips[k].get(K_CHARS)
        chars.values = [c for c in chars.values if c.get(K_NAME) != qbkey("drummer")
                        or es_de_wt(read_ska(skas[c.get(qbkey("anim"))]))]
        if not chars.values:
            del clips[k]


def build_replacement_pak(template_pak: bytes, target: str, song: WtSong, facial: bool = True, origen=None,
                          informe: dict | None = None) -> bytes:
    """PAK de WoR (sin comprimir) para la cancion `target` con el contenido de `song`.

    origen: animacion extraida de los juegos (anim_origen.Origenes); por defecto, lo que haya en ani/.
    informe: si se da, se rellena con lo que se ha traducido y lo que no."""
    target = target.lower()
    origen = anim_origen.origenes() if origen is None else origen
    informe = {} if informe is None else informe
    chart = song.chart or load_chart(song)
    chart = copy.copy(chart)
    chart.name = target
    note = chart_to_note(chart)
    wt_qb = _wt_mid_qb(song)
    if not facial:
        it = wt_qb.find(qbkey(f"{song.name}_performance"))
        if it is not None:
            it.value = QbArray("empty", [])

    entries, last, first = read_pak(template_pak)
    k_note = qbkey(f"songs{BS}{target}.note")
    k_mid = qbkey(f"songs{BS}{target}.mid.qb")
    k_perf = qbkey(f"songs{BS}{target}.perf")
    ctx = entries[0].ctx if entries else qbkey(target)
    cams_item = wt_qb.find(qbkey(f"{song.name}_cameras_notes"))
    wt_cams = (cams_item.value.values if cams_item is not None and isinstance(cams_item.value, QbArray)
               and cams_item.value.elem == "int" else [])
    song_end = chart.fretbars[-1] if chart.fretbars else 0

    wt_entries = read_pak(dechnk(song.pak_path.read_bytes()))[0]
    propias = {e.fullname: e.data for e in wt_entries if e.type == SKA_TYPE}
    perf_it = wt_qb.find(qbkey(f"{song.name}_performance"))
    perf_events = (perf_it.value.values if perf_it is not None and isinstance(perf_it.value, QbArray)
                   and perf_it.value.elem == "struct" else [])
    perf_events = [ev for ev in perf_events if isinstance(ev.get(K_PARAMS), QbStruct) or ev.get(K_SCR) != PLAY_CLIP]

    # --- clips: 1) con la definicion que trae la cancion o la global del juego (ani/<juego>): traduccion directa;
    #     2) sin definicion en ninguna parte: se reconstruyen a partir de sus .ska (aproximado).
    called = {ev.get(K_PARAMS).get(K_CLIP) for ev in perf_events if ev.get(K_SCR) == PLAY_CLIP}
    chart_key = qbkey(f"{song.name}_fretbars")
    clips, clip_skas, inf = wt_clips(wt_entries, chart_key, called, origen, _esqueleto(origen, MUSICO))
    informe.update(inf, clips_llamados=len(called))
    informe["aproximados"] = 0
    if called - set(clips):
        facial_keys = {ev.get(K_PARAMS).get(qbkey("anim")) for ev in wt_facial_events(wt_qb, song.name)
                       if isinstance(ev.get(K_PARAMS), QbStruct)}
        skas = [ska_info(k, d) for k, d in propias.items() if k not in facial_keys and k not in clip_skas]
        rest = [ev for ev in perf_events if not (ev.get(K_SCR) == PLAY_CLIP and ev.get(K_PARAMS).get(K_CLIP) in clips)]
        heur, heur_skas, _report = build_clip_structs(rest, wt_cams, [x for x in skas if x], chart.vocals)
        _quita_falsos_bateristas(heur, propias)
        informe["aproximados"] = len(set(heur) & called)
        clips.update({k: v for k, v in heur.items() if k not in clips})
        clip_skas.update({k: propias[k] for k in heur_skas if k in propias})
    simples, simple_clips, simple_skas = simples_a_clips(
        perf_events, lambda k: propias.get(k) or (origen.archivo(k) if origen else None))
    clips.update(simple_clips)
    clip_skas.update(simple_skas)
    informe["baterista"] = len(simples)
    informe["clips"] = len(called & set(clips))

    # --- eventos: los de WT que WoR entiende + los bucles de cada musico
    extra = [normalize_wt_loop(ev) if ev.get(K_SCR) == PLAY_LOOP else ev
             for ev in perf_events if wt_event_ok(ev, clips)]
    extra = completa_clips(extra + simples, clips)
    tramos = tramos_de_clip(extra, clips)
    paradas = [(ev.get(K_TIME, 0), ev.get(K_PARAMS).get(K_NAME) if isinstance(ev.get(K_PARAMS), QbStruct) else None)
               for ev in perf_events if ev.get(K_SCR) in VUELVE_A_ESPERA]
    juegos: dict = {}
    for e in wt_entries:
        if e.type == EXT_QB and not juegos:
            try:
                juegos = anim_origen.juegos_de_bucles(QbFile(e.data), song.name).get("hombre", {})
            except Exception:       # .qb de la cancion con tipos que no hacen falta
                continue
    notas = sorted(n.time for n in chart.notes.get(("guitar", "expert"), []))
    linea = band_loops.linea_de_bucles(juegos, notas, chart.vocals,
                                       band_loops.wt_sections(wt_qb, song.name, chart.fretbars), chart.fretbars)
    propios_de_wt = {ev.get(K_PARAMS).get(K_NAME) for ev in extra if ev.get(K_SCR) == PLAY_LOOP}
    for musico in band_loops.MUSICOS:       # la cancion ya trae sus Band_PlayLoop: mandan los suyos
        if qbkey(musico) in propios_de_wt:
            linea[musico] = [(ev.get(K_TIME, 0), ev.get(K_PARAMS).get(_LOOP_A)) for ev in extra
                             if ev.get(K_SCR) == PLAY_LOOP and ev.get(K_PARAMS).get(K_NAME) == qbkey(musico)
                             and ev.get(K_PARAMS).get(_LOOP_A) in wor_role_loops().get(qbkey(musico), {})] \
                or linea.get(musico, [])
    extra = [ev for ev in extra if ev.get(K_SCR) != PLAY_LOOP]
    loops = band_loops.coloca(linea, tramos, paradas)
    informe["bucles"] = len(loops)

    def loop_builder(template_events):
        t0 = min((ev.get(K_TIME) for ev in loops), default=0)
        return loops + band_loops.eventos_de_animo(template_events, t0)

    # --- camaras
    ocupados = {m: band_loops.ocupado(tramos, qbkey(m)) for m in (*band_loops.MUSICOS, "drummer")}
    auto, momento = camaras_wt.pistas(camaras_wt.de_notas(wt_cams), clip_windows(extra, clips), ocupados, song_end)
    informe["cortes"], informe["cortes_de_clip"] = len(auto), len(momento)

    for e in entries:
        if e.fullname == k_note:
            e.data = note
        elif e.fullname == k_mid:
            e.data = solos_en_mid_qb(build_mid_qb(e.data, target, wt_qb, song.name), target, chart)
        elif e.fullname == k_perf:
            # Listas de precarga = bucles que usan los eventos (si falta uno, ese musico se queda en pose T).
            e.data = camaras_wt.escribe(e.data, auto, momento)
        elif e.type == EXT_QB:
            try:
                q = QbFile(e.data)
            except Exception:
                continue
            if q.find(qbkey(f"{target}_scriptevents")) is not None:
                e.data = filter_scriptevents(e.data, target, extra, clips, loop_builder)

    # --- .ska de los clips y de las caras, pasadas al formato (y al montaje de bateria) de WoR
    needed = dict(clip_skas)
    for ev in wt_facial_events(wt_qb, song.name):
        params = ev.get(K_PARAMS)
        k = params.get(qbkey("anim")) if params is not None else None
        if k in propias:
            needed.setdefault(k, propias[k])
    have = {e.fullname for e in entries if e.type == SKA_TYPE}
    modelo = {e.fullname: e for e in wt_entries if e.type == SKA_TYPE}
    for k, data in needed.items():
        if k in have:
            continue
        try:
            data = adapta_ska(data, _esqueleto(origen, BATERISTA))
        except ValueError:
            informe["ska_no_convertidas"] = informe.get("ska_no_convertidas", 0) + 1
            continue
        e = copy.copy(modelo.get(k) or next(iter(modelo.values()), None) or entries[0])
        e.type, e.fullname, e.data, e.ctx = SKA_TYPE, k, data, ctx
        if k not in modelo:
            e.name = k
        entries.append(e)
        have.add(k)

    final_events = None
    for e in entries:
        if e.type == EXT_QB:
            it = QbFile(e.data).find(qbkey(f"{target}_scriptevents"))
            if it is not None and isinstance(it.value, QbArray):
                final_events = it.value.values
    for e in entries:
        if e.fullname == k_perf and final_events is not None:
            e.data = rebuild_perf_lists(e.data, final_events)
    return write_pak(entries, header_area=first, last=last)


MUSICO, BATERISTA = "GH_Rocker_Male_original", "GH_Rocker_Male_Drummer"
