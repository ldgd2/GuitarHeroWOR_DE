"""Entradas de famosos de World Tour, Guitar Hero 5 y Band Hero -> entradas de WoR que valen en cualquier escenario.

En cada juego la entrada es una transicion del escenario (z_metalfest_intro_ozzy_transition,
z_nashville_celebintro_transition...): una tabla de llamadas con tiempo. De ella pasa lo que no depende del escenario:

  - lo que hace la banda: Band_PlayClip (clips de WT), Transition_PlaySimpleAnim, caras, cadenas de IK;
  - la camara animada (SpecialCamera_PlayAnim / Transition_PlayAnim sobre un nodo TRG_Geo_Camera_*): pasa a ser la
    camara de un clip, que en WoR se coloca en ese nodo del escenario donde se toque (camaras de momento).

Lo del escenario original (trampillas, humo, luces, carteles) se queda fuera.

Cada entrada se guarda en re-wor/mods/entradas/<juego>/<nombre>/ (entrada.toml, entrada.qb.xen con la transicion y el
clip, y anims/<clave>.ska.xen en formato WoR). aplica() la mete en el pak de una cancion como <cancion>_re_intro (la
transicion) y <cancion>_re_intro_clip; re-wor/qb/entradas.q la reproduce por el camino de las entradas de Rush.
"""
from __future__ import annotations

import copy
import re
import struct
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import gh_suite  # noqa: F401  (pone las carpetas de modulos en sys.path: los de abajo se importan como el resto)
from anim_origen import archivos_pak  # noqa: E402
from cas_archive import qbkey  # noqa: E402
from qb_io import QbArray, QbFile, QbItem, QbMember, QbStruct  # noqa: E402
from wor_pak import chnk, dechnk, read_pak, write_pak  # noqa: E402
from wt_clipdefs import adapta_ska, translate  # noqa: E402
from build_customs import _lzss, _script_tokens  # noqa: E402

SKA, QB = 0x745DCD45, 0xA7F505C4
FPS = 30
ROLES = ("guitarist", "bassist", "vocalist", "drummer")
K = {w: qbkey(w) for w in ("time", "scr", "params", "scripttable", "name", "anim", "obj", "clip", "characters",
                            "cameras", "prefix", "changenow", "endwithdefaultcamera", "syncwithnotecameras",
                            "intro", "song", "venue", "predefined_playlist", "fast")}
ROL = {qbkey(r): r for r in ROLES}
# nodos de camara que tienen todos los escenarios (los de las camaras de los clips)
NODOS_CAMARA = [f"TRG_Geo_Camera_Performance_{n}" for n in ("SING01", "SING02", "GUIT01", "GUIT02", "BASS01", "BASS02",
                                                            "DRUM01", "DRUM02")]
CAMARA_SCRIPTS = {qbkey("SpecialCamera_PlayAnim"), qbkey("Transition_PlayAnim")}
SIMPLE = {qbkey("Transition_PlaySimpleAnim"), qbkey("Band_PlaySimpleAnim")}
# llamadas que pasan tal cual (no dependen del escenario)
PASAN = {qbkey(s) for s in ("Band_PlayFacialAnim", "band_setikchain", "Transition_ChangeIK")}
JUEGOS = {"wt": "Guitar Hero World Tour", "gh5": "Guitar Hero 5", "bh": "Band Hero"}


@dataclass
class Entrada:
    juego: str
    nombre: str
    zona: str
    tiempo: int
    canciones: list[str] = field(default_factory=list)       # claves del juego original (mrcrowley, ringoffire...)
    transicion: QbStruct | None = None
    clip: QbStruct | None = None
    anims: dict[int, bytes] = field(default_factory=dict)    # .ska en formato WoR
    faltan: list[int] = field(default_factory=list)


# ------------------------------------------------------------------------------------------------ lectura del disco
def _comprimidos(raiz: Path) -> Path:
    for p in raiz.rglob("*"):
        if p.is_dir() and p.name.lower() == "compressed":
            return p
    raise FileNotFoundError(f"{raiz}: no tiene data/compressed")


