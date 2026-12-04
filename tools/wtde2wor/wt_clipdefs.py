"""Traduccion DIRECTA de las definiciones de clip ("momentos" de banda) de World Tour a Warriors of Rock.

Las canciones de WT / WTDE traen las definiciones de sus clips dentro del propio PAK (un .qb aparte del
chart). Aparecen en dos formatos:

  A) Formato GH5/WoR (canciones hechas con toolkits modernos):
       {characters=[{name, startnode, anim, startframe, endframe, timefactor, ik_targetl, ik_targetr,
                     strum, fret, chord}],
        cameras=[{slot, name, anim}], 65c1ecd3=[...], 1ff9c3f6=[...], e5c2ad23=<int>}
     Es lo mismo que usa WoR: se copia tal cual (solo se normaliza lo que falte).

  B) Formato nativo de WT:
       {anims={guitarist: <anim|none>, bassist: ..., vocalist: ..., drummer: ...},
        startnodes={<musico>: '<nodo>'},            (opcional; por defecto <musico>_start)
        cameras=[{name, anim, 9ad1dd52=[...], weight}], guitarist_cameras / bassist_cameras / ...,
        arms=..., af75e3aa=<int>}
     Se traduce: cada musico con anim distinta de `none` pasa a characters; la camara i de `cameras` es
     el slot i (medido en las canciones: la nota de momento 3+i suena mientras dura el clip).

     arms={<musico>: {ik_targetl, ik_targetr, strum, fret, chord}} dice que manos sueltan el instrumento
     (on/off en WT, true/false en WoR).

Los clips del disco estan en los scripts globales del juego, no en la cancion: se leen de ani/<juego>
(anim_origen). Una definicion que traiga la propia cancion manda sobre la global.

Asi no se pierde nada de lo que la cancion pide: que musico participa, desde que nodo parte, que tramo
de la animacion se reproduce (startframe/endframe), el IK y las manos automaticas de cada uno (p.ej. un
bajista con las manos libres lleva ik=slave y strum/fret/chord=false; forzarle el IK al instrumento le
estira los brazos hacia el vacio) y cada camara con su slot y su nodo.
"""
from __future__ import annotations

import struct
from functools import lru_cache

import ska_bateria
from pose import Esqueleto, alcance
from qb_io import QbArray, QbFile, QbMember, QbStruct
from ska_convert import SINGLE_FRAME, aligera, convert_wt_to_wor, is_wor, read_ska, write_wor_ska
from wt_chart import qbkey

EXT_QB = qbkey(".qb")
SKA_TYPE = 0x745DCD45
NONE = qbkey("none")
ROLES = ("guitarist", "bassist", "vocalist", "drummer")
K = {w: qbkey(w) for w in (
    "characters", "cameras", "anims", "startnodes", "name", "startnode", "anim", "startframe",
    "endframe", "timefactor", "ik_targetl", "ik_targetr", "strum", "fret", "chord", "slot",
    "arms", "guitarist_cameras", "bassist_cameras", "vocalist_cameras", "drummer_cameras", "secondary_cameras")}
IK_SLAVE, IK_GUITAR = qbkey("slave"), qbkey("guitar")
TRUE, FALSE = qbkey("true"), qbkey("false")
SI_NO = {qbkey("on"): TRUE, qbkey("off"): FALSE}
# Arrays de clip que WoR conoce (los vanilla llevan 65c1ecd3 siempre; 1ff9c3f6 y d91ab002 a veces).
CLIP_ARRAYS = (0x65C1ECD3, 0x1FF9C3F6, 0xD91AB002)
CHAR_ORDER = ("name", "startnode", "anim", "startframe", "endframe", "timefactor", "ik_targetl",
              "ik_targetr", "strum", "fret", "chord")
CAM_NODE = {"guitarist": b"TRG_Geo_Camera_Performance_GUIT01",
            "bassist": b"TRG_Geo_Camera_Performance_BASS01",
            "vocalist": b"TRG_Geo_Camera_Performance_SING01",
            "drummer": b"TRG_Geo_Camera_Performance_SING01"}
FPS = 30.0


def ska_frames(entries) -> dict[int, int]:
    """{anim: fotogramas a 30 fps} de los .ska del PAK de WT."""
    out = {}
    for e in entries:
        if e.type == SKA_TYPE and len(e.data) >= 0x30:
            out[e.fullname] = round(struct.unpack_from(">f", e.data, 0x28)[0] * FPS)
    return out


