"""Convierte canciones custom de GHWT:DE (carpetas con song.ini) en canciones NUEVAS de Warriors of Rock.

Cada una recibe su nombre interno (wtde_<checksum>) y su carpeta, re-wor/mods/songs/customs/<cancion>/ (formato en
re-wor/mods/songs/LEEME.md). La lista y los textos los pone el juego al arrancar (re-wor/src/mods/song_packages.cpp).
Todo lo que en el PAK de una cancion vanilla depende de su NOMBRE se renombra (items <nombre>_xxx,
songs/<nombre>.*, <nombre>_rms.qd); la curva de volumen _rms se calcula del audio de la custom.

convierte() la usan tambien convert_ghwt.py (canciones del disco) y las herramientas que aun escriben la lista en un mod
(patch_qb_pab, patch_qs: register_song.py y universal_mod_converter.py).

Uso:  python build_customs.py <carpeta_con_customs> [...] [--out <carpeta de canciones>] [--assets <assets>] [--force]
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import re
import struct
import sys
import zlib
from pathlib import Path

from fsb_crypto import load_key_table, wor_decrypt, wor_encrypt, wt_decrypt_file
from qb_io import QbArray, QbFile, QbItem, QbMember, QbStruct
from wor_pak import chnk, dechnk, read_pak, write_pak
import anim_origen
from song_package import (Cancion, busca, carpeta, escribe, escribe_estado, lee_estado, repetida,
                          motivo_editada)
from wor_song import build_replacement_pak
from wt_song import find_songs, load_chart

BS = "\\"
TEMPLATE = "lasso"          # cancion vanilla que aporta la estructura (loops de banda, pak, etc.)
PREFIX = "wtde_"
VERSION = 15                # sube si cambia el formato de salida (fuerza reconversion)

K_PROPS = 0x150A123B        # gh6_songlist_props
K_LIST = 0xD9B0FFBE         # gh6_songlist
# Lista de DLC del juego (vacia en el disco). La partida NO depende de ella (gh6_songlist si: un registro
# por cancion, y si esa lista cambia el juego da la partida por corrupta), pero el menu solo muestra sus
# canciones si el juego encuentra el paquete DLC instalado, y este port aun no enumera DLC. Por eso las
# customs siguen yendo a gh6_songlist (ver wormod/saves.py para proteger la partida).
K_DLC_PROPS = 0xF3A94A45    # gh6_dlc_songlist_props
K_DLC_LIST = 0xE2458F2A     # gh6_dlc_songlist
M_CHECKSUM = 0x21902065
M_NAME = 0xA1DC81F9
M_TITLE = 0xD4C98794
M_ARTIST = 0xFEA66978
M_YEAR = 0x447D8CC8
M_DURATION = 0x79A07F3F

# Sufijos de items <cancion>_xxx en los QB de una cancion de WoR.
ITEM_SUFFIXES = ["anim_notes", "anim", "drums_notes", "scripts", "cameras_notes", "cameras", "performance",
                 "crowd_notes", "crowd", "lightshow_notes", "lightshow", "facial", "scriptevents",
                 "song_scripts", "facial_notes", "lyrics", "markers", "guitar_markers", "vocals_markers",
                 "localized_strings"]
FILE_SUFFIXES = [".mid.qb", ".mid.qs", ".note", ".perf"]


def qbkey(s: str) -> int:
    return (~zlib.crc32(s.lower().encode())) & 0xFFFFFFFF


def qskey(text: str) -> int:
    return (~zlib.crc32(text.encode("utf-16-le"))) & 0xFFFFFFFF


def _load(p: Path) -> bytes:
    d = p.read_bytes()
    return dechnk(d) if d[:4] == b"CHNK" else d


def internal_name(checksum: str) -> str:
    return PREFIX + re.sub(r"[^a-z0-9]", "", checksum.lower())


# --------------------------------------------------------------------------- pak de cancion
# El .qb de una cancion con <cancion>_scriptevents (loops de banda, clips) se llama
# <prefijo><cancion><12 caracteres>. El texto exacto no aparece en el juego, pero como CRC32 es
# lineal, el prefijo y el sufijo se despejan de las 94 canciones vanilla (prediccion verificada
# 47/47 en canciones no usadas para calcularlo). Con otro nombre el juego no ejecuta esos eventos:
# banda en pose T al empezar, sin clips.
_SE_V, _SE_C, _SE_SUFFIX_LEN = 0xD7B8542F, 0x44020422, 12


def scriptevents_qb_key(name: str) -> int:
    def lin(n: int, x: int) -> int:
        return zlib.crc32(bytes(n), x) ^ zlib.crc32(bytes(n), 0)
    h = zlib.crc32(name.lower().encode(), 0)
    return (~(lin(_SE_SUFFIX_LEN, lin(len(name), _SE_V) ^ h) ^ _SE_C)) & 0xFFFFFFFF


# El .perf tiene, ademas de las camaras, 4 secciones (una por musico) con las animaciones que el juego
# precarga del archivo de loops antes de empezar. Se llaman <prefijo del musico><cancion>; el prefijo
# tampoco aparece como texto, se despejo igual (47/47). Si no se renombran, la cancion suelta sigue
# usando las de la plantilla: el juego no las encuentra, no precarga los loops y el musico queda en
# pose T o tieso hasta que algun clip lo mueve.
PERF_SECTION_STATES = (0x7F1D1A34, 0xC43C34DE, 0xC71C04B4, 0x9C21B1E5)


def perf_section_key(song: str, index: int) -> int:
    return (~zlib.crc32(song.lower().encode(), PERF_SECTION_STATES[index])) & 0xFFFFFFFF


def rename_perf_sections(data: bytes, old: str, new: str) -> bytes:
    smap = {perf_section_key(old, i): perf_section_key(new, i) for i in range(4)}
    d = bytearray(data)
    count, off = struct.unpack_from(">I", d, 8)[0], 0x1C
    k_cam = qbkey("gh5_camera_note")
    for _ in range(count):
        name, n, typ = struct.unpack_from(">III", d, off)
        if name in smap:
            struct.pack_into(">I", d, off, smap[name])
        off += 12 + n * (7 if typ == k_cam else 1000)
    return bytes(d)


def rename_song_pak(pak: bytes, old: str, new: str) -> bytes:
    """Cambia todas las claves que dependen del nombre de la cancion (rutas, contexto, items)."""
    entries, last, first = read_pak(pak)
    kmap = {qbkey(f"songs{BS}{old}{s}"): qbkey(f"songs{BS}{new}{s}") for s in FILE_SUFFIXES}
    kmap[qbkey(old)] = qbkey(new)
    imap = {qbkey(f"{old}_{s}"): qbkey(f"{new}_{s}") for s in ITEM_SUFFIXES}
    kmap[qbkey(f"songs{BS}{old}_rms.qd")] = qbkey(f"songs{BS}{new}_rms.qd")
    kmap[qbkey(f"{old}_rms")] = qbkey(f"{new}_rms")
    k_qb = qbkey(".qb")
    for i, e in enumerate(entries):
        if e.type == k_qb and e.fullname not in kmap:
            if e.fullname == scriptevents_qb_key(old):
                kmap[e.fullname] = scriptevents_qb_key(new)
            else:
                kmap[e.fullname] = qbkey(f"songs{BS}{new}_extra{i}.qb")
        e.fullname = kmap.get(e.fullname, e.fullname)
        e.name = kmap.get(e.name, e.name)
        e.ctx = kmap.get(e.ctx, e.ctx)
        e.parent = kmap.get(e.parent, e.parent)
        if e.type == k_qb:
            q = QbFile(e.data)
            for it in q.items:
                it.name = imap.get(it.name, it.name)
            q.file_key = e.fullname
            e.data = q.build()
        elif e.type in (qbkey(".note"), qbkey(".perf")) and len(e.data) >= 8:
            if struct.unpack_from(">I", e.data, 4)[0] == qbkey(old):
                d = bytearray(e.data)
                struct.pack_into(">I", d, 4, qbkey(new))
                e.data = bytes(d)
            if e.type == qbkey(".perf"):
                e.data = rename_perf_sections(e.data, old, new)
    if last is not None:
        last.ctx = kmap.get(last.ctx, last.ctx)
    return write_pak(entries, header_area=first, last=last)


# --------------------------------------------------------------------------- qb.pak / qb.pab
def _pak_index(pak: bytes):
    out = []
    o = 0
    while o + 32 <= len(pak):
        f = list(struct.unpack_from(">8I", pak, o))
        out.append(f)
        if f[0] == 0x2CB3EF3B:
            break
        o += 32
    return out


def pak_base(out: Path, assets: Path, rel: str) -> Path:
    """Carpeta raiz (con data/) de la que partir para parchear data/pak/<rel>.

    Si el mod ya tiene ese archivo se parte del mod, no del juego base: las canciones que metio otra
    herramienta (build_customs, convert_ghwt) o una ejecucion anterior siguen en la lista, en el mismo orden.
    Partir del juego base las quitaria de gh6_songlist, y si esa lista cambia la partida queda corrupta."""
    return out if (out / "data" / "pak" / rel).exists() else assets


def song_list(root: Path, list_key: int = K_LIST) -> list[int]:
    """Claves de gh6_songlist en <root>/data/pak/qb.pab.xen, en orden."""
    pak = _load(root / "data" / "pak" / "qb.pak.xen")
    pab = _load(root / "data" / "pak" / "qb.pab.xen")
    for f in _pak_index(pak)[:-1]:
        data = pab[f[1]:f[1] + f[2]]
        if list_key.to_bytes(4, "big") in data:
            q = QbFile(data)
            it = q.find(list_key)
            if it is not None:
                return list(it.value.values) if it.value.elem != "empty" else []
    return []


def backup_save(root: Path, motivo: str) -> Path | None:
    """Copia re-wor/user (la partida) a re-wor/user_backups/<fecha>_<motivo> antes de cambiar la lista.
    Sin los DLC (carpetas 00000002, como hace el juego en BackupSave): ocupan gigas y no cambian; con ellos cada
    copia pesaba ~2,5 GB y llenaron el disco."""
    import shutil
    import time
    user = root / "re-wor" / "user"
    if not user.is_dir():
        return None
    dst = root / "re-wor" / "user_backups" / f"{time.strftime('%Y%m%d_%H%M%S')}_{motivo}"
    shutil.copytree(user, dst, ignore=lambda _d, names: [n for n in names if n == "00000002"])
    return dst


def guard_song_list(root: Path, base: Path, names: list[str], motivo: str) -> None:
    """Si van a entrar canciones nuevas en gh6_songlist, guarda antes una copia de la partida."""
    have = set(song_list(base))
    nuevas = [n for n in names if qbkey(n) not in have]
    if not nuevas:
        return
    dst = backup_save(root, motivo)
    if dst:
        print(f"{len(nuevas)} cancion(es) nuevas en la lista: copia de la partida en {dst}")


def patch_qb_pab(assets: Path, new_entries: list[QbStruct], names: list[str],
                 props_key: int = K_PROPS, list_key: int = K_LIST) -> tuple[bytes, bytes]:
    pak = bytearray(_load(assets / "data" / "pak" / "qb.pak.xen"))
    pab = _load(assets / "data" / "pak" / "qb.pab.xen")
    idx = _pak_index(pak)
    target = None
    for i, f in enumerate(idx[:-1]):
        data = pab[f[1]:f[1] + f[2]]
        if props_key.to_bytes(4, "big") in data:
            q = QbFile(data)
            if q.find(props_key) is not None and q.find(list_key) is not None:
                target = (i, q)
                break
    if target is None:
        raise RuntimeError(f"no se encontro la lista {list_key:08x} en qb.pab")
    i, q = target
    props = q.find(props_key).value
    lst = q.find(list_key).value
    if lst.elem == "empty":  # la lista de DLC viene vacia en el disco
        lst.elem = "qbkey"
    have = {m.name for m in props.members}
    for st, name in zip(new_entries, names):
        key = qbkey(name)
        props.members = [m for m in props.members if m.name != key]
        from qb_io import QbMember
        props.members.append(QbMember("struct", key, st))
        if key not in lst.values:
            lst.values.append(key)
    _ = have
    new_data = q.build()
    old_off, old_size = idx[i][1], idx[i][2]
    end_old = old_off + old_size
    end_new = old_off + len(new_data)
    delta = (max(0, end_new - end_old) + 0xFFF) & ~0xFFF
    out = bytearray(pab[:old_off]) + new_data
    out += bytes(end_old + delta - len(out)) if end_old + delta > len(out) else b""
    out = out[:end_old + delta]
    out += pab[end_old:]
    struct.pack_into(">I", pak, i * 32 + 8, len(new_data))
    for j, f in enumerate(idx):
        if j != i and f[1] >= end_old and f[0] != 0x2CB3EF3B:
            struct.pack_into(">I", pak, j * 32 + 4, f[1] + delta)
    return bytes(pak), bytes(out)


def _replace_qb(pak: bytearray, pab: bytes, idx, i: int, new_data: bytes) -> bytes:
    """Sustituye el QB i de qb.pab moviendo los siguientes un multiplo de 0x1000 (como patch_qb_pab)."""
    old_off, old_size = idx[i][1], idx[i][2]
    end_old = old_off + old_size
    end_new = old_off + len(new_data)
    delta = (max(0, end_new - end_old) + 0xFFF) & ~0xFFF
    out = bytearray(pab[:old_off]) + new_data
    out += bytes(end_old + delta - len(out)) if end_old + delta > len(out) else b""
    out = out[:end_old + delta]
    out += pab[end_old:]
    struct.pack_into(">I", pak, i * 32 + 8, len(new_data))
    for j, f in enumerate(idx):
        # la fila .last tambien: su offset es el final de los datos y el motor lo usa como tamano del qb.pab
        if j != i and f[1] >= end_old:
            struct.pack_into(">I", pak, j * 32 + 4, f[1] + delta)
    return bytes(out)


def repack_qb(pak: bytes, pab: bytes) -> tuple[bytes, bytes]:
    """Reempaqueta qb.pab como el disco: cada QB seguido, alineado a 32, la fila .last en el final de los datos
    y el archivo completado a 0x1000. Quita los huecos que dejan los parches (_replace_qb mueve en 0x1000)."""
    pak = bytearray(pak)
    idx = _pak_index(pak)
    order = sorted(range(len(idx) - 1), key=lambda j: idx[j][1])
    out = bytearray()
    for j in order:
        f = idx[j]
        out += bytes((-len(out)) % 32)
        struct.pack_into(">I", pak, j * 32 + 4, len(out))
        out += pab[f[1]:f[1] + f[2]]
    out += bytes((-len(out)) % 32)
    last = len(idx) - 1
    if idx[last][0] != 0x2CB3EF3B:
        raise RuntimeError("qb.pak sin fila .last")
    struct.pack_into(">I", pak, last * 32 + 4, len(out))
    out += bytes([0xAB]) * 4 + bytes(12)           # cola de la fila .last, como en el disco
    out += bytes([0xAB]) * ((-len(out)) % 0x1000)
    return bytes(pak), bytes(out)


K_GHZONES = qbkey("GHZones")
K_DOWNLOAD_ZONES = qbkey("Download_Zones")


def patch_download_zones(root: Path, zones: list[str]) -> tuple[bytes, bytes]:
    """Pone las zonas importadas en Download_Zones (qb.pab de <root>).

    GHZones incluye $Download_Zones y el motor lo lee al arrancar (memory_create_zone_maps), antes que los
    scripts de re-wor: es la unica forma de que el mapa "zones" de PakMan abra zones/<zona>.pak.xen sin
    rehacerlo en marcha (eso crashea si hay un escenario cargado). Cada zona copia la entrada de Z_Studio
    con $Z_NoBudget_Zone_Params, como Z_GH6Intro: con presupuesto, 15 zonas mas ya cierran el juego al arrancar. Reemplaza el contenido entero: es idempotente."""
    import copy as _copy
    from qb_io import QbMember, QbStruct
    pak = bytearray(_load(root / "data" / "pak" / "qb.pak.xen"))
    pab = _load(root / "data" / "pak" / "qb.pab.xen")
    idx = _pak_index(pak)
    tmpl = target = None
    for i, f in enumerate(idx[:-1]):
        data = pab[f[1]:f[1] + f[2]]
        if K_GHZONES.to_bytes(4, "big") in data and tmpl is None:
            it = QbFile(data).find(K_GHZONES)
            if it is not None:
                tmpl = next(m.value for m in it.value.members if m.name == qbkey("Z_Studio"))
        if K_DOWNLOAD_ZONES.to_bytes(4, "big") in data and target is None:
            q = QbFile(data)
            if q.find(K_DOWNLOAD_ZONES) is not None:
                target = (i, q)
    if tmpl is None or target is None:
        raise RuntimeError("no se encontraron GHZones/Download_Zones en qb.pab")
    i, q = target
    members = []
    for z in zones:
        st = _copy.deepcopy(tmpl)
        for m in st.members:
            if m.kind == "string":
                m.value = z.encode()
            elif m.kind == "qbkey_s":   # $Common_GH_Zone_Params -> $Z_NoBudget_Zone_Params (como Z_GH6Intro):
                m.value = qbkey("Z_NoBudget_Zone_Params")   # con presupuesto, cada zona reserva memoria al arrancar
        members.append(QbMember("struct", qbkey(z), st))
    q.find(K_DOWNLOAD_ZONES).value = QbStruct(members)
    new_pab = _replace_qb(pak, pab, idx, i, q.build())   # actualiza pak (tamanos/offsets)
    return bytes(pak), new_pab


K_PROFILES_LOCKED = qbkey("Preset_Musician_Profiles_Locked")
K_PROFILES_GHROCKERS = qbkey("Preset_Musician_Profiles_GHRockers")


def patch_locked_profiles(pak: bytes, pab: bytes, profiles: list[dict], drop: set[int],
                          assets: Path) -> tuple[bytes, bytes]:
    """Anade personajes importados a Preset_Musician_Profiles_Locked (qb.pab).

    El juego registra sus perfiles al arrancar (register_initial_character_profiles), antes que los scripts
    de re-wor; registrarlos despues no sirve (CharacterProfileRegister guarda un puntero al perfil o lo
    empaqueta sin allowed_parts) y la lista de rockeros no los muestra. "Locked" es de tipo constante: no va
    a la partida. Cada perfil copia la ficha de un rocker masculino o femenino de WoR (instrumentos, mic...)
    con su cuerpo (CAS_Full_Body). profiles: [{id, name, female, desc_id}]. drop: claves de nombre que se
    quitan antes (importados de una ejecucion anterior): es idempotente."""
    import copy as _copy
    from qb_io import QbMember, QbStruct
    pak = bytearray(pak)
    idx = _pak_index(pak)
    tmpl = {}
    target = None
    for i, f in enumerate(idx[:-1]):
        data = pab[f[1]:f[1] + f[2]]
        if K_PROFILES_GHROCKERS.to_bytes(4, "big") in data and not tmpl:
            it = QbFile(data).find(K_PROFILES_GHROCKERS)
            if it is not None:
                for st in it.value.values:
                    n = st.get(qbkey("name"))
                    if n == qbkey("GH_Rocker_Johnny"):
                        tmpl[0] = st
                    elif n == qbkey("GH_Rocker_Judy"):
                        tmpl[1] = st
        if K_PROFILES_LOCKED.to_bytes(4, "big") in data and target is None:
            q = QbFile(data)
            if q.find(K_PROFILES_LOCKED) is not None:
                target = (i, q)
    if len(tmpl) < 2 or target is None:
        raise RuntimeError("no se encontraron los perfiles de WoR en qb.pab")
    i, q = target
    arr = q.find(K_PROFILES_LOCKED).value
    arr.values = [st for st in arr.values if st.get(qbkey("name")) not in drop]
    extra = {qbkey(imported_profiles_array(k)) for k in range(MAX_IMPORTED_ARRAYS)}
    q.items = [it for it in q.items if it.name not in extra]
    new_values = []
    for pr in profiles:
        st = _copy.deepcopy(tmpl[1 if pr["female"] else 0])
        for m in st.members:
            if m.name == qbkey("name"):
                m.value = qbkey(pr["id"])
            elif m.name == qbkey("appearance"):
                for a in m.value.members:
                    if a.name == qbkey("CAS_Full_Body"):
                        for x in a.value.members:
                            if x.name == qbkey("desc_id"):
                                x.value = qbkey(pr["desc_id"])
        # no_random_pick: la banda de fondo (modo demo) y los huecos al azar no eligen importados
        st.members.append(QbMember("qbkey", 0, qbkey("no_random_pick")))
        new_values.append(st)
    # CharacterProfileRegister copia cada tabla a un bufer fijo de 64 perfiles en la pila, sin comprobar el
    # limite: con mas, pisa la pila y el juego se cierra al arrancar (sub_821CF258). Locked ya trae 54, asi que
    # los importados van en tablas propias de hasta 64 que register_initial_character_profiles registra aparte.
    names = []
    for k in range(0, len(new_values), PROFILES_PER_REGISTER):
        if len(names) == MAX_IMPORTED_ARRAYS:
            raise RuntimeError(f"demasiados personajes importados (maximo {MAX_IMPORTED_ARRAYS * PROFILES_PER_REGISTER})")
        names.append(imported_profiles_array(len(names)))
        q.items.append(QbItem("array", qbkey(names[-1]), QbArray(arr.elem, new_values[k:k + PROFILES_PER_REGISTER])))
    pab = _replace_qb(pak, pab, idx, i, q.build())
    return _patch_profile_register(bytes(pak), pab, names, assets)


PROFILES_PER_REGISTER = 64
MAX_IMPORTED_ARRAYS = 8
K_REGISTER_INITIAL = qbkey("register_initial_character_profiles")


def imported_profiles_array(k: int) -> str:
    return f"Preset_Musician_Profiles_re_imp_{k}"


def _script_tokens(code: bytes) -> list[tuple[int, int]]:
    """(posicion, opcode) de cada token de un script QB de WoR."""
    toks = []
    i = 0
    while i < len(code):
        o = code[i]
        toks.append((i, o))
        i += 1
        if o in (0x16, 0x17, 0x1A, 0x4E):
            i += 4
        elif o in (0x1B, 0x4C):
            i += 4 + struct.unpack_from("<I", code, i)[0]
        elif o == 0x1E:
            i += 12
        elif o == 0x1F:
            i += 8
        elif o in (0x47, 0x48, 0x49):
            i += 2
        elif o == 0x27:
            i += 4
        elif o == 0x4A:
            n = struct.unpack_from("<H", code, i)[0]
            i = ((i + 2 + 3) & ~3) + n
        elif o == 0x40:
            n = struct.unpack_from("<I", code, i)[0]
            i += 4 + n * 6
    return toks


def _lzss(src: bytes, outlen: int) -> bytes:
    win = bytearray(4096)
    r, out, i, flags = 4078, bytearray(), 0, 0
    while i < len(src) and len(out) < outlen:
        flags >>= 1
        if not flags & 0x100:
            flags = src[i] | 0xFF00
            i += 1
        if flags & 1:
            c = src[i]
            i += 1
            out.append(c)
            win[r] = c
            r = (r + 1) & 4095
        else:
            a, b = src[i], src[i + 1]
            i += 2
            pos, ln = a | ((b & 0xF0) << 4), (b & 0x0F) + 3
            for k in range(ln):
                c = win[(pos + k) & 4095]
                out.append(c)
                win[r] = c
                r = (r + 1) & 4095
    return bytes(out)


def _patch_profile_register(pak: bytes, pab: bytes, names: list[str], assets: Path) -> tuple[bytes, bytes]:
    """register_initial_character_profiles registra tambien las tablas `names` (como Locked: constante,
    categoria locked) y las suma al total de perfiles (CharacterProfileInit). Parte siempre del script del
    juego base, asi que es idempotente."""
    pak = bytearray(pak)
    idx = _pak_index(pak)
    base_pak = _load(assets / "data" / "pak" / "qb.pak.xen")
    base_pab = _load(assets / "data" / "pak" / "qb.pab.xen")
    pat = K_REGISTER_INITIAL.to_bytes(4, "big")
    found = None
    for i, f in enumerate(_pak_index(base_pak)[:-1]):
        data = base_pab[f[1]:f[1] + f[2]]
        if pat in data:
            it = QbFile(data).find(K_REGISTER_INITIAL)
            if it is not None:
                found = (f[4], it.value)
                break
    if found is None:
        raise RuntimeError("register_initial_character_profiles no esta en el qb.pab del juego")
    crc, dec, comp = struct.unpack_from(">III", found[1], 0)
    code = bytearray(found[1][12:12 + comp] if dec == comp else _lzss(found[1][12:12 + comp], dec))
    if names:
        locked = K_PROFILES_LOCKED.to_bytes(4, "big")
        toks = _script_tokens(code)
        lines = [k for k, (_, o) in enumerate(toks) if o == 0x01] + [len(toks)]
        starts = [toks[k][0] if k < len(toks) else len(code) for k in lines]
        blocks = []   # (inicio, fin) de las lineas con Locked: GetArraySize (+ la suma siguiente) y el registro
        for a, b, nxt in zip(starts, starts[1:], starts[2:] + [len(code)]):
            seg = bytes(code[a:b])
            if locked in seg:
                getsize = qbkey("GetArraySize").to_bytes(4, "little") in seg
                blocks.append((a, nxt if getsize else b))
        if len(blocks) != 2:
            raise RuntimeError(f"register_initial_character_profiles: {len(blocks)} lineas con Locked (se esperaban 2)")
        jumps = [(p, o) for p, o in _script_tokens(code) if o in (0x47, 0x48, 0x49, 0x27)]
        for a, b in reversed(blocks):
            seg = bytes(code[a:b])
            ins = bytearray(b"" * ((-len(seg)) % 4))   # lineas vacias: la copia queda con la misma alineacion
            for n in names:
                ins += seg.replace(locked, qbkey(n).to_bytes(4, "big"))
            for p, o in jumps:
                if o == 0x27:
                    if p < b <= p + 1 + struct.unpack_from("<H", code, p + 1)[0]:
                        raise RuntimeError("register_initial_character_profiles: elseif sobre la insercion")
                    continue
                off = struct.unpack_from("<H", code, p + 1)[0]
                if p < b <= p + 1 + off:
                    struct.pack_into("<H", code, p + 1, off + len(ins))
            code[b:b] = ins
    value = struct.pack(">III", crc, len(code), len(code)) + bytes(code) + bytes((-len(code)) % 4)
    for i, f in enumerate(idx[:-1]):
        data = pab[f[1]:f[1] + f[2]]
        if f[4] == found[0] and pat in data:
            q = QbFile(data)
            it = q.find(K_REGISTER_INITIAL)
            if it is not None:
                it.value = value
                pab = _replace_qb(pak, pab, idx, i, q.build())
                return bytes(pak), pab
    raise RuntimeError("register_initial_character_profiles no esta en el qb.pab del mod")


K_CAS_FULL_BODY = qbkey("CAS_Full_Body")


def patch_full_bodies(pak: bytes, pab: bytes, bodies: list[dict], drop: set[int]) -> tuple[bytes, bytes]:
    """Anade cuerpos importados a CAS_Full_Body (qb.pab). Como los perfiles, el juego lee esa tabla al
    arrancar: un cuerpo anadido despues con Change no se dibuja (personaje invisible). Cada cuerpo copia la
    entrada de un cuerpo de WoR de malla unica (Skeleton / BoneMan_Female) con su desc_id y su malla.
    bodies: [{desc_id, mesh, female}]. drop: desc_id que se quitan antes (idempotente)."""
    import copy as _copy
    pak = bytearray(pak)
    idx = _pak_index(pak)
    for i, f in enumerate(idx[:-1]):
        data = pab[f[1]:f[1] + f[2]]
        if K_CAS_FULL_BODY.to_bytes(4, "big") not in data:
            continue
        try:
            q = QbFile(data)
            it = q.find(K_CAS_FULL_BODY)
        except Exception:
            continue
        if it is None or not hasattr(it.value, "values"):
            continue
        arr = it.value
        tmpl = {}
        by_desc = {st.get(qbkey("desc_id")): st for st in arr.values}
        for st in arr.values:
            d = st.get(qbkey("desc_id"))
            if d == qbkey("Skeleton"):
                tmpl[0] = st
            elif d == qbkey("BoneMan_Female"):
                tmpl[1] = st
        if len(tmpl) < 2:
            continue
        arr.values = [st for st in arr.values if st.get(qbkey("desc_id")) not in drop]
        for b in bodies:
            if b.get("reuse"):   # ocupa la entrada de un cuerpo existente (mismo desc_id y posicion)
                pos = next(j for j, st in enumerate(arr.values) if st.get(qbkey("desc_id")) == qbkey(b["reuse"]))
                st = _copy.deepcopy(tmpl[1 if b["female"] else 0])
                for m in st.members:
                    if m.name == qbkey("desc_id"):
                        m.value = qbkey(b["reuse"])
                    elif m.name == qbkey("mesh"):
                        m.value = qbkey(b["mesh"].replace("/", "\\"))   # el juego guarda la ruta con barras invertidas
                arr.values[pos] = st
                continue
            src = by_desc.get(qbkey(b["template"])) if b.get("template") else None
            st = _copy.deepcopy(src if src is not None else tmpl[1 if b["female"] else 0])
            path_key = lambda x: qbkey(x.replace("/", "\\"))
            for m in st.members:
                if b.get("skeleton") and m.name == qbkey("skeleton_id"):
                    m.value = qbkey(b["skeleton_id"])     # nombre propio: solo se usa en CAS_Full_Body
                elif b.get("skeleton") and m.name == qbkey("body_skeleton"):
                    m.value = path_key(b["skeleton"])
                elif b.get("skeleton") and m.name == qbkey("body_skeleton2"):
                    m.value = path_key(b["skeleton2"])
                elif m.name == qbkey("desc_id"):
                    m.value = qbkey(b["desc_id"])
                elif m.name == qbkey("mesh"):
                    m.value = qbkey(b["mesh"].replace("/", "\\"))   # el juego guarda la ruta con barras invertidas
            arr.values.append(st)
        new_pab = _replace_qb(pak, pab, idx, i, q.build())
        return bytes(pak), new_pab
    raise RuntimeError("no se encontro CAS_Full_Body en qb.pab")


K_COMPRESSION_16 = qbkey("WriteToBuffer_CompressionLookupTable_16")


def patch_compression_table(pak: bytes, pab: bytes, names: list[str], drop: set[int]) -> tuple[bytes, bytes]:
    """Anade claves a WriteToBuffer_CompressionLookupTable_16 (qb.pab). El juego guarda el aspecto de cada
    personaje (partida, banda) como indices de esa tabla: un desc_id de CAS que no este en ella no se puede
    escribir y el juego se cierra en cuanto carga al personaje. Se anaden al final para no mover los indices
    que ya usa la partida; drop: claves anadidas por una ejecucion anterior (se quitan antes)."""
    pak = bytearray(pak)
    idx = _pak_index(pak)
    for i, f in enumerate(idx[:-1]):
        data = pab[f[1]:f[1] + f[2]]
        if K_COMPRESSION_16.to_bytes(4, "big") not in data:
            continue
        q = QbFile(data)
        it = q.find(K_COMPRESSION_16)
        if it is None:
            continue
        vals = [v for v in it.value.values if v not in drop]
        for n in names:
            if qbkey(n) not in vals:
                vals.append(qbkey(n))
        if len(vals) > 0xFFFF:
            raise RuntimeError("WriteToBuffer_CompressionLookupTable_16 llena")
        it.value.values = vals
        new_pab = _replace_qb(pak, pab, idx, i, q.build())
        return bytes(pak), new_pab
    raise RuntimeError("no se encontro WriteToBuffer_CompressionLookupTable_16 en qb.pab")


# --------------------------------------------------------------------------- textos (qs)
QS_FILES = ["qs.pak.xen", "qs_f.pak.xen", "qs_g.pak.xen", "qs_i.pak.xen", "qs_s.pak.xen"]


def patch_qs(path: Path, lines: list[str]) -> bytes:
    entries, last, first = read_pak(_load(path))
    anchor = '"' + BS + 'LLasso"'
    for e in entries:
        if len(e.data) < 64 or e.data[:2] != b"\xff\xfe":
            continue
        txt = e.data[2:].decode("utf-16-le", "ignore")
        if anchor not in txt:
            continue
        body = txt.rstrip("\n")
        existing = set(body.split("\n"))
        add = [ln for ln in lines if ln not in existing]
        txt = body + "\n" + "\n".join(add) + "\n\n"
        e.data = b"\xff\xfe" + txt.encode("utf-16-le")
        break
    return chnk(write_pak(entries, header_area=first, last=last))


# --------------------------------------------------------------------------- songstat
def patch_songstat(assets: Path, names: list[str]) -> bytes:
    """Anade songs/<nombre>.stat (copia del de la plantilla con el nombre cambiado) para cada custom."""
    entries, last, first = read_pak(_load(assets / "data" / "pak" / "songstat.pak.xen"))
    tmpl = next(e for e in entries if e.fullname == qbkey(f"songs{BS}{TEMPLATE}.stat"))
    have = {e.fullname for e in entries}
    for n in names:
        full = qbkey(f"songs{BS}{n}.stat")
        if full in have:
            continue
        e = copy.copy(tmpl)
        e.fullname, e.name = full, qbkey(n)
        d = bytearray(tmpl.data)
        if struct.unpack_from(">I", d, 4)[0] == qbkey(TEMPLATE):
            struct.pack_into(">I", d, 4, qbkey(n))
        e.data = bytes(d)
        entries.append(e)
    return chnk(write_pak(entries, header_area=first, last=last))


# --------------------------------------------------------------------------- volumen (_rms.qd)
def set_rms(pak: bytes, name: str, song) -> tuple[bytes, str]:
    """Sustituye la curva de volumen de la plantilla por la del audio de la custom."""
    from audio_rms import build_qd, read_qd, rms_curve
    entries, last, first = read_pak(pak)
    e = next((x for x in entries if x.fullname == qbkey(f"songs{BS}{name}_rms.qd")), None)
    if e is None:
        return pak, "sin _rms"
    try:
        fsbs = [wt_decrypt_file(str(song.audio[k])) for k in ("1", "2", "3") if k in song.audio]
        vals, how = rms_curve(fsbs), "audio"
    except Exception as ex:  # sin decodificador: curva de la plantilla
        vals, how = [], f"plantilla ({ex.__class__.__name__})"
    if not vals:
        vals = read_qd(e.data)
    e.data = build_qd(name, vals)
    return write_pak(entries, header_area=first, last=last), how


# --------------------------------------------------------------------------- audio
def build_audio(song, name: str, assets: Path, table: bytes, out_music: Path) -> None:
    out_music.mkdir(parents=True, exist_ok=True)
    for k in ("1", "2", "3", "preview"):
        src = song.audio.get(k) or song.audio.get("1")
        van = (assets / "data" / "music" / f"{TEMPLATE}_{k}.fsb.xen").read_bytes()
        _, trailer = wor_decrypt(van, table)
        fsb = wt_decrypt_file(str(src))
        (out_music / f"{name}_{k}.fsb.xen").write_bytes(wor_encrypt(fsb, table, trailer))


# --------------------------------------------------------------------------- principal
def _escape(s: str) -> str:
    return s.replace('"', "'").replace("\n", " ").strip()


def props_entry(template: QbStruct, name: str, song, duration_s: int) -> tuple[QbStruct, list[str]]:
    st = copy.deepcopy(template)
    title = BS + "L" + _escape(song.title or song.name)
    artist = BS + "L" + _escape(song.artist or "")
    lines = []
    for m in st.members:
        if m.name == M_CHECKSUM:
            m.value = qbkey(name)
        elif m.name == M_NAME:
            m.value = name.encode()
        elif m.name == M_TITLE:
            m.value = qskey(title)
        elif m.name == M_ARTIST:
            m.value = qskey(artist)
        elif m.name == M_YEAR and str(song.year).strip().isdigit():
            m.value = int(str(song.year).strip())
        elif m.name == M_DURATION and duration_s > 0:
            m.value = duration_s
    lines.append(f'{qskey(title):08x} "{title}"')
    lines.append(f'{qskey(artist):08x} "{artist}"')
    return st, lines


def source_hash(song) -> str:
    h = hashlib.sha1(str(VERSION).encode())
    for p in [song.pak_path, *sorted(song.audio.values())]:
        st = Path(p).stat()
        # sin la ruta: mover o renombrar la carpeta de origen no obliga a convertir otra vez
        h.update(f"{Path(p).name}|{st.st_size}|{int(st.st_mtime)}".encode())
    return h.hexdigest()


def plantilla_pak(assets: Path) -> bytes:
    """El pak de la cancion del disco que se usa de molde."""
    return next(p for p in (assets / "data" / "songs").iterdir()
                if p.name.lower() == f"{TEMPLATE}_song.pak.xen").read_bytes()


def convierte(song, ficha: Cancion, molde: bytes, assets: Path, table, origen=None) -> str:
    """Una cancion de la familia de World Tour -> carpeta completa en ficha.dir. Devuelve de donde sale el volumen."""
    if song.missing():
        raise ValueError("falta el audio: " + ", ".join(song.missing()))
    chart = load_chart(song)
    end_ms = max((n.time + n.length for v in chart.notes.values() for n in v), default=0)
    ficha.duration = max(1, round(end_ms / 1000) + 3)
    informe: dict = {}
    pak = build_replacement_pak(molde, TEMPLATE, song, origen=origen, informe=informe)
    pak = rename_song_pak(pak, TEMPLATE, ficha.id)
    pak, rms_how = set_rms(pak, ficha.id, song)
    ficha.data.mkdir(parents=True, exist_ok=True)
    build_audio(song, ficha.id, assets, table, ficha.data)
    tmp = ficha.pak.with_suffix(".tmp")
    tmp.write_bytes(pak)            # archivo nuevo para el juego: no esta en compress.toc, va sin comprimir
    tmp.replace(ficha.pak)
    escribe(ficha)                  # la ficha, al final: sin ella el juego no mira la carpeta
    if n := informe.get("aproximados"):     # usa clips de otro juego: regenerar_canciones.py --src DATA_DE_ESE_JUEGO
        return f"{rms_how}; {n} de {informe.get('clips', 0)} clips de banda aproximados, son de otro juego"
    return rms_how


def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    root = here.parents[5]
    ap = argparse.ArgumentParser()
    ap.add_argument("sources", nargs="*", default=[str(root / "song")])
    ap.add_argument("--assets", default=str(root / "re-wor" / "assets"))
    ap.add_argument("--out", default=str(root / "re-wor" / "mods" / "songs"), help="carpeta de canciones")
    ap.add_argument("--keys", default=str(root / "re-wor" / "mods" / "_cache" / "wor_fsb_keys.bin"))
    ap.add_argument("--force", action="store_true", help="convertir otra vez, tambien las editadas en DE Studio")
    a = ap.parse_args(argv)
    assets, out = Path(a.assets), Path(a.out)
    table = load_key_table(a.keys)
    songs = []
    for s in a.sources:
        songs += [x for x in find_songs(s) if x.kind == "custom"]
    seen = set()
    songs = [s for s in songs if not (s.name in seen or seen.add(s.name))]
    if not songs:
        print("No hay canciones custom.")
        return 0
    estado = lee_estado(out)
    molde = plantilla_pak(assets)
    if not anim_origen.origenes().juegos:
        print("AVISO: no hay animacion de World Tour en re-wor/ani/ (python tools/extraer_anim.py --src DATA): los clips "
              "de banda seran aproximados.")
    report, bien = [], 0
    for song in songs:
        name = internal_name(song.name)
        h = source_hash(song)
        ya = busca(name, out)
        if ya and not a.force:
            if estado.get(name) == h:
                report.append(f"  = {name}: sin cambios")
                bien += 1
                continue
            if motivo := motivo_editada(name, ya.pak):
                report.append(f"  = {name}: {motivo}, se queda como esta (--force para convertirla otra vez)")
                bien += 1
                continue
        otra = None if ya or a.force else repetida(song.title or song.name, song.artist or "", name, out)
        if otra:
            report.append(f"  = {name}: ya esta en {otra.dir.parent.name}/{otra.dir.name} (--force para tener las dos)")
            bien += 1
            continue
        try:
            anio = re.search(r"\d{4}", song.year or "")
            game_cat = song.info.get("GameCategory", "").strip() or song.info.get("game", "").strip()
            sub = "wt_dlc" if game_cat.lower() in ("wt_dlc", "ghwtdlc") else "customs"
            ficha = ya or Cancion(name, song.title or song.name, dir=carpeta(name, sub, song.title or song.name, out))
            if not ya:
                ficha.artist, ficha.year = song.artist, int(anio.group()) if anio else 0
                ficha.author = song.info.get("charter", "") or song.info.get("author", "")
                if game_cat:
                    ficha.game = game_cat
            elif game_cat and not ficha.game:
                ficha.game = game_cat
            how = convierte(song, ficha, molde, assets, table)
            estado[name] = h
            escribe_estado(estado, out)
            bien += 1
            report.append(f"  + {name}: {song.title} - {song.artist} (volumen: {how})")
        except Exception as ex:  # una custom rota no debe impedir las demas
            report.append(f"  ! {name}: ERROR {ex}")
    print(f"{bien} cancion(es) custom en {out} (el juego las anade a la lista al arrancar)")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