def _qbs(datos) -> dict[int, QbItem]:
    """{nombre: item} de los .qb de una lista (tipo, clave, datos)."""
    out = {}
    for t, _k, d in datos:
        if t == QB:
            try:
                for it in QbFile(d).items:
                    out.setdefault(it.name, it)
            except Exception:  # noqa: BLE001 - un qb raro no impide los demas
                continue
    return out


class Disco:
    def __init__(self, raiz: Path):
        self.raiz, self.comp = raiz, _comprimidos(raiz)
        self._zonas = {p.name.lower().split(".")[0]: p for p in self.comp.rglob("*.pak.xen")
                       if re.fullmatch(r"z_[a-z0-9_]+", p.name.lower().split(".")[0])}
        self._global: dict[int, QbItem] | None = None
        self._ska: dict[int, tuple[Path, int]] | None = None

    def zona(self, clave_load: int) -> str | None:
        """load_z_metalfest (clave) -> z_metalfest"""
        return next((z for z in self._zonas if qbkey("load_" + z) == clave_load), None)

    def datos_zona(self, z: str):
        return archivos_pak(self._zonas[z])

    def global_(self) -> dict[int, QbItem]:
        if self._global is None:
            from gh_suite.formats.graphics.visual_style import _qb_pak
            self._global = _qbs(archivos_pak(_qb_pak(self.raiz)))
        return self._global

    def ska(self, k: int) -> bytes | None:
        """Una .ska de cualquier pak del disco (las de los famosos de GH5/BH no estan en la zona)."""
        if self._ska is None:
            self._ska = {}
            for p in sorted(self.comp.rglob("*.pak.xen")):
                try:
                    for i, (t, kk, _d) in enumerate(archivos_pak(p)):
                        if t == SKA:
                            self._ska.setdefault(kk, (p, i))
                except Exception:  # noqa: BLE001
                    continue
        if k not in self._ska:
            return None
        p, i = self._ska[k]
        return archivos_pak(p)[i][2]


def _celebs(disco: Disco, juego: str) -> list[tuple[str, str, list[int]]]:
    """[(zona, nombre de la transicion, canciones)]"""
    g = disco.global_()
    out: dict[tuple[str, str], list[int]] = {}
    if juego == "wt":
        lista = g.get(qbkey("celeb_intro_transitions"))
        for s in (lista.value.values if lista else []):
            z = disco.zona(s.get(K["venue"]))
            intro = s.get(K["intro"])
            if z and intro:
                out.setdefault((z, f"{z}_{intro.decode()}_transition"), []).append(s.get(K["song"]))
    else:
        gigs = g.get(qbkey("gig_celeb_intros"))
        for gig in (gigs.value.values if gigs else []):
            st = g.get(gig)
            if st is None or not isinstance(st.value, QbStruct):
                continue
            z = disco.zona(st.value.get(K["venue"]))
            lista = st.value.get(K["predefined_playlist"])
            if z and isinstance(lista, QbArray):
                out.setdefault((z, f"{z}_celebintro_transition"), []).extend(lista.values)
    return [(z, t, c) for (z, t), c in out.items()]


# ------------------------------------------------------------------------------------------------ traduccion
def _frames(d: bytes) -> int:
    return round(struct.unpack_from(">f", d, 0x28)[0] * FPS) if len(d) >= 0x30 else 0


def _nodo_camara(obj, zona: str) -> bytes | None:
    if isinstance(obj, bytes):
        return obj if b"camera" in obj.lower() else None
    return next((n.encode() for n in NODOS_CAMARA if qbkey(f"{zona}_{n}") == obj or qbkey(n) == obj), None)