def raw_clip_defs(entries, chart_key: int) -> dict[int, QbStruct]:
    """Structs de clip (formato A o B) de los .qb del PAK de WT que no son el chart."""
    out = {}
    for e in entries:
        if e.type != EXT_QB:
            continue
        try:
            q = QbFile(e.data)
        except Exception:
            continue
        if q.find(chart_key) is not None:
            continue
        for it in q.items:
            if it.kind != "struct" or not isinstance(it.value, QbStruct):
                continue
            v = it.value
            if isinstance(v.get(K["characters"]), QbArray) or isinstance(v.get(K["anims"]), QbStruct):
                out[it.name] = v
    return out


def _qbkey_name(v) -> str | None:
    return next((r for r in ROLES if qbkey(r) == v), None)


def _character(role: str, node: bytes, anim: int, sf: int, ef: int, src: QbStruct | None) -> QbStruct:
    """Personaje de clip con el orden y los campos de WoR; lo que traiga la cancion manda."""
    vals = {"name": ("qbkey", qbkey(role)), "startnode": ("string", node), "anim": ("qbkey", anim),
            "startframe": ("int", sf), "endframe": ("int", ef), "timefactor": ("int", 1),
            "ik_targetl": ("qbkey", IK_SLAVE if role in ("vocalist", "drummer") else IK_GUITAR),
            "ik_targetr": ("qbkey", IK_SLAVE if role in ("vocalist", "drummer") else IK_GUITAR),
            "strum": ("qbkey", TRUE), "fret": ("qbkey", TRUE), "chord": ("qbkey", TRUE)}
    if src is not None:
        for k in ("timefactor", "ik_targetl", "ik_targetr", "strum", "fret", "chord"):
            m = next((m for m in src.members if m.name == K[k]), None)
            if m is not None and m.value != NONE:
                vals[k] = (m.kind, SI_NO.get(m.value, m.value) if m.kind == "qbkey" else m.value)
    if role == "drummer":  # los vanilla del bateria no llevan manos automaticas
        for k in ("strum", "fret", "chord"):
            vals.pop(k)
    return QbStruct([QbMember(vals[k][0], K[k], vals[k][1]) for k in CHAR_ORDER if k in vals])


def _cam(slot: int, name: bytes, anim: int) -> QbStruct:
    return QbStruct([QbMember("int", K["slot"], slot), QbMember("string", K["name"], name),
                     QbMember("qbkey", K["anim"], anim)])


def _wrap(chars: list, cams: list, src: QbStruct) -> QbStruct:
    members = [QbMember("array", K["characters"], QbArray("struct", chars)),
               QbMember("array", K["cameras"], QbArray("struct", cams) if cams else QbArray("empty", []))]
    for key in CLIP_ARRAYS:
        m = next((m for m in src.members if m.name == key and isinstance(m.value, QbArray)), None)
        if m is not None:
            members.append(QbMember("array", key, m.value))
        elif key == 0x65C1ECD3:
            members.append(QbMember("array", key, QbArray("empty", [])))
    return QbStruct(members)


