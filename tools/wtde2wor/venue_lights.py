"""Luces de escenarios importados (GHWT, Smash Hits, customs de GHWT:DE...) para WoR.

WoR solo enciende las luces de una zona a traves de su banco de instantaneas (.snp, ver wor_snp.py) y del
<zona>_lightshow_mapping. Las zonas de GHWT guardan las instantaneas en z_x_snp.qb (formato QB) y su mapping
no tiene todas las secciones de WoR; las de los customs no traen ni eso. Resultado: escenario negro.

convert_zone() rehace el pak de la zona anadiendo:
  - z_x_snp.snp: una instantanea por cada una de WT (posicion y orientacion de los nodos LevelLight de la
    zona; color, intensidad y atenuacion de la instantanea) y 're_default' con los valores de los nodos.
  - z_x_re_lights.qb: el mapping completo de WoR (el de WT con las secciones que le faltan, o uno nuevo que
    usa 're_default') y z_x_poor_snapshots si la zona no lo tiene. El mapping original se renombra en su
    archivo (solo cambian los 4 bytes de su nombre) para que valga el nuevo.
Ademas prepare_zone() lo deja cargable en WoR (sin comprimir y sin las mallas .skin de WT).
Las zonas que ya tienen .snp (las de WoR) no reciben luces.
"""
from __future__ import annotations

import copy
import struct
from dataclasses import dataclass, field
from pathlib import Path

import wor_pak
import wor_snp
from qb_io import QbArray, QbFile, QbItem, QbMember, QbStruct

k = wor_snp.qbkey
QB_TYPE = 0xA7F505C4
DEFAULT = "re_default"
K = {n: k(n) for n in (
    "Class", "LevelLight", "name", "type", "pos", "RotationQuat", "LightColor", "Intensity", "AttenStart",
    "AttenEnd", "Hotspot", "Field", "SpecularIntensity", "LightChecksum", "r", "g", "b", "FarAttenStart",
    "FarAttenEnd", "HousingChecksum", "poor", "medium", "good", "processor", "snapshots", "Poor_Generic",
    "Ambient", "Point", "spotlight_snapshots")}
# secciones de estado del mapping de WoR y de cual se copian si faltan
SECTIONS = ["Intro", "blackout", "flare", "strobe", "wash", "prelude", "exposition", "risingAction", "tension",
            "climax", "fallingAction", "resolution", "Pyro", "silhouette", "starpower", "band_lobby", "menu"]
FALLBACK = {"Pyro": ["flare", "climax"], "silhouette": ["blackout", "exposition"], "starpower": ["climax", "flare"],
            "band_lobby": ["exposition", "prelude"], "menu": ["exposition", "prelude"]}
PROCESSOR = {"blackout": "Blackout_Generic", "flare": "Flare_Generic", "strobe": "Strobe_Generic"}
# Alcance maximo (atenuacion fin, m) por tipo de luz: el mayor de los .snp de WoR (ambient 92 en z_festival,
# dir 175 en z_punkstage; puntuales y focos no pasan de ~60). Ver _record.
MAX_ATTEN = {K["Ambient"]: 92.0, k("dir"): 175.0, None: 60.0}


def _f(v) -> float:
    return struct.unpack(">f", struct.pack(">I", v))[0] if isinstance(v, int) else float(v)


def _is_qb(d: bytes) -> bool:
    return len(d) >= 32 and (int.from_bytes(d[28:32], "big") & 0xFFFF00FF) == 0x00200000


@dataclass
class Light:
    key: int
    kind: int
    pos: tuple
    quat: tuple
    color: tuple
    intensity: float
    specular: float
    atten_start: float
    atten_end: float
    hotspot: float
    field_: float


@dataclass
class Report:
    zone: str
    lights: int = 0
    snapshots: list[str] = field(default_factory=list)
    unmatched: int = 0
    mapping: str = ""
    skipped: str = ""
    meshes: int = 0

    def text(self) -> str:
        skins = f" ({self.meshes} mallas de WT convertidas)" if self.meshes else ""
        if self.skipped:
            return f"{self.zone}: {self.skipped}{skins}"
        extra = f", {self.unmatched} luces de las instantaneas sin nodo" if self.unmatched else ""
        extra += skins
        return (f"{self.zone}: {self.lights} luces, {len(self.snapshots)} instantaneas, mapping {self.mapping}"
                f"{extra}")