def extrae(raiz: Path, juego: str, nombres: dict[int, str] | None = None) -> list[Entrada]:
    """Las entradas de famosos de un disco (juego: wt, gh5 o bh)."""
    disco = Disco(raiz)
    out = []
    for z, tnombre, canciones in _celebs(disco, juego):
        datos = disco.datos_zona(z)
        qbs = _qbs(datos)
        propias = {k: d for t, k, d in datos if t == SKA}
        tr = qbs.get(qbkey(tnombre))
        if tr is None or not isinstance(tr.value, QbStruct):
            continue
        ent = Entrada(juego, "", z, int(tr.value.get(K["time"]) or 0), [nombres.get(c, f"{c:08x}") if nombres else
                                                                          f"{c:08x}" for c in canciones])
        chars: dict[str, int] = {}
        cams: list[tuple[bytes, int]] = []
        pasan: list[QbStruct] = []
        clip_wt = None
        pasos = []
        for e in tr.value.get(K["scripttable"]).values:
            pasos.append((e, e.get(K["scr"]), e.get(K["params"])))
            sub = qbs.get(e.get(K["scr"]))
            if sub is not None and sub.kind == "k07":     # script de la zona (play_jimi_intro...): sus llamadas
                for scr2, p2 in _llamadas(sub.value):
                    pasos.append((None, scr2, p2))
        for e, scr, p in pasos:
            p = p if isinstance(p, QbStruct) else QbStruct()
            if scr in CAMARA_SCRIPTS:
                nodo = _nodo_camara(p.get(K["obj"]), z)
                if nodo and p.get(K["anim"]):
                    cams.append((nodo, p.get(K["anim"])))
            elif scr in SIMPLE and ROL.get(p.get(K["name"])) and p.get(K["anim"]):
                chars.setdefault(ROL[p.get(K["name"])], p.get(K["anim"]))
            elif scr == qbkey("Band_PlayClip") and p.get(K["clip"]) in qbs:
                clip_wt = qbs[p.get(K["clip"])].value
            elif scr in PASAN and e is not None:
                pasan.append(copy.deepcopy(e))
        if clip_wt is None:     # WT: el clip lo lanza un script de la zona (play_ozzy_intro_anims)
            clip_wt = _clip_wt(qbs, _nombre_celeb(chars, z, juego, tnombre))

        def ska(k):
            d = propias.get(k) or disco.ska(k)
            if d is None:
                ent.faltan.append(k)
                return None
            return d

        crudas = {}
        nodos: dict[str, bytes] = {}
        if clip_wt is not None:
            lista = clip_wt.get(K["characters"])
            if isinstance(lista, QbArray) and lista.elem == "struct":      # formato A (GH5/BH): con su nodo de salida
                for c in lista.values:
                    r = ROL.get(c.get(K["name"]))
                    if r and c.get(K["anim"]):
                        chars.setdefault(r, c.get(K["anim"]))
                        if isinstance(c.get(qbkey("startnode")), bytes):
                            nodos[r] = c.get(qbkey("startnode"))
            for r in ROLES:                                                   # formato B (WT)
                a = clip_wt.get(qbkey("anims"))
                a = a.get(qbkey(r)) if isinstance(a, QbStruct) else None
                if a:
                    chars.setdefault(r, a)
        for k in {*chars.values(), *(a for _n, a in cams), *(p.get(K["anim"]) for e in pasan
                                                               if isinstance(p := e.get(K["params"]), QbStruct))}:
            if k and (d := ska(k)) is not None:
                crudas[k] = d
        frames = {k: _frames(d) for k, d in crudas.items()}
        defin = QbStruct([
            QbMember("array", K["characters"], QbArray("struct", [
                QbStruct([QbMember("qbkey", K["name"], qbkey(r)), QbMember("qbkey", K["anim"], a)]
                         + ([QbMember("string", qbkey("startnode"), nodos[r])] if r in nodos else []))
                for r, a in chars.items() if a in crudas])),
            QbMember("array", K["cameras"], QbArray("struct", [
                QbStruct([QbMember("string", K["name"], n), QbMember("qbkey", K["anim"], a)])
                for n, a in cams if a in crudas]) if any(a in crudas for _n, a in cams) else QbArray("empty", [])),
        ])
        ent.clip = translate(defin, frames)
        if ent.clip is None:
            continue
        for k, d in crudas.items():
            ent.anims[k] = adapta_ska(d, None)
        ent.transicion = _transicion(ent.tiempo, pasan, bool(cams))
        ent.nombre = _nombre_celeb(chars, z, juego, tnombre)
        out.append(ent)
    return out