def translate(d: QbStruct, frames: dict[int, int]) -> QbStruct | None:
    """Definicion de WT (A o B) -> struct de clip de WoR. None si no tiene ningun musico."""
    chars_in = d.get(K["characters"])
    if isinstance(chars_in, QbArray):  # formato A
        chars = []
        for c in chars_in.values:
            role = _qbkey_name(c.get(K["name"]))
            anim = c.get(K["anim"])
            if role is None or anim in (None, NONE):
                continue
            node = c.get(K["startnode"]) or f"{role}_start".encode()
            sf = c.get(K["startframe"]) or 0
            ef = c.get(K["endframe"]) or frames.get(anim) or 0
            chars.append(_character(role, node, anim, sf, ef, c))
        cams = []
        cin = d.get(K["cameras"])
        if isinstance(cin, QbArray) and cin.elem == "struct":
            for i, c in enumerate(cin.values):
                slot = c.get(K["slot"])
                cams.append(_cam(i if slot is None else slot, c.get(K["name"]) or CAM_NODE["vocalist"],
                                 c.get(K["anim"])))
        return _wrap(chars, cams, d) if chars else None

    anims = d.get(K["anims"])  # formato B (nativo de WT)
    nodes = d.get(K["startnodes"])
    arms = d.get(K["arms"])
    chars = []
    for role in ROLES:
        anim = anims.get(qbkey(role)) if isinstance(anims, QbStruct) else None
        if anim in (None, NONE):
            continue
        node = (nodes.get(qbkey(role)) if isinstance(nodes, QbStruct) else None) or f"{role}_start".encode()
        manos = arms.get(qbkey(role)) if isinstance(arms, QbStruct) else None
        chars.append(_character(role, node.lower(), anim, 0, frames.get(anim, 0),
                                manos if isinstance(manos, QbStruct) else None))
    if not chars:
        return None
    cams = []
    order = ["cameras", "vocalist_cameras", "arms", "guitarist_cameras", "bassist_cameras", "drummer_cameras",
             "secondary_cameras"]
    for key in order:
        arr = d.get(K[key])
        if not (isinstance(arr, QbArray) and arr.elem == "struct"):
            continue
        default = CAM_NODE.get(key.split("_")[0], CAM_NODE["vocalist"])
        for c in arr.values:
            if c.get(K["anim"]) in (None, NONE):
                continue
            cams.append(_cam(len(cams), c.get(K["name"]) or default, c.get(K["anim"])))
    return _wrap(chars, cams, d)


def clip_anims(st: QbStruct) -> set[int]:
    out = set()
    for key in ("characters", "cameras"):
        arr = st.get(K[key])
        if isinstance(arr, QbArray) and arr.elem == "struct":
            out |= {c.get(K["anim"]) for c in arr.values if c.get(K["anim"])}
    return out


# Alcance (hombro -> objetivo de la mano / largo del brazo) a partir del cual el brazo se ve estirado. La mano del
# mastil tiene mas margen: su objetivo es la cejuela y despues se acerca con cada nota (en los bucles de WoR llega a
# 1.16; en los clips de WT, a 1.5 un instante).
ESTIRADO, ESTIRADO_MASTIL = 1.25, 1.5


def limite(lado: str, ik: int) -> float:
    return ESTIRADO_MASTIL if lado == "L" and ik == IK_GUITAR else ESTIRADO


@lru_cache(4096)
def _alcance(anim: int, _tam: int, lado: str, ik: str, a: float, b: float) -> float:
    esq, data = _EN_CURSO
    return max(alcance(esq, data, lado, ik, a, b, 0.5), default=0.0)


_EN_CURSO: tuple = ()


def corrige_manos(st: QbStruct, skas: dict[int, bytes], esq: Esqueleto | None) -> list[str]:
    """Comprueba que cada mano llega a su objetivo durante el clip y, si no, usa el objetivo al que si llega.

    Con las definiciones reales casi nunca hace falta (en los clips de WoR 2 manos de 516 se pasan); es una red para
    canciones personalizadas que no dicen que manos sueltan el instrumento. Devuelve lo que sigue estirado."""
    global _EN_CURSO
    mal = []
    if esq is None:
        return mal
    for c in st.get(K["characters"]).values:
        role, anim = _qbkey_name(c.get(K["name"])), c.get(K["anim"])
        if role == "drummer" or anim not in skas:
            continue
        a, b = (c.get(K["startframe"]) or 0) / FPS, (c.get(K["endframe"]) or 0) / FPS
        _EN_CURSO = (esq, read_ska(skas[anim]))
        for lado, campo in (("L", "ik_targetl"), ("R", "ik_targetr")):
            m = next(m for m in c.members if m.name == K[campo])
            mide = {ik: _alcance(anim, len(skas[anim]), lado, nombre, a, max(a, b))
                    for ik, nombre in ((IK_GUITAR, "guitar"), (IK_SLAVE, "slave"))}
            if m.value not in mide or mide[m.value] <= limite(lado, m.value):
                continue
            otro = IK_SLAVE if m.value == IK_GUITAR else IK_GUITAR
            if mide[otro] > limite(lado, otro) or (role == "vocalist" and otro == IK_GUITAR):
                mal.append(f"{role} {lado} x{mide[m.value]:.1f}")
                continue
            m.value = otro
            for x in c.members:         # con la mano en el instrumento, que siga las notas; suelta, no
                if x.name in ((K["fret"], K["chord"]) if lado == "L" else (K["strum"],)):
                    x.value = TRUE if otro == IK_GUITAR else FALSE
    return mal