def _lights(qbs: list[QbFile]) -> list[Light]:
    out, seen = [], set()
    for q in qbs:
        for it in q.items:
            v = it.value
            if not (isinstance(v, QbArray) and v.elem == "struct"):
                continue
            for node in v.values:
                if node.get(K["Class"]) != K["LevelLight"]:
                    continue
                key = node.get(K["name"])
                if key in seen or key is None:
                    continue
                seen.add(key)
                pos = node.get(K["pos"], (0.0, 0.0, 0.0))
                rq = node.get(K["RotationQuat"])
                quat = tuple(_f(x) for x in rq.values) if isinstance(rq, QbArray) and len(rq.values) == 4 \
                    else (0.0, 0.0, 0.0, 1.0)
                col = node.get(K["LightColor"], (1.0, 1.0, 1.0))
                g = lambda name, d=0.0: _f(node.get(K[name], d)) if node.get(K[name]) is not None else d
                kind = node.get(K["type"], 0)
                point = kind in (K["Ambient"], K["Point"])
                out.append(Light(key, kind, tuple(pos) if isinstance(pos, tuple) else (0.0, 0.0, 0.0), quat,
                                 tuple(col) if isinstance(col, tuple) else (1.0, 1.0, 1.0),
                                 g("Intensity", 1.0), g("SpecularIntensity", 0.0), g("AttenStart"),
                                 g("AttenEnd", 10.0), 0.0 if point else g("Hotspot"),
                                 0.26 if point else g("Field", 0.26)))
    return out


def _wt_snapshots(qbs: list[QbFile]) -> tuple[list[tuple[int, list[QbStruct]]], dict[int, str]]:
    """[(clave, entradas)] de las instantaneas en formato QB de WT y los nombres que trae el archivo."""
    snaps, names = [], {}
    for q in qbs:
        for it in q.items:
            v = it.value
            if isinstance(v, QbArray) and v.elem == "string":
                for s in v.values:
                    names[k(s.decode("latin1"))] = s.decode("latin1")
            if isinstance(v, QbStruct) and v.members and all(
                    isinstance(m.value, QbArray) and m.value.elem in ("struct", "empty") for m in v.members):
                firsts = [m.value.values[0] for m in v.members if m.value.values]
                if firsts and any(f.get(K["LightChecksum"]) is not None or f.get(K["HousingChecksum"]) is not None
                                  for f in firsts):
                    snaps += [(m.name, m.value.values) for m in v.members]
    return snaps, names


def _record(light: Light, e: QbStruct | None, off: bool = False) -> bytes:
    """off: la instantanea no menciona esta luz -> apagada (como en los .snp de WoR, donde la mayoria de los
    registros de cada instantanea van con intensidad 0). Encenderla con el valor del nodo sobreilumina."""
    col, inten, spec = light.color, light.intensity, light.specular
    if off:
        inten = spec = 0.0
    a0, a1, hs, fd = light.atten_start, light.atten_end, light.hotspot, light.field_
    if e is not None:
        if e.get(K["r"]) is not None:
            col = tuple(_f(e.get(K[c])) / 255.0 for c in ("r", "g", "b"))
        if e.get(K["Intensity"]) is not None:
            inten = _f(e.get(K["Intensity"]))
        if e.get(K["SpecularIntensity"]) is not None:
            spec = _f(e.get(K["SpecularIntensity"]))
        for a, b, dst in (("AttenStart", "FarAttenStart", 0), ("AttenEnd", "FarAttenEnd", 1)):
            v = e.get(K[a], e.get(K[b]))
            if v is not None:
                if dst == 0:
                    a0 = _f(v)
                else:
                    a1 = _f(v)
        if e.get(K["Hotspot"]) is not None and light.kind not in (K["Ambient"], K["Point"]):
            hs = _f(e.get(K["Hotspot"]))
            fd = _f(e.get(K["Field"], 0))
    # WT da a sus luces Ambient/Direct alcances de 200-2000 m; WoR dibuja cada luz en el rectangulo de pantalla
    # que cubre su alcance, asi que con esos valores salen rectangulos gigantes de color (cambian con el
    # lightshow) y todo el escenario blanco. Se limitan al maximo que usan las zonas de WoR.
    cap = MAX_ATTEN.get(light.kind, MAX_ATTEN[None])
    if a1 > cap:
        a0 = min(a0, cap * a0 / a1) if a1 > 0 else a0
        a1 = cap
    return wor_snp.light_record(light.key, light.pos, light.quat, col, inten, spec, a0, a1, hs, fd)