def _llamadas(blob: bytes) -> list[tuple[int, QbStruct]]:
    """Las llamadas de un script de zona con sus parametros clave = clave (name = vocalist anim = X)."""
    if len(blob) < 12:
        return []
    unc, comp = struct.unpack_from(">II", blob, 4)
    code = blob[12:12 + comp]
    if comp != unc:
        code = _lzss(code, unc)
    try:
        toks = _script_tokens(code)
    except Exception:  # noqa: BLE001
        return []
    out, linea = [], []
    for pos, op in toks + [(len(code), 0x01)]:
        if op == 0x01:
            if linea:
                scr, resto = linea[0], linea[1:]
                pares = [QbMember("qbkey", resto[i], resto[i + 1]) for i in range(0, len(resto) - 1, 2)]
                out.append((scr, QbStruct(pares)))
            linea = []
        elif op == 0x16:
            linea.append(struct.unpack_from("<I", code, pos + 1)[0])
        elif op == 0x4A and linea:     # parametros en una estructura incrustada: miembros [tipo, nombre, valor, sig.]
            n = struct.unpack_from("<H", code, pos + 1)[0]
            ini = (pos + 3 + 3) & ~3
            blk = code[ini:ini + n]
            pal = [struct.unpack_from(">I", blk, o)[0] for o in range(0, len(blk) - 3, 4)]
            for i in range(len(pal) - 2):
                if pal[i + 1] in PARAMS_CLAVE and (pal[i] >> 8) & 0xFF == 0x0D:
                    linea += [pal[i + 1], pal[i + 2]]
    return out


PARAMS_CLAVE = {qbkey(n) for n in ("name", "anim", "clip", "obj", "chain")}


def _clip_wt(qbs: dict[int, QbItem], celeb: str) -> QbStruct | None:
    """El clip de la entrada de WT: con el famoso en su sitio (sin el jugador en ese puesto) si lo hay."""
    papeles = ("Vocalist", "Guitarist", "Bassist", "Drummer")
    nombres = [f"{celeb}_Intro_Without_Player_{r}_Clip" for r in papeles]
    nombres += [f"{celeb}_Intro_As_{r}_Clip" for r in ("Guitarist", "Vocalist", "Bassist", "Drummer")]
    nombres += [f"{celeb}_Intro_With_Player_{r}_Clip" for r in papeles]
    for n in nombres:
        it = qbs.get(qbkey(n))
        if it is not None and isinstance(it.value, QbStruct):
            return it.value
    return None


def _nombre_celeb(chars: dict[str, int], zona: str, juego: str, tnombre: str) -> str:
    m = re.match(rf"{zona}_intro_([a-z]+)_transition", tnombre.lower())
    if m:
        return m.group(1)
    return FAMOSOS.get(zona, zona.removeprefix("z_"))


# GH5 y Band Hero nombran la entrada por el escenario
FAMOSOS = {"z_nashville": "johnny_cash", "z_lhc": "shirley_manson", "z_carhenge": "kurt_cobain",
           "z_mexicocity": "carlos_santana", "z_dublin": "matt_bellamy", "z_awardshow": "no_doubt_award_show",
           "z_paris": "no_doubt_paris", "z_centralpark": "taylor_swift_central_park", "z_gorge": "taylor_swift_gorge",
           "z_tokyo": "adam_levine"}


CLIP_MARCA = 0x7E7E7E7E   # se cambia por la clave del clip de la cancion al aplicar


def _paso(t: int, scr: str, params: QbStruct | None = None) -> QbStruct:
    m = [QbMember("int", K["time"], t), QbMember("qbkey", K["scr"], qbkey(scr))]
    if params is not None:
        m.append(QbMember("struct", K["params"], params))
    return QbStruct(m)


def _transicion(tiempo: int, pasan: list[QbStruct], con_camara: bool) -> QbStruct:
    tabla = [
        _paso(0, "Transition_StopRendering"),
        _paso(0, "Crowd_AllPlayAnim", QbStruct([QbMember("qbkey", K["anim"], qbkey("idle"))])),
        _paso(0, "play_intro", QbStruct([])),
        _paso(0, "Band_PlayClip", QbStruct([QbMember("qbkey", K["clip"], CLIP_MARCA)])),
    ]
    if con_camara:
        tabla.append(_paso(0, "Transition_CameraCut", QbStruct([
            QbMember("string", K["prefix"], b"cameras_moments"), QbMember("qbkey", 0, K["changenow"]),
            QbMember("qbkey", K["name"], qbkey("Moment01"))])))
    tabla += pasan
    tabla += [_paso(100, "Transition_StartRendering"), _paso(100, "audio_gameplay_intro_sfx_warmup")]
    tabla.sort(key=lambda e: e.get(K["time"]) or 0)
    return QbStruct([QbMember("int", K["time"], tiempo), QbMember("array", K["scripttable"], QbArray("struct", tabla)),
                     QbMember("qbkey", 0, K["endwithdefaultcamera"]), QbMember("qbkey", 0, K["syncwithnotecameras"])])