def adapta_ska(data: bytes, baterista: Esqueleto | None) -> bytes:
    """Una .ska de WT en el formato de WoR; las de baterista con el montaje de WT pasan al de WoR."""
    if is_wor(data):
        return convert_wt_to_wor(data)
    s = read_ska(data)
    if s.flags & SINGLE_FRAME:
        raise ValueError("ska de un solo fotograma no soportado")
    if baterista is not None and ska_bateria.es_de_wt(s):
        ska_bateria.a_wor(s, baterista)
    return write_wor_ska(aligera(s))


def wt_clips(entries, chart_key: int, called: set[int], origen=None, esq: Esqueleto | None = None):
    """Traduce los clips que llama la cancion: ({clip: struct WoR}, {anim: .ska de origen}, informe).

    origen: anim_origen.Origenes; de ahi salen las definiciones globales y las .ska que no viajan en la cancion."""
    propias = {e.fullname: e.data for e in entries if e.type == SKA_TYPE}
    frames = ska_frames(entries)
    defs = {k: v for k, v in raw_clip_defs(entries, chart_key).items() if k in called}
    informe = {"propios": len(defs), "globales": 0, "sin_definicion": 0, "musicos_sin_ska": 0, "camaras_sin_ska": 0,
               "estirados": []}
    for k in called - set(defs):
        d = origen.clip(k) if origen else None
        if d is None:
            informe["sin_definicion"] += 1
        else:
            defs[k] = d
            informe["globales"] += 1

    def ska(k: int) -> bytes | None:
        if k not in propias and origen:
            d = origen.archivo(k)
            if d is not None:
                propias[k] = d
                frames[k] = round(struct.unpack_from(">f", d, 0x28)[0] * FPS)
        return propias.get(k)

    out, used = {}, {}
    for name, d in defs.items():
        for k in _anims_de(d):
            ska(k)
        st = translate(d, frames)
        if st is None:
            continue
        # Sin su .ska, ese musico se quedaria en pose T y esa camara en el origen (bajo el escenario): se quitan.
        for key, cuenta in (("characters", "musicos_sin_ska"), ("cameras", "camaras_sin_ska")):
            arr = st.get(K[key])
            if isinstance(arr, QbArray) and arr.elem == "struct":
                keep = [c for c in arr.values if c.get(K["anim"]) in propias]
                informe[cuenta] += len(arr.values) - len(keep)
                for m in st.members:
                    if m.name == K[key]:
                        m.value = QbArray("struct", keep) if keep else QbArray("empty", [])
        chars = st.get(K["characters"])
        if not (isinstance(chars, QbArray) and chars.values):
            continue
        informe["estirados"] += [f"{name:08x} {x}" for x in corrige_manos(st, propias, esq)]
        out[name] = st
        used.update({k: propias[k] for k in clip_anims(st)})
    return out, used, informe


def _anims_de(d: QbStruct) -> set[int]:
    """Todas las animaciones que nombra una definicion de WT (musicos y camaras)."""
    out = set()
    anims = d.get(K["anims"])
    if isinstance(anims, QbStruct):
        out |= {m.value for m in anims.members if m.kind == "qbkey"}
    for m in d.members:
        if isinstance(m.value, QbArray) and m.value.elem == "struct":
            out |= {c.get(K["anim"]) for c in m.value.values if c.get(K["anim"])}
    return out - {NONE, None}


def clip_baterista(anim: int, data: bytes) -> QbStruct:
    """Band_PlaysimpleAnim del baterista (WT) como clip de WoR: solo el, en su sitio y sin camaras."""
    ef = round(struct.unpack_from(">f", data, 0x28)[0] * FPS)
    c = _character("drummer", b"drummer_start", anim, 0, ef, None)
    for m in c.members:
        if m.name in (K["ik_targetl"], K["ik_targetr"]):
            m.value = IK_SLAVE
    return QbStruct([QbMember("array", K["characters"], QbArray("struct", [c])),
                     QbMember("array", K["cameras"], QbArray("empty", [])),
                     QbMember("array", 0x65C1ECD3, QbArray("empty", []))])