def _state(snap_keys: list[int], processor: str | None, poor_key: int) -> QbStruct:
    def level(name):
        st = QbStruct()
        if processor:
            st.members.append(QbMember("qbkey", K["processor"], k(processor)))
        st.members.append(QbMember("array", K["snapshots"], QbArray("qbkey", list(snap_keys))))
        return QbMember("struct", K[name], st)
    poor = QbStruct([QbMember("qbkey", K["processor"], K["Poor_Generic"]),
                     QbMember("qbkey_s", K["snapshots"], poor_key)])
    return QbStruct([QbMember("struct", K["poor"], poor), level("medium"), level("good")])


def _fix_refs(v, remap: dict[int, int], valid: set[int]):
    """Cambia las claves de instantanea renombradas y deja solo las que existen en el banco."""
    if isinstance(v, QbStruct):
        for m in v.members:
            if m.name == K["snapshots"] and isinstance(m.value, QbArray) and m.value.elem == "qbkey":
                vals = [remap.get(x, x) for x in m.value.values]
                vals = [x for x in vals if x in valid] or [k(DEFAULT)]
                m.value = QbArray("qbkey", vals)
            elif m.kind == "qbkey" and m.value in remap:
                m.value = remap[m.value]
            else:
                _fix_refs(m.value, remap, valid)
    elif isinstance(v, QbArray):
        for x in v.values:
            _fix_refs(x, remap, valid)


def convert_zone(pak: bytes, zone: str, known_names: dict[int, str] | None = None) -> tuple[bytes | None, Report]:
    zl = zone.lower()
    rep = Report(zl)
    raw = pak
    pak, rep.meshes = prepare_zone(pak, zone)
    changed = pak != raw
    ents, last, first = wor_pak.read_pak(pak)
    if any(e.type == wor_snp.PAK_TYPE for e in ents):
        rep.skipped = "ya tiene banco de luces (.snp)"
        return (pak if changed else None), rep
    qbs, qb_ents = [], []
    for e in ents:
        if _is_qb(e.data):
            try:
                qbs.append(QbFile(e.data))
                qb_ents.append(e)
            except Exception:
                pass
    lights = _lights(qbs)
    if not lights:
        rep.skipped = "sin luces (LevelLight) en la zona"
        return (pak if changed else None), rep
    rep.lights = len(lights)
    by_key = {l.key: l for l in lights}
    wt, names = _wt_snapshots(qbs)
    names = {**(known_names or {}), **names}

    snaps, remap = [], {}
    for key, entries in wt:
        nm = names.get(key)
        if nm is None:
            nm = f"re_snap_{key:08x}"
            remap[key] = k(nm)
        per = {}
        for e in entries:
            lk = e.get(K["LightChecksum"])
            if lk is None:
                continue   # carcasas (conos volumetricos): no se convierten
            if lk in by_key:
                per[lk] = e
            else:
                rep.unmatched += 1
        snaps.append(wor_snp.Snapshot(nm, [_record(l, per.get(l.key), off=l.key not in per) for l in lights]))
    snaps.append(wor_snp.Snapshot(DEFAULT, [_record(l, None) for l in lights]))
    rep.snapshots = [s.name for s in snaps]
    valid = {s.key for s in snaps}
    rep.unmatched = rep.unmatched // max(1, len(wt)) if wt else 0

    # mapping
    k_map, k_poor = k(zl + "_lightshow_mapping"), k(zl + "_poor_snapshots")
    src_map, src_ent, has_poor = None, None, False
    for q, e in zip(qbs, qb_ents):
        for it in q.items:
            if it.name == k_map and isinstance(it.value, QbStruct):
                src_map, src_ent = copy.deepcopy(it.value), e
            if it.name == k_poor:
                has_poor = True
    if src_map is None:
        mapping = QbStruct()
        rep.mapping = "nuevo"
    else:
        mapping = src_map
        _fix_refs(mapping, remap, valid)
        rep.mapping = "de WT"
    present = {m.name for m in mapping.members}
    added = []
    for sec in SECTIONS:
        if k(sec) in present:
            continue
        donor = next((m for f in FALLBACK.get(sec, []) + ["exposition", "prelude", "Intro"]
                      for m in mapping.members if m.name == k(f) and isinstance(m.value, QbStruct)), None)
        val = copy.deepcopy(donor.value) if donor is not None else _state([k(DEFAULT)], PROCESSOR.get(sec), k_poor)
        mapping.members.append(QbMember("struct", k(sec), val))
        added.append(sec)
    if added and src_map is not None:
        rep.mapping += f" + {', '.join(added)}"

    new_qb_name = f"zones/{zl}/{zl}_re_lights.qb"
    q = QbFile(file_key=k(new_qb_name))
    q.header = struct.pack(">7I", 0, 28, 0x1C000000, 0, 0, 0, 0)
    q.items.append(QbItem("struct", k_map, mapping))
    if not has_poor:
        q.items.append(QbItem("array", k_poor, QbArray("qbkey", [k(DEFAULT)])))
    qb_bytes = q.build()

    # al principio del pak original, como en las zonas de WoR, sin recolocar el resto (ver wor_pak.prepend_entries)
    patch = {}
    if src_ent is not None:
        patch[src_ent.fullname] = _rename_item(src_ent.data, k_map, k(zl + "_lightshow_mapping_wt"))
    ctx = last.ctx if last is not None else k(zl)
    new = [wor_pak.PakEntry(QB_TYPE, ctx, k(new_qb_name), k(f"{zl}_re_lights"), 0, 0, qb_bytes, 32),
           wor_pak.PakEntry(wor_snp.PAK_TYPE, ctx, k(f"zones/{zl}/{zl}_snp.snp"), k(f"{zl}_snp"), 0, 0,
                            wor_snp.build(snaps), 32)]
    return wor_pak.prepend_entries(pak, new, patch), rep