# ------------------------------------------------------------------------------------------------ guardar / aplicar
def guarda(e: Entrada, carpeta: Path) -> Path:
    d = carpeta / e.juego / e.nombre
    (d / "anims").mkdir(parents=True, exist_ok=True)
    for f in (d / "anims").glob("*.ska.xen"):
        f.unlink()
    for k, data in e.anims.items():
        (d / "anims" / f"{k:08x}.ska.xen").write_bytes(data)
    q = QbFile()
    q.items = [QbItem("struct", qbkey("re_intro"), e.transicion), QbItem("struct", qbkey("re_intro_clip"), e.clip)]
    (d / "entrada.qb.xen").write_bytes(q.build())
    canciones = ", ".join(f'"{c}"' for c in e.canciones)
    (d / "entrada.toml").write_text(
        f'# Entrada de {JUEGOS[e.juego]} ({e.zona}), sacada del disco. Vale en cualquier escenario.\n'
        f'nombre = "{e.nombre}"\njuego = "{e.juego}"\nescenario_original = "{e.zona}"\nduracion_ms = {e.tiempo}\n'
        f'canciones = [{canciones}]\n', encoding="utf-8")
    return d


def lee(d: Path) -> tuple[dict, QbStruct, QbStruct, dict[int, bytes]]:
    meta = tomllib.loads((d / "entrada.toml").read_text(encoding="utf-8"))
    q = QbFile((d / "entrada.qb.xen").read_bytes())
    anims = {int(f.name.split(".")[0], 16): f.read_bytes() for f in (d / "anims").glob("*.ska.xen")}
    return meta, q.find(qbkey("re_intro")).value, q.find(qbkey("re_intro_clip")).value, anims


# Los famosos de cada entrada (perfiles GH_Talent_<id> que registra universal_mod_converter --personajes) y la parte
# que ocupan. Las de World Tour salen de Celeb_Intro_Transitions (part); las de GH5 y Band Hero, de quien anima la
# entrada. El juego solo hace la entrada si estan todos importados (re-wor/qb/entradas.q).
_ND = {"vocalist": "band_hero_gwen_stefani", "guitarist": "band_hero_tom_dumont", "bassist": "band_hero_tony_kanal",
       "drummer": "band_hero_adrian_young"}
BANDA = {
    "wt/ozzy": {"vocalist": "ozzy"}, "wt/zakk": {"guitarist": "zakkwylde"}, "wt/hayley": {"vocalist": "hayleywilliams"},
    "wt/ted": {"guitarist": "tednugent"}, "wt/billy": {"guitarist": "billy"}, "wt/travis": {"drummer": "travisbarker"},
    "wt/jimi": {"vocalist": "jimi"}, "wt/sting": {"bassist": "sting"},
    "gh5/johnny_cash": {"vocalist": "johnny_cash"}, "gh5/shirley_manson": {"vocalist": "shirley_manson"},
    "gh5/kurt_cobain": {"vocalist": "kurt_cobain"}, "gh5/matt_bellamy": {"vocalist": "matt_bellamy"},
    "gh5/carlos_santana": {"guitarist": "carlos_santana"},
    "bh/no_doubt_award_show": _ND, "bh/no_doubt_paris": _ND,
    "bh/taylor_swift_central_park": {"vocalist": "band_hero_taylor_swift"},
    "bh/taylor_swift_gorge": {"vocalist": "band_hero_taylor_swift"},
    "bh/adam_levine": {"vocalist": "band_hero_adam_levine"},
}
# entradas en las que el famoso sale animado en otra parte de la que toca (GH5 anima siempre al cantante)
CAMBIA_PARTE = {"gh5/carlos_santana": ("vocalist", "guitarist")}


