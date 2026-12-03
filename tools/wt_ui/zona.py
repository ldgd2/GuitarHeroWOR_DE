"""Escenario 3D del menu de un juego de la familia de World Tour, convertido al hueco de una zona de WoR.

NO se registra una zona nueva: con una mas en Download_Zones (20) el juego se cierra en el splash (2026-11-30). Se usa el
hueco de Z_Screenshot (zona interna de capturas de WoR, sin uso en el juego), que ya esta en GHZones y en compress.toc;
por eso se escribe comprimida (CHNK) como la original.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "wtde2wor"))
from wor_pak import chnk, dechnk, read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

# Simbolos que el motor busca por el NOMBRE DE LA ZONA cargada (<zona>_NodeArray crea los objetos, <zona>_cameras
# las camaras de play_cameracut, <zona>_Init/Setup se llaman al cargarla...). Como z_soundcheck se carga con el
# nombre de su hueco, sin renombrarlos la zona sale vacia (pantalla negra, comprobado 2026-11-30).
ZONE_SYMBOLS = [
    "NodeArray", "NodeArray_SortedIndices", "NodeArray_SortedNames",
    "gfx_NodeArray", "gfx_NodeArray_SortedIndices", "gfx_NodeArray_SortedNames",
    "lfx_NodeArray", "lfx_NodeArray_SortedIndices", "lfx_NodeArray_SortedNames",
    "sfx_NodeArray", "sfx_NodeArray_SortedIndices", "sfx_NodeArray_SortedNames",
    "cameras", "cameras_good", "cameras_normal", "cameras_poor", "cameras_no_band",
    "snapshots", "snapshot_names", "node_prefix", "lightshow_mapping", "poor_snapshots",
    "Setup", "Init", "Deinit", "startup", "LoadSounds",
]


def rename_zone_symbols(pak: bytes, old: str, new: str, venue_lights) -> tuple[bytes, int]:
    """<old>_X -> <new>_X (claves QB) dentro de los qb de la zona. Misma longitud: se cambia en el sitio."""
    pairs = {qbkey(f"{old}_{s}").to_bytes(4, "big"): qbkey(f"{new}_{s}").to_bytes(4, "big") for s in ZONE_SYMBOLS}
    out = bytearray(pak)
    ents, _last, _first = read_pak(pak)
    n = 0
    for e in ents:
        if not venue_lights._is_qb(e.data):
            continue
        at = pak.find(e.data)
        if at < 0:
            continue
        blk = bytearray(e.data)
        for a, b in pairs.items():
            i = blk.find(a)
            while i >= 0:
                blk[i:i + 4] = b
                n += 1
                i = blk.find(a, i + 4)
        out[at:at + len(blk)] = blk
    return bytes(out), n


# Recursos de la zona en el pak: el motor carga zones\<zona>\<zona><suf><ext> por la clave de esa ruta (el WoR
# original lleva zones\z_screenshot\z_screenshot.scn/.tex/.qb/_gfx/_lfx...). Con los nombres de z_soundcheck la
# zona carga pero no se dibuja nada (pantalla negra con solo la ayuda 2D, comprobado 2026-12-01).
ZONE_SUFFIXES = ["", "_gfx", "_lfx", "_sfx", "_scripts", "_cameras"]
ZONE_EXTS = [".scn", ".tex", ".qb", ".nqb", ".pfx", ".hkc", ".table", ".snp", ".col", ".qs", ".img", ".skin",
             ".wav", ".rag", ".imp", ".pimg"]


def zone_key_map(old: str, new: str) -> dict[int, int]:
    """Claves de recursos de la zona old -> new (nombres cortos y rutas completas)."""
    m = {}
    for s in ZONE_SUFFIXES:
        m[qbkey(old + s)] = qbkey(new + s)
        for e in ZONE_EXTS:
            for pat in ("zones\\{z}\\{z}{s}{e}", "zones\\{z}\\{z}{s}{e}.xen", "{z}{s}{e}"):
                m[qbkey(pat.format(z=old, s=s, e=e))] = qbkey(pat.format(z=new, s=s, e=e))
    return m


def rename_pfx(data: bytes, old: str, new: str) -> bytes:
    """Indice de prefijos de nodos (.pfx): {NodeArray, n, n x {clave, desplazamiento, cuenta}} + indices.

    El motor lo registra al cargar la zona y al descargarla lo quita buscando <zona>_NodeArray en el primer campo. Con
    el nombre de WT no lo encontraba: quedaba apuntando a memoria liberada y la siguiente orden por prefijo (Kill
    prefix = ...) cerraba el juego (sub_82538610, al entrar en partida rapida, 2026-12-02).
    La tabla se busca por biseccion: si cambia una clave hay que volver a ordenarla.
    """
    import struct
    m = {qbkey(f"{old}_{s}"): qbkey(f"{new}_{s}") for s in ZONE_SYMBOLS}
    head, n = struct.unpack_from(">2I", data)
    if head not in m or 8 + 12 * n > len(data):
        raise RuntimeError(f".pfx de {old} con un formato que no se esperaba (0x{head:08x}, {n} prefijos)")
    rows = [struct.unpack_from(">3I", data, 8 + 12 * i) for i in range(n)]
    if rows != sorted(rows):
        raise RuntimeError(f".pfx de {old} sin ordenar por clave")
    zone = {qbkey(old): qbkey(new)}
    have = {r[0] for r in rows}
    rows = sorted((zone[k] if k in zone and zone[k] not in have else k, o, c) for k, o, c in rows)
    return struct.pack(">2I", m[head], n) + b"".join(struct.pack(">3I", *r) for r in rows) + data[8 + 12 * n:]


def rename_zone_entries(pak: bytes, old: str, new: str) -> tuple[bytes, int]:
    """Cabeceras del pak (fullname, name, parent) de zones\\<old>\\... -> zones\\<new>\\..."""
    from wor_pak import write_pak
    m = zone_key_map(old, new)
    ents, last, first = read_pak(pak)
    n = 0
    # dentro de los datos: los .qb/.nqb llevan su propia ruta; los .pfx, aparte en rename_pfx (solo estos tipos:
    # en mallas y texturas 4 bytes iguales a una clave serian casualidad)
    inner = {qbkey(".qb"), qbkey(".nqb")}
    swap = {a.to_bytes(4, "big"): b.to_bytes(4, "big") for a, b in m.items()}
    for e in ents:
        for f in ("fullname", "name", "parent"):
            v = getattr(e, f, None)
            if v in m:
                setattr(e, f, m[v])
                n += 1
        if e.type == qbkey(".pfx"):
            e.data = rename_pfx(e.data, old, new)
            n += 1
        elif e.type in inner:
            blk = bytearray(e.data)
            for i in range(0, len(blk) - 3):
                b = swap.get(bytes(blk[i:i + 4]))
                if b:
                    blk[i:i + 4] = b
                    n += 1
            e.data = bytes(blk)
    return write_pak(ents, header_area=first, last=last), n


# Plantillas de material de WT que WoR dibuja con otro shader. 0xF76185AD: los carteles del publico del menu
# (z_soundcheck_ani_crowdboard01-03, Crowd_Billboard_03): en WoR salian como franjas rojas y blancas en vez de las
# siluetas de su textura (visto en el juego quitandolos en vivo, 2026-12-01). 0x9893D156 es la del cartel del logo
# (Z_SoundCheck_Plane02), que se ve bien y tiene la misma estructura (4 parametros de vertice, 1 de pixel, 1 textura).
MENU_TEMPLATE_REMAP = {0xF76185AD: 0x9893D156}


def remap_menu_templates(pak: bytes) -> tuple[bytes, int]:
    import struct
    from gh_scene import detect, layout, u32
    from wor_pak import write_pak
    ents, last, first = read_pak(pak)
    n = 0
    for e in ents:
        if detect(e.data) != "wor":
            continue
        d = bytearray(e.data)
        L = layout(e.data)
        o = L.mat_start + 16
        for _ in range(L.mat_count):
            size = u32(d, o + 8 + 104 + 8 + 28)
            new = MENU_TEMPLATE_REMAP.get(u32(d, o + 0x70))
            if new is not None:
                struct.pack_into(">I", d, o + 0x70, new)
                n += 1
            o += size
        e.data = bytes(d)
    return write_pak(ents, header_area=first, last=last), n


def superficies(pak: bytes) -> set[int]:
    """Claves de todas las texturas de la zona (para saber si tiene las pantallas donde se dibujan los menus)."""
    out = set()
    for e in read_pak(pak)[0]:
        if e.type == qbkey(".tex") and struct.unpack_from(">I", e.data)[0] == 0xFACECAA7:
            n, tab = struct.unpack_from(">H", e.data, 6)[0], struct.unpack_from(">I", e.data, 8)[0]
            out |= {struct.unpack_from(">I", e.data, tab + i * 40 + 4)[0] for i in range(n)}
    return out


def convierte(pak: bytes, zona: str, hueco: str, log: list[str]) -> bytes:
    """Zona de menu de un juego de la familia -> zona de WoR en el hueco dado (mallas y luces, como los escenarios)."""
    import venue_lights
    from wor_pak import compact_pak
    data, rep = venue_lights.convert_zone(pak, zona, venue_lights.load_known_names(ROOT))
    data = dechnk(compact_pak(pak, {}) if data is None else data)
    if len(data) > venue_lights.ZONE_MAX:
        raise RuntimeError(f"{zona}: {len(data)} bytes supera el limite de zona ({venue_lights.ZONE_MAX})")
    data, n_ren = rename_zone_symbols(data, zona, hueco, venue_lights)
    data, n_ent = rename_zone_entries(data, zona, hueco.lower())
    data, n_tpl = remap_menu_templates(data)
    log.append(f"  {zona} -> {hueco}: {len(data)} bytes, {n_ren} referencias y {n_ent} claves renombradas, "
               f"{n_tpl} materiales con plantilla cambiada; {rep.text() if rep else ''}")
    return chnk(data)