# Tamano maximo (descomprimido) de un pak de zona importado. Al arrancar el motor reserva memoria para la zona
# mas grande de Download_Zones mirando solo el tamano del archivo (probado rellenando z_diner con ceros: 32 MB
# arranca, 34 MB cierra el juego al cargar la intro). La mayor de WoR (z_epicstage) mide 33,04 MB.
ZONE_MAX = 33_000_000


def crowd_billboards(zone: str) -> set[int]:
    """Sectores del publico lejano de las zonas de GHWT (<zona>_Crowd_Billboard_NN). Usan el material del cartel
    de publico de WoR (0xBEE2D097 en casi todas), al que WoR pone la textura de render de su publico 2D
    (<zona>_2D_crowd_models). Las zonas importadas no la tienen: el cartel sale blanco o con otras texturas de
    render (planos blancos que tapan la escena e imagenes de colores en el publico)."""
    zl = zone.lower()
    return {k(f"{zl}_{p}crowd_billboard_{i:02d}") for p in ("", "ven_") for i in range(1, 10)}


# Plantillas de material de WT que WoR dibuja como rectangulos gigantes de colores. 0x379BED00: los destellos
# que el lightshow enciende con la musica (<zona>_GFX_FX_SunFlare_NN de z_newyork, GFX_Flare_FlareN de diner,
# fairgrounds, garage, pub, military). Identificados en el juego ocultandolos en vivo (Invisible name=...).
HIDE_TEMPLATES = {0x379BED00}


# Publico dibujado: siluetas en una textura animada por cuadros, no el render del publico 2D.
PAINTED_CROWD = {0xF76185AD}