def _con_banda(tr: QbStruct, clip: QbStruct, cual: str) -> tuple[QbStruct, QbStruct]:
    """re_banda en la transicion y, si hace falta, la animacion del famoso en su parte."""
    tr, clip = copy.deepcopy(tr), copy.deepcopy(clip)
    tr.members = [m for m in tr.members if m.name != qbkey("re_banda")]
    if cual in BANDA:
        banda = QbStruct([QbMember("qbkey", qbkey(r), qbkey(f"GH_Talent_{i}")) for r, i in BANDA[cual].items()])
        tr.members.append(QbMember("struct", qbkey("re_banda"), banda))
    if cual in CAMBIA_PARTE:
        de, a = (qbkey(x) for x in CAMBIA_PARTE[cual])
        ch = clip.get(K["characters"])
        if isinstance(ch, QbArray) and ch.elem == "struct" and not any(c.get(K["name"]) == a for c in ch.values):
            for c in ch.values:
                for m in c.members:
                    if m.name == K["name"] and m.value == de:
                        m.value = a
    return tr, clip


def _con_clip(t: QbStruct, clave: int) -> QbStruct:
    t = copy.deepcopy(t)
    for e in t.get(K["scripttable"]).values:
        p = e.get(K["params"])
        if isinstance(p, QbStruct):
            for m in p.members:
                if m.name == K["clip"] and m.value == CLIP_MARCA:
                    m.value = clave
    return t


def aplica(pak: Path, entrada: Path | None) -> bool:
    """Pone (o quita, con entrada None) la entrada en el pak de una cancion. True si el pak cambia."""
    nombre = pak.name.lower().removesuffix("_song.pak.xen")
    raw = pak.read_bytes()
    ents, last, first = read_pak(dechnk(raw) if raw[:4] == b"CHNK" else raw)
    k_tr, k_clip = qbkey(f"{nombre}_re_intro"), qbkey(f"{nombre}_re_intro_clip")
    q_e = next((e for e in ents if e.type == QB and QbFile(e.data).find(qbkey(f"{nombre}_scriptevents"))), None)
    if q_e is None:
        raise ValueError(f"{pak.name}: no tiene scriptevents")
    q = QbFile(q_e.data)
    antes = [it for it in q.items if it.name in (k_tr, k_clip)]
    viejas = set()
    if antes:       # anims de la entrada anterior: las que solo usaba ella
        for it in antes:
            if it.name == k_clip:
                viejas = {c.get(K["anim"]) for key in (K["characters"], K["cameras"])
                          if isinstance(a := it.value.get(key), QbArray) and a.elem == "struct" for c in a.values}
        q.items = [it for it in q.items if it.name not in (k_tr, k_clip)]
    if entrada is None and not antes:
        return False
    nuevas = {}
    if entrada is not None:
        _meta, tr, clip, nuevas = lee(entrada)
        tr, clip = _con_banda(tr, clip, f"{entrada.parent.name}/{entrada.name}")
        q.items += [QbItem("struct", k_tr, _con_clip(tr, k_clip)), QbItem("struct", k_clip, clip)]
    q_e.data = q.build()
    usadas = _anims_cancion(ents, nombre)
    ents = [e for e in ents if not (e.type == SKA and e.fullname in viejas - set(nuevas) and e.fullname not in usadas)]
    molde = next((e for e in ents if e.type == SKA), None) or q_e
    tienen = {e.fullname for e in ents if e.type == SKA}
    for k, d in nuevas.items():
        if k in tienen:
            continue
        e = copy.copy(molde)
        e.type, e.fullname, e.name, e.data = SKA, k, k, d
        ents.append(e)
    out = write_pak(ents, header_area=first, last=last)
    pak.write_bytes(chnk(out) if raw[:4] == b"CHNK" else out)
    return True


def _anims_cancion(ents, nombre: str) -> set[int]:
    """Las animaciones que usan los clips propios de la cancion (no se quitan al cambiar de entrada)."""
    out = set()
    for e in ents:
        if e.type != QB:
            continue
        for it in QbFile(e.data).items:
            if it.name in (qbkey(f"{nombre}_re_intro"), qbkey(f"{nombre}_re_intro_clip")):
                continue
            if isinstance(it.value, QbStruct):
                for key in (K["characters"], K["cameras"]):
                    a = it.value.get(key)
                    if isinstance(a, QbArray) and a.elem == "struct":
                        out |= {c.get(K["anim"]) for c in a.values}
    return out