def hidden_at_start(pak: bytes) -> set[int]:
    """Sectores de nodos LevelGeometry sin CreatedAtStart en los NodeArray de la zona. En WT no se ven hasta que
    un script los crea (las pantallas del escenario de cada estado del lightshow, z_newyork_g_TK_screen_*, los
    destellos GFX_FX_SunFlare...); WoR dibuja todos los sectores de la escena, y salen todos a la vez como
    rectangulos gigantes de colores que cambian con la musica."""
    cls, geo, cas, nm = k("class"), k("levelgeometry"), k("createdatstart"), k("name")
    out = set()
    for e in wor_pak.read_pak(pak)[0]:
        if not _is_qb(e.data):
            continue
        try:
            q = QbFile(e.data)
        except Exception:
            continue
        for it in q.items:
            if not (isinstance(it.value, QbArray) and it.value.elem == "struct"):
                continue
            for node in it.value.values:
                if node.get(cls) != geo or node.get(nm) is None:
                    continue
                if not any(m.name == cas or (m.kind.startswith("qbkey") and m.value == cas) for m in node.members):
                    out.add(node.get(nm))
    return out


def prepare_zone(pak: bytes, zone: str = "") -> tuple[bytes, int]:
    """Deja un pak de zona de GHWT/customs en un estado que WoR puede cargar:
    - sin comprimir: un pak CHNK que no esta en compress.toc cierra el juego al cargarlo (sub_825AB308);
    - con las mallas (.scn/.skin/.mdl) de WT convertidas al formato de WoR (gh_scene.wt_to_wor). Sin
      convertir, WoR las lee con su disposicion: no se dibujan y las .skin corrompen la memoria;
    - compacto y por debajo de ZONE_MAX: si no cabe, sin los .wav (sonido ambiente de la zona).
    - sin los sectores que en WoR salen como planos gigantes (crowd_billboards y HIDE_TEMPLATES).
    Devuelve (pak, mallas convertidas)."""
    from gh_scene import blank_sectors, detect, layout, materials, sectors_using_templates, wt_to_wor
    hide = crowd_billboards(zone) if zone else set()
    d = wor_pak.dechnk(pak)
    mesh_types = {k(".scn"), k(".skin"), k(".mdl")}
    conv = {}
    off = 0
    while off + 32 <= len(d):
        t, o, size, _ctx, full = struct.unpack_from(">5I", d, off)
        if t in wor_pak.LAST_TYPES or (size == 0 and o == 0):
            break
        if t in mesh_types:
            data = d[off + o: off + o + size]
            if detect(data) == "wt":
                conv[full] = wt_to_wor(data)
        off += 32
    # los materiales pueden estar en otra escena del pak que la malla que los usa
    mat_tpl = {}
    for data in conv.values():
        mat_tpl.update({c: tpl for c, tpl, _ in materials(data, layout(data))})
    # el publico pintado en su propia textura si se ve bien (z_soundcheck, el menu de World Tour)
    for data in conv.values():
        hide -= sectors_using_templates(data, mat_tpl, PAINTED_CROWD)
    hide |= hidden_at_start(d)
    for data in conv.values():
        hide |= sectors_using_templates(data, mat_tpl, HIDE_TEMPLATES)
    conv = {full: blank_sectors(data, hide)[0] for full, data in conv.items()}
    out = wor_pak.compact_pak(d, conv)
    if len(out) > ZONE_MAX - 1_000_000:   # margen para las luces que se anaden despues
        out = wor_pak.compact_pak(d, conv, drop_types={k(".wav")})
    return out, len(conv)


def _rename_item(d: bytes, old: int, new: int) -> bytes:
    """Renombra un global de un QB cambiando solo la clave de su cabecera de item."""
    b = bytearray(d)
    for off in range(28, len(b) - 20, 4):
        typ, name = struct.unpack_from(">II", b, off)
        if name == old and (typ & 0xFFFF00FF) == 0x00200000:
            struct.pack_into(">I", b, off + 4, new)
            return bytes(b)
    raise ValueError("global no encontrado al renombrar")


def load_known_names(root: Path) -> dict[int, str]:
    """Nombres de instantanea conocidos (diccionarios de claves de GHWT y WoR del SDK)."""
    out = {}
    for f in ("ghwt_360_keys.txt", "ghwor_keys.txt"):
        p = root / "tools" / "ghsdk" / "SDKCode" / "Checksums" / f
        if not p.exists():
            continue
        for line in open(p, encoding="utf-8", errors="replace"):
            parts = line.rstrip("\n").split(" ", 1)
            if len(parts) == 2 and parts[1].isascii() and " " not in parts[1]:
                try:
                    out.setdefault(int(parts[0], 16), parts[1])
                except ValueError:
                    pass
    return out
