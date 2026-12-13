#!/usr/bin/env python3
"""Importador de canciones, escenarios y personajes de otros Guitar Hero para Warriors of Rock (re-wor).

Busca contenido en las carpetas de entrada:
    re-wor/assets/data/pak/mods/{song,songs,character,characters,venue,venues}   (estilo GHWT:DE)
    re-wor/assets/data/pak/mod/...  re-wor/mods/{song,characters,venues}  mods/... (raiz del repo)
y, ademas, los escenarios y personajes de los discos que ya esten en re-wor/assets/data o en un mod
(tools/port_ghwt_assets.py los copia de tu GHWT).

Que hace con cada cosa:
  canciones   las custom (carpeta con song.ini) las convierte tools/wtde2wor/build_customs.py en
              re-wor/mods/songs/customs/<cancion> (formato: re-wor/mods/songs/LEEME.md). El juego las anade a su
              lista al arrancar y copia antes la partida.
  escenarios  los registra en LevelZones / LevelZoneArray (los de WoR no se tocan) y escribe su pak en el
              mod re-wor/mods/_importados con las luces convertidas a WoR (tools/wtde2wor/venue_lights.py:
              banco de instantaneas .snp y mapping completo). Sin eso se ven negros: WoR solo enciende las
              luces por instantaneas, y las de GHWT estan en otro formato (los customs no traen ninguna).
  personajes  con --personajes. WoR no carga las mallas de personaje como archivos sueltos: las busca por
              su clave en pak/archive/cas_pieces (asi esta hasta el Skeleton del juego). Este script crea
              en el mod un cas_pieces = el del juego + las piezas .skin/.tex de cada personaje
              (tools/wtde2wor/cas_archive.py) y solo registra los que tienen la malla en formato de WoR.
              Las mallas de GHWT y de los customs de GHWT:DE tienen otro formato (materiales y mallas
              distintos): se convierten al vuelo con tools/wtde2wor/gh_scene.py (wt_to_wor). Una vez
              registrados, run_game.bat (--auto) los mantiene.

El registro lo hace re-wor/qb/ghwt_assets.q (fijo, en el repositorio) con los datos que este script genera
en re-wor/mods/_importados/qb/re_importados.qb.xen (re-wor carga la carpeta qb/ de cada mod activo).
Nada de lo generado va al repositorio: todo queda en re-wor/mods (ignorado por git).

Uso:  python tools/universal_mod_converter.py [--personajes] [--sin-canciones] [--force] [--auto]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[5]
RE_WOR = REPO_ROOT / "re-wor"
ASSETS = RE_WOR / "assets"
DATA = ASSETS / "data"
MODS = RE_WOR / "mods"
OUT_MOD = MODS / "_importados"
SONGS_MOD = MODS / "_wtde_customs"

_GH_PKG = REPO_ROOT / "tools" / "gh_suite" / "gh_suite"
for _sub in (
    REPO_ROOT / "tools",
    _GH_PKG / "formats" / "graphics",
    _GH_PKG / "formats" / "charts",
    _GH_PKG / "formats" / "animation",
    _GH_PKG / "containers" / "neversoft",
    _GH_PKG / "engines" / "neversoft" / "gh5",
    RE_WOR / "tools",
):
    sys.path.insert(0, str(_sub))

# Carpetas de entrada (las de cada tipo); el contenido se reconoce por su .ini, no por la carpeta en la que
# esta: un personaje dentro de song/ tambien vale.
INPUT_KINDS = ["song", "songs", "character", "characters", "venue", "venues"]
SIN_CONVERTIR = ("song.ini", "character.ini", "venue.ini")      # carpeta de GHWT:DE tal cual (re-wor/src/mods/song_packages.cpp)
INPUT_ROOTS = [DATA / "pak" / "mods", DATA / "pak" / "mod", MODS, REPO_ROOT / "mods"]

# Zonas del disco de WoR: nunca se registran como importadas.
VANILLA_ZONES = {
    "z_barbarian", "z_credits", "z_cube", "z_egypt", "z_epicstage", "z_festival", "z_finalbattle",
    "z_gh6intro", "z_houseband", "z_in_game", "z_mansionstudio", "z_modular", "z_punkstage", "z_riothouse",
    "z_screenshot", "z_studio", "z_viewer", "z_visualizer",
}
# Sufijos de paks auxiliares de una zona (no son una zona propia).
ZONE_AUX = ("_sfx", "_gfx", "_lfx", "_lights", "_scripts", "_sky", "_cam", "_ui")

KNOWN_VENUES = {
    # Guitar Hero World Tour
    "z_ballpark": "AT&T Park (San Francisco)",
    "z_bayou": "Swamp Shack (Louisiana Bayou)",
    "z_castle": "Willamette Valley (Oregon)",
    "z_cathedral": "Cathedral (Pacific Coliseum)",
    "z_diner": "Route 66 Diner",
    "z_fairgrounds": "State Fairgrounds (Kentucky)",
    "z_frathouse": "Phi Psi Kappa Frat House",
    "z_garage": "Jimi's Garage",
    "z_goth": "Vlad's Castle (Frankfurt)",
    "z_harbor": "Hong Kong Harbor",
    "z_hob": "House of Blues (Chicago)",
    "z_hotel": "Sunset Strip Hotel",
    "z_metalfest": "Rock Fest (Nurburgring)",
    "z_military": "Aircraft Carrier (Pacific)",
    "z_newyork": "Times Square (New York)",
    "z_pub": "O'Connell's Corner Pub (Dublin)",
    "z_recordstore": "Rock Science Record Store",
    "z_tool": "Tool Center",
    # Guitar Hero: Metallica
    "z_forum": "The Forum (Los Angeles)",
    "z_meadowlands": "Meadowlands (East Rutherford)",
    "z_donnington": "Donington Park",
    "z_tushino": "Tushino Airfield (Moscow)",
    "z_thestone": "The Stone (San Francisco)",
    "z_odeon": "Hammersmith Odeon (London)",
    "z_icecave": "Ice Cave",
    # Guitar Hero 5 / Band Hero
    "z_cabo": "Cabo San Lucas (Mexico)",
    "z_centralpark": "Central Park (New York)",
    "z_canyon": "Grand Canyon (Arizona)",
    "z_greatwall": "Great Wall of China",
    "z_norway": "Norway",
    "z_paris": "Paris (France)",
    "z_mall": "Mall of Fame",
    "z_rooftop": "Rooftop (Madrid)",
}

# Personajes famosos de los discos (models/talent/<id>.skin.xen). El Skeleton no: WoR ya lo tiene.
KNOWN_TALENTS = {
    "billy": ("Billy Corgan", 0), "hayleywilliams": ("Hayley Williams", 1), "jimi": ("Jimi Hendrix", 0),
    "ozzy": ("Ozzy Osbourne", 0), "rockbot": ("Rockbot", 0), "sting": ("Sting", 0),
    "tednugent": ("Ted Nugent", 0), "travisbarker": ("Travis Barker", 0), "zakkwylde": ("Zakk Wylde", 0),
    "hetfield": ("James Hetfield", 0), "ulrich": ("Lars Ulrich", 0), "hammett": ("Kirk Hammett", 0),
    "trujillo": ("Robert Trujillo", 0), "lemmy": ("Lemmy Kilmister", 0), "kingdiamond": ("King Diamond", 0),
    "eddie": ("Eddie Van Halen", 0), "davidleeroth": ("David Lee Roth", 0), "alexvanhalen": ("Alex Van Halen", 0),
    "wolfgang": ("Wolfgang Van Halen", 0), "kurtcobain": ("Kurt Cobain", 0), "shirleymanson": ("Shirley Manson", 1),
    "santana": ("Carlos Santana", 0), "johnnycash": ("Johnny Cash", 0), "mattbellamy": ("Matthew Bellamy", 0),
    "taylorswift": ("Taylor Swift", 1), "adamlevine": ("Adam Levine", 0), "gwenstefani": ("Gwen Stefani", 1),
}

QB_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


# ------------------------------------------------------------------------------------------- utilidades
def log(msg: str, quiet: bool = False) -> None:
    if not quiet:
        print(msg)


def qb_id(raw: str) -> str:
    """Identificador QB valido (minusculas, a-z0-9_)."""
    s = re.sub(r"[^a-zA-Z0-9_]", "_", ascii_text(raw)).strip("_").lower()
    s = re.sub(r"_+", "_", s)
    if not s or s[0].isdigit():
        s = "c_" + s
    return s


def ascii_text(s: str) -> str:
    """Texto para el juego: sin acentos raros ni comillas (la fuente de WoR y qbc solo van bien con ASCII)."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return s.replace('"', "'").replace("\\", "/").replace("\n", " ").strip()


def read_ini(path: Path) -> dict[str, dict[str, list[str]]]:
    """INI de GHWT:DE: secciones con claves repetidas (Mesh=... varias veces). Clave en minusculas."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    out: dict[str, dict[str, list[str]]] = {}
    sec = out.setdefault("", {})
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in ";#":
            continue
        if line.startswith("[") and line.endswith("]"):
            sec = out.setdefault(line[1:-1].strip().lower(), {})
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            sec.setdefault(k.strip().lower(), []).append(v.strip())
    return out


def ini_get(ini, section: str, key: str, default: str = "") -> str:
    vals = ini.get(section.lower(), {}).get(key.lower())
    return vals[0] if vals else default


def find_files(root: Path, name: str) -> list[Path]:
    """Archivos con ese nombre (sin distinguir mayusculas) bajo root."""
    low = name.lower()
    return sorted(p for p in root.rglob("*") if p.is_file() and p.name.lower() == low)


def input_dirs() -> list[Path]:
    dirs = []
    for r in INPUT_ROOTS:
        for k in INPUT_KINDS:
            d = r / k
            if d == MODS / "songs":     # aqui estan las instaladas (<juego>/<cancion>): solo las carpetas sin convertir
                for x in sorted(d.glob("*/")):
                    if any((x / i).is_file() for i in SIN_CONVERTIR) or any(x.glob("*/song.ini")):
                        dirs.append(x)
                continue
            if d.is_dir() and d not in dirs:
                dirs.append(d)
    return dirs


def other_mod_data_dirs() -> list[Path]:
    """data/ de los mods de re-wor/mods (menos el de salida y las carpetas reservadas)."""
    out = []
    if MODS.is_dir():
        for m in sorted(MODS.iterdir()):
            if m.is_dir() and m != OUT_MOD and m.name.lower() not in INPUT_KINDS + ["baked", "raw", "data", "_cache"]:
                if (m / "data").is_dir():
                    out.append(m / "data")
    return out


# ------------------------------------------------------------------------------------------- escenarios
def zone_title(zid: str, ini=None) -> str:
    if ini:
        for sec, key in (("venueinfo", "name"), ("venueinfo", "title"), ("modinfo", "name")):
            v = ini_get(ini, sec, key)
            if v:
                return ascii_text(v)
    return KNOWN_VENUES.get(zid, zid[2:].replace("_", " ").title())


def is_main_zone_pak(p: Path) -> bool:
    n = p.name.lower()
    if not (n.startswith("z_") and n.endswith(".pak.xen")):
        return False
    stem = n[:-len(".pak.xen")]
    return not stem.endswith(ZONE_AUX)


def scan_venues() -> tuple[list[dict], list[tuple[Path, Path]]]:
    """Devuelve (escenarios a registrar, archivos a copiar al mod como (origen, destino relativo))."""
    venues: dict[str, dict] = {}
    copies: list[tuple[Path, Path]] = []

    # 1. escenarios de las carpetas de entrada (customs y sueltos): se copian al mod
    for d in input_dirs():
        for pak in sorted(d.rglob("*.pak.xen")):
            if not pak.name.lower().startswith("z_"):
                continue
            folder = pak.parent
            ini_path = None
            for anc in [folder, *folder.parents]:
                for n in ("venue.ini", "mod.ini"):
                    c = anc / n
                    if c.exists():
                        ini_path = c
                        break
                if ini_path or anc == d:
                    break
            for f in [pak, pak.with_name(pak.name[:-len(".pak.xen")] + ".pab.xen")]:
                if f.exists():
                    copies.append((f, Path("data") / "zones" / f.name))
            if is_main_zone_pak(pak):
                zid = pak.name[:-len(".pak.xen")].lower()
                if zid not in VANILLA_ZONES and zid not in venues:
                    venues[zid] = {"zone": zid, "title": zone_title(zid, read_ini(ini_path) if ini_path else None),
                                   "source": str(pak.relative_to(REPO_ROOT))}

    # 2. escenarios que ya estan en el juego base (assets/data/zones) o en otro mod: solo se registran
    for zdir in [DATA / "zones", *[m / "zones" for m in other_mod_data_dirs()]]:
        if not zdir.is_dir():
            continue
        for pak in sorted(zdir.glob("*.pak.xen")):
            if not is_main_zone_pak(pak):
                continue
            zid = pak.name[:-len(".pak.xen")].lower()
            if zid in VANILLA_ZONES or zid in venues:
                continue
            venues[zid] = {"zone": zid, "title": zone_title(zid), "source": str(pak.relative_to(REPO_ROOT))}
    return sorted(venues.values(), key=lambda v: v["zone"]), copies


def scan_menu_zones() -> list[str]:   # sin uso: ver main (limite de zonas)
    """Zonas de los mods por categoria (mods/<categoria>/<Mod>/data/zones, p. ej. el escenario del menu principal
    de World Tour en mods/ui/GH_WorldTour). Se registran para que el juego pueda abrirlas (Download_Zones) pero
    NO son escenarios elegibles: no van a LevelZones."""
    out = []
    if MODS.is_dir():
        for pak in sorted(MODS.glob("*/*/data/zones/z_*.pak.xen")):
            mod = pak.parents[1]
            if mod.parent.name.startswith("_") or mod.name.startswith("_") or not (mod / "mod.toml").exists():
                continue
            zid = pak.name[:-len(".pak.xen")].lower()
            if is_main_zone_pak(pak) and zid not in VANILLA_ZONES and zid not in out:
                out.append(zid)
    return out


# ------------------------------------------------------------------------------------------- personajes
def load_asset(p: Path) -> bytes:
    """Contenido de un .skin.xen / .tex.xen suelto (descomprimido si viene en CHNK)."""
    from wor_pak import dechnk
    d = p.read_bytes()
    return dechnk(d) if d[:4] == b"CHNK" else d


def companion_tex(skin: Path) -> Path | None:
    stem = skin.name[:-len(".skin.xen")].lower()
    return next((f for f in skin.parent.iterdir() if f.name.lower() == stem + ".tex.xen"), None)


def custom_skeletons(folder: Path, ini) -> tuple[Path | None, Path | None]:
    """Esqueleto propio de un custom de GHWT:DE (Skeleton= del ini) y su version de bateria (<nombre>_Drummer).
    Los .ske de WT y de WoR tienen el mismo formato: van tal cual a cas_pieces."""
    name = ini_get(ini, "characterinfo", "skeleton").strip()
    if not name or ini_get(ini, "characterinfo", "customskeleton", "false").strip().lower() != "true":
        return None, None
    files = {f.name.lower(): f for f in folder.rglob("*.ske.xen")}
    main = files.get(f"{name.lower()}.ske.xen")
    if main is None:
        print(f"  [!] {folder.name}: no esta el esqueleto {name}.ske.xen; usa el generico")
        return None, None
    return main, files.get(f"{name.lower()}_drummer.ske.xen", main)


def scan_characters() -> list[dict]:
    """Personajes encontrados, con su malla de origen (skin_src, tex_src) y su formato ('wor', 'wt', '?').
    La malla del juego es models/re_imp/<id>/body: sus piezas van a cas_pieces (ver cas_archive.py)."""
    from cas_archive import skin_format
    chars: list[dict] = []
    used: set[str] = set()

    def unique(cid: str) -> str:
        base, n = cid, 2
        while cid in used:
            cid = f"{base}_{n}"
            n += 1
        used.add(cid)
        return cid

    def add(cid: str, name: str, female: int, skin: Path, source: Path, unused: list[str],
            ske: tuple[Path | None, Path | None] = (None, None), acc: Path | None = None) -> None:
        tex = companion_tex(skin)
        acc_tex = companion_tex(acc) if acc else None
        try:
            fmt = skin_format(load_asset(skin))
        except Exception:
            fmt = "?"
        chars.append({"id": cid, "name": ascii_text(name), "female": female, "mesh": f"models/re_imp/{cid}/body",
                      "skin_src": str(skin.relative_to(REPO_ROOT)),
                      "tex_src": str(tex.relative_to(REPO_ROOT)) if tex else None,
                      "format": fmt, "source": str(source.relative_to(REPO_ROOT)), "unused_meshes": unused,
                      "ske_src": str(ske[0].relative_to(REPO_ROOT)) if ske[0] else None,
                      "ske2_src": str(ske[1].relative_to(REPO_ROOT)) if ske[1] else None,
                      "acc_skin_src": str(acc.relative_to(REPO_ROOT)) if acc else None,
                      "acc_tex_src": str(acc_tex.relative_to(REPO_ROOT)) if acc_tex else None})

    # 1. customs de GHWT:DE: carpeta con character.ini (mallas en Content/)
    for d in input_dirs():
        for ini_path in find_files(d, "character.ini"):
            folder = ini_path.parent
            ini = read_ini(ini_path)
            name = ini_get(ini, "characterinfo", "name") or ini_get(ini, "modinfo", "name") or folder.name
            content = next((c for c in folder.iterdir() if c.is_dir() and c.name.lower() == "content"), None)
            skins = sorted(f for f in content.rglob("*") if f.is_file() and f.name.lower().endswith(".skin.xen")) \
                if content else []
            # Mesh= del ini: la del cuerpo (WoR usa una sola malla para el personaje completo)
            wanted = ini.get("characterinfo", {}).get("mesh", [])
            pick = None
            for m in sorted(wanted, key=lambda m: 0 if "body" in m.lower() else 1):
                stem = Path(m.replace("\\", "/")).name.lower().split(".")[0]
                pick = next((s for s in skins if s.name.lower().split(".")[0] == stem
                             and stem in s.as_posix().lower()), None)
                if pick:
                    break
            if pick is None and skins:
                pick = sorted(skins, key=lambda s: 0 if "body" in s.name.lower() else 1)[0]
            if pick is None:
                print(f"  [!] personaje {name}: no tiene ninguna .skin.xen en Content/, se omite")
                continue
            unused = [Path(m.replace("\\", "/")).name for m in wanted
                      if Path(m.replace("\\", "/")).name.lower().split(".")[0] != pick.name.lower().split(".")[0]]
            # la segunda malla (la cabeza, en los customs que la separan) se junta con la del cuerpo
            acc = None
            for m in unused:
                stem = m.lower().split(".")[0]
                acc = next((s for s in skins if s.name.lower().split(".")[0] == stem), None)
                if acc:
                    unused = [x for x in unused if x != m]
                    break
            cid = unique(qb_id(ini_get(ini, "modinfo", "name") or name))
            female = 1 if "female" in ini_get(ini, "characterinfo", "gender", "male").lower() else 0
            add(cid, name, female, pick, folder, unused, custom_skeletons(folder, ini), acc)

    # 2. personajes de los discos ya copiados (models/talent/<id>.skin.xen en assets o en un mod)
    for tdir in [DATA / "models" / "talent", *[m / "models" / "talent" for m in other_mod_data_dirs()]]:
        if not tdir.is_dir():
            continue
        for skin in sorted(tdir.glob("*.skin.xen")):
            tid = skin.name[:-len(".skin.xen")].lower()
            if tid not in KNOWN_TALENTS:
                continue   # copias sueltas de customs (PER_BODY, ...) o el Skeleton de WoR
            if any(c["id"] == tid for c in chars):
                continue   # ya tiene su carpeta en mods/characters (World Tour - <nombre>), con el mismo id
            name, female = KNOWN_TALENTS[tid]
            add(unique(qb_id(tid)), name, female, skin, skin, [])
    return chars


CAS_VERSION = "15"   # subirlo si cambia la conversion de mallas o texturas de personaje (rehace cas_pieces)


def tex_to_wor(data: bytes, limit: int = 0) -> bytes:
    """Texturas de personaje en formato de WoR: las de PC (customs de GHWT:DE, DDS dentro) pasan a X360 con
    gh_tex.pc_to_x360; las de X360 se quedan como estan. Si pasan de `limit` bytes en cas_pieces, bajan de
    resolucion hasta caber."""
    import gh_tex
    from cas_archive import encode
    limit = limit or CHAR_PIECES_MAX
    out = gh_tex.pc_to_x360(data)
    if len(encode(out)[0]) > limit:
        out = gh_tex.pc_to_x360(data, compress=True)     # primero se comprimen las de 32 bits
    size = 1024
    while len(encode(out)[0]) > limit and size > 128:
        size //= 2
        out = gh_tex.pc_to_x360(data, max_size=size, compress=True)
    return out


# Malla + textura de un personaje, tal como ocupan en cas_pieces. Dentro de una cancion el juego las lee en la
# cache de construccion de personajes (cas_building_cache_size, 6 MB): si no caben, la carga no acaba nunca.
# El mayor cuerpo del disco ocupa 5,45 MB (Johnny/Axel...); se usa ese tope.
CHAR_PIECES_MAX = 5_400_000


def skin_to_wor(data: bytes) -> bytes:
    """Malla de personaje en formato de WoR: las de GHWT/GHWT:DE pasan por gh_scene.wt_to_wor."""
    from cas_archive import skin_format
    if skin_format(data) != "wt":
        return data
    import gh_scene
    out = gh_scene.wt_to_wor(data)
    if skin_format(out) != "wor":
        raise ValueError("la conversion de la malla de GHWT no dio formato de WoR")
    return out


# body_skeleton2 (esqueleto de bateria) de los cuerpos genericos de WoR (Skeleton / BoneMan_Female), en
# cas_globalarchive; su clave de pieza es la de la ruta + ".ske"
WOR_DRUMMER_SKELETON = {False: 0x9A71C942, True: 0xF495E524}


def wor_drummer_skeleton(custom: bytes, female: bool) -> bytes:
    import zlib
    import cas_archive
    import ske
    arch = DATA / "pak" / "archive"
    rows, _ = cas_archive.read_index((arch / "cas_globalarchive.pak.xen").read_bytes())
    by_key = {r.key: r for r in rows}

    def piece(key: int) -> bytes:
        return cas_archive.read_piece(arch / "cas_globalarchive.pab.xen", by_key[key])

    normal = piece(cas_archive.piece_key(f"skeletons/GH_Rocker_{'Female' if female else 'Male'}", ".ske"))
    path_crc = (~WOR_DRUMMER_SKELETON[female]) & 0xFFFFFFFF
    drummer = piece((~zlib.crc32(b".ske", path_crc)) & 0xFFFFFFFF)
    return ske.wor_drummer(custom, normal, drummer)


def skeleton_path(c: dict, drummer: bool = False) -> str:
    """Ruta del esqueleto propio de un personaje en cas_pieces (como skeletons/GH_Rocker_Johnny_1)."""
    return f"skeletons/re_imp/{c['id']}{'_drummer' if drummer else ''}"


def build_cas_archive(chars: list[dict], quiet: bool) -> str:
    """cas_pieces del mod = el del juego + las piezas (.skin/.tex) de estos personajes. Sin personajes, se
    quita (el juego usa el suyo). Devuelve la huella del contenido para no rehacerlo si no cambia."""
    import cas_archive
    out_pak = OUT_MOD / "data" / "pak" / "archive" / "cas_pieces.pak.xen"
    out_pab = OUT_MOD / "data" / "pak" / "archive" / "cas_pieces.pab.xen"
    if not chars:
        for p in (out_pak, out_pab):
            p.unlink(missing_ok=True)
        return ""
    src = DATA / "pak" / "archive"
    h = hashlib.sha1(CAS_VERSION.encode())
    for f in (src / "cas_pieces.pak.xen", src / "cas_pieces.pab.xen"):
        h.update(f"{f.name}:{file_sig(f)}".encode())
    for c in chars:
        if c.get("cas_src"):
            h.update(f"{c['mesh']}|cas:{c['cas_src']}".encode())
        for k in ("skin_src", "tex_src", "ske_src", "ske2_src", "acc_skin_src", "acc_tex_src"):
            if c.get(k):
                h.update(f"{c['mesh']}|{c[k]}|{file_sig(REPO_ROOT / c[k])}".encode())
    digest = h.hexdigest()
    for p in (out_pak, out_pab):
        p.unlink(missing_ok=True)
    cache_dir = REPO_ROOT / "re-wor" / "mods" / "_cache" / "characters"
    cache_dir.mkdir(parents=True, exist_ok=True)
    for c in chars:
        if c.get("cas_src") or not c.get("skin_src"):
            continue
        need_conv = c.get("format") == "wt" or bool(c.get("acc_skin_src")) or bool(c.get("ske_src"))
        if not need_conv:
            continue
        sig_p = cache_dir / f"{c['id']}.sig"
        csig = "|".join(
            f"{k}:{file_sig(REPO_ROOT / c[k])}"
            for k in ("skin_src", "tex_src", "ske_src", "acc_skin_src", "acc_tex_src")
            if c.get(k)
        )
        out_s = cache_dir / f"{c['id']}.skin.xen"
        if sig_p.is_file() and out_s.is_file() and sig_p.read_text(encoding="utf-8") == csig:
            continue
        skin = skin_to_wor(load_asset(REPO_ROOT / c["skin_src"]))
        tex = load_asset(REPO_ROOT / c["tex_src"]) if c.get("tex_src") else None
        if c.get("acc_skin_src"):
            import gh_scene, gh_tex
            skin = gh_scene.merge_scenes(skin, skin_to_wor(load_asset(REPO_ROOT / c["acc_skin_src"])))
            if c.get("acc_tex_src"):
                head = load_asset(REPO_ROOT / c["acc_tex_src"])
                tex = gh_tex.merge_pc_tex(tex, head) if tex and gh_tex.is_pc_tex(tex) and gh_tex.is_pc_tex(head) else tex or head
        out_s.write_bytes(skin)
        if tex:
            from cas_archive import encode
            (cache_dir / f"{c['id']}.tex.xen").write_bytes(tex_to_wor(tex, CHAR_PIECES_MAX - len(encode(skin)[0])))
        if c.get("ske_src"):
            ske_bytes = load_asset(REPO_ROOT / c["ske_src"])
            (cache_dir / f"{c['id']}.ske.xen").write_bytes(ske_bytes)
            (cache_dir / f"{c['id']}_drummer.ske.xen").write_bytes(wor_drummer_skeleton(ske_bytes, bool(c.get("female"))))
        sig_p.write_text(csig, encoding="utf-8")
    return digest


# ------------------------------------------------------------------------------------------- registro QB
def patch_zone_list(zones: list[str], quiet: bool, chars: list[dict] | None = None,
                    all_chars: list[dict] | None = None) -> None:
    """Escribe las zonas importadas en Download_Zones del qb.pab del mod de canciones (el que carga el juego).
    GHZones lo incluye y el motor crea con el el mapa de paks de zonas al arrancar: sin esto el pak del
    escenario no se abre (negro). No toca gh6_songlist: si cambiara, no se escribe nada."""
    import build_customs as bc
    from venue_lights import ZONE_MAX
    from wor_pak import chnk
    # una zona registrada de mas de ZONE_MAX cierra el juego al arrancar aunque no se use
    big = [z for z in zones if (OUT_MOD / "data" / "zones" / f"{z}.pak.xen").exists()
           and (OUT_MOD / "data" / "zones" / f"{z}.pak.xen").stat().st_size > ZONE_MAX]
    for z in big:
        print(f"  [!] {z}: el pak supera {ZONE_MAX // 1_000_000} MB, no se registra")
    zones = [z for z in zones if z not in big]
    base = bc.pak_base(SONGS_MOD, ASSETS, "qb.pab.xen")
    before = bc.song_list(base)
    pak, pab = bc.patch_download_zones(base, sorted(zones))
    # personajes registrados: a la lista de perfiles del juego (si no, no salen en la lista de rockeros)
    drop = {bc.qbkey(f"GH_Talent_{c['id']}") for c in (all_chars or [])} | {bc.qbkey("GH_Talent_random_custom")}
    profs = [{"id": f"GH_Talent_{c['id']}", "female": bool(c.get("female")), "desc_id": f"re_{c['id']}"}
             for c in (chars or [])]
    if chars:
        profs.insert(0, {"id": "GH_Talent_random_custom", "female": bool(chars[0].get("female")),
                         "desc_id": f"re_{chars[0]['id']}"})
    pak, pab = bc.patch_locked_profiles(pak, pab, profs, drop, ASSETS)
    drop_b = {bc.qbkey(f"re_{c['id']}") for c in (all_chars or [])}
    bodies = [{"desc_id": f"re_{c['id']}", "mesh": c["mesh"], "female": bool(c.get("female")),
               "skeleton": skeleton_path(c) if c.get("ske_src") else None,
               "skeleton2": skeleton_path(c, True) if c.get("ske_src") else None,
               "skeleton_id": f"re_{c['id']}_skeleton"} for c in (chars or [])]
    pak, pab = bc.patch_full_bodies(pak, pab, bodies, drop_b)
    pak, pab = bc.patch_compression_table(pak, pab, [b["desc_id"] for b in bodies], drop_b)
    pak, pab = bc.repack_qb(pak, pab)
    dst = SONGS_MOD / "data" / "pak"
    cur = dst / "qb.pab.xen"
    if cur.exists() and bc._load(cur) == pab:
        return
    dst.mkdir(parents=True, exist_ok=True)
    after_ok = True
    from qb_io import QbFile
    idx = bc._pak_index(bytearray(pak))
    for f in idx[:-1]:
        d = pab[f[1]:f[1] + f[2]]
        if bc.K_LIST.to_bytes(4, "big") in d:
            try:
                it = QbFile(d).find(bc.K_LIST)
            except Exception:
                continue
            if it is not None:
                after_ok = (list(it.value.values) if it.value.elem != "empty" else []) == before
    if not after_ok:
        print("  [!] Download_Zones: la lista de canciones cambiaria, no se escribe qb.pab")
        return
    bc.backup_save(REPO_ROOT, "zonas")
    (dst / "qb.pak.xen").write_bytes(chnk(pak))
    (dst / "qb.pab.xen").write_bytes(chnk(pab))
    log(f"  {len(zones)} zonas en Download_Zones (qb.pab de {SONGS_MOD.name})", quiet)


def build_qb(venues: list[dict], chars: list[dict]) -> str:
    L = ["// re_importados.q - GENERADO por tools/universal_mod_converter.py: no editar a mano.",
         "// Lo usa re-wor/qb/ghwt_assets.q (re_register_ghwt_assets, selector de banda, menus).", ""]

    L.append("script re_imported_register")
    if venues:
        L += ["    lz = ($LevelZones)", "    lza = ($LevelZoneArray)"]
        for v in venues:
            z = v["zone"]
            L.append(f'    lz = {{ (<lz>) load_{z} = {{ zone = {z} name = "{z}" Title = "{ascii_text(v["title"])}" }} }}')
            L.append(f"    AddArrayElement array = <lza> element = load_{z}")
            L.append("    lza = <array>")
        L += ["    Change LevelZones = <lz>", "    Change LevelZoneArray = <lza>"]
        # GHZones (los paks del mapa "zones" de PakMan) se lee al arrancar, antes que este script: las zonas
        # van en Download_Zones dentro de qb.pab (patch_zone_list)
    # cuerpos (CAS_Full_Body) y perfiles (Preset_Musician_Profiles_Locked) van en qb.pab: patch_zone_list
    L += ["endscript", ""]

    L.append("script re_imported_profile_items")
    if chars:
        L.append("    items = [")
        for c in chars:
            L.append(f'        {{ name = GH_Talent_{c["id"]} fullname = "{c["name"]}" blurb = "{c["name"]}" '
                     f"allowed_parts = [ bass drum guitar vocals ] preset_icon = photo_Eddie "
                     f"appearance = {{ CAS_Full_Body = {{ desc_id = re_{c['id']} }} }} }}")
        L.append("    ]")
        L.append("    return items = <items>")
    else:
        L.append("    return items = [ ]")
    L += ["endscript", ""]

    L.append("script re_imported_band_list")
    if chars:
        L.append("    return more_ids = [ " + " ".join(f"GH_Talent_{c['id']}" for c in chars) + " ] more_names = [ "
                 + " ".join(f'"{c["name"]}"' for c in chars) + " ]")
    else:
        L.append("    return more_ids = [ ] more_names = [ ]")
    L += ["endscript", ""]

    L.append("script re_imported_is_venue venue = none")
    for v in venues:
        z = v["zone"]
        L += [f"    if (<venue> = {z})", "        return true", "    endif",
              f"    if (<venue> = load_{z})", "        return true", "    endif"]
    L += ["    return false", "endscript", ""]
    return "\n".join(L)


# ------------------------------------------------------------------------------------------- canciones
def import_songs(force: bool, quiet: bool) -> None:
    dirs = [d for d in input_dirs() if find_files(d, "song.ini")]
    if not dirs:
        log("  canciones: no hay customs (carpetas con song.ini)", quiet)
        return
    keys = MODS / "_cache" / "wor_fsb_keys.bin"
    if not keys.exists():
        print(f"  [!] canciones: falta {keys.relative_to(REPO_ROOT)} (lo crea setup.bat), no se convierten")
        return
    import build_customs
    args = [str(d) for d in dirs] + ["--out", str(MODS / "songs"), "--assets", str(ASSETS), "--keys", str(keys)]
    if force:
        args.append("--force")
    try:
        build_customs.main(args)
    except Exception as ex:   # una custom rota no debe impedir el resto de la importacion
        print(f"  [!] canciones: {ex}")


# ------------------------------------------------------------------------------------------- principal
def file_sig(p: Path) -> str:
    st = p.stat()
    return f"{st.st_size}:{int(st.st_mtime)}"


def sync_copies(copies: list[tuple[Path, Path]], force: bool, quiet: bool) -> tuple[int, set[str]]:
    """Copia al mod lo que haga falta; devuelve (copiados, rutas relativas producidas)."""
    produced: set[str] = set()
    n = 0
    for src, rel in copies:
        key = rel.as_posix().lower()
        if key in produced:
            continue
        produced.add(key)
        dst = OUT_MOD / rel
        if not force and dst.exists() and file_sig(dst) == file_sig(src):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        n += 1
    return n, produced


LIGHTS_VERSION = "13"   # subirlo si cambia la conversion de luces (rehace los paks de zona)


def build_venue_paks(venues: list[dict], v_copies: list[tuple[Path, Path]], old: dict, force: bool,
                     quiet: bool) -> tuple[set[str], dict, int]:
    """Escribe en el mod el pak de cada escenario importado con sus luces convertidas a WoR (venue_lights.py:
    banco .snp + mapping completo). Sin eso los escenarios de GHWT y los customs se ven negros.
    Devuelve (rutas producidas, estado para el manifiesto, cuantos se rehicieron)."""
    import venue_lights
    produced: set[str] = set()
    state: dict = {}
    prev = old.get("luces", {})
    copied_src = {src.resolve() for src, _ in v_copies}
    known = None
    redone = 0
    for v in venues:
        src = REPO_ROOT / v["source"]
        rel = Path("data") / "zones" / src.name
        dst = OUT_MOD / rel
        sig = f"{LIGHTS_VERSION}|{file_sig(src)}"
        must_copy = src.resolve() in copied_src   # custom traido de una carpeta de entrada
        st = prev.get(v["zone"], {})
        if not force and st.get("sig") == sig and (dst.exists() or not st.get("escrito")):
            state[v["zone"]] = st
            if st.get("escrito"):
                produced.add(rel.as_posix().lower())
            continue
        if known is None:
            known = venue_lights.load_known_names(REPO_ROOT)
        try:
            data, rep = venue_lights.convert_zone(src.read_bytes(), v["zone"], known)
        except Exception as ex:   # sin convertir, el escenario sigue cargando (a oscuras)
            data, rep = None, None
            print(f"  [!] luces de {v['zone']}: {ex}")
        written = False
        if data is not None:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            written = True
        elif must_copy:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            written = True
        if written:
            produced.add(rel.as_posix().lower())
        redone += 1
        state[v["zone"]] = {"sig": sig, "escrito": written, "informe": rep.text() if rep else "error"}
        log(f"    luces {state[v['zone']]['informe']}", quiet)
    return produced, state, redone


UI_INPUT_ROOTS = [DATA / "pak" / "mods" / "ui", DATA / "pak" / "mod" / "ui", REPO_ROOT / "mods" / "ui"]


def _compile_frontend_map(src: Path, fallback_dir: Path | None = None) -> dict[Path, bytes]:
    from gh_suite.engines.neversoft.world_tour.ui.compiler.frontend import FrontendError, build_dir
    try:
        import tomllib
        ui = tomllib.loads((src / "mod.toml").read_text(encoding="utf-8")).get("interfaz", {})
        return {Path(k): v for k, v in build_dir(src / "frontend", ui.get("prefijo", "wt"),
                                                tuple(ui.get("propios", ()))).items()}
    except (FrontendError, SyntaxError, ValueError) as ex:
        log(f"  interfaz {src.name}: ERROR en frontend: {ex} (se deja la version anterior)", False)
        if fallback_dir and (fallback_dir / "qb").is_dir():
            return {f.relative_to(fallback_dir): f.read_bytes() for f in (fallback_dir / "qb").glob("frontend_*.qb.xen")}
        return {}


def install_ui_themes(quiet: bool) -> list[str]:
    """Temas de interfaz (pak/mods/ui/<tema> con mod.toml) -> re-wor/mods/ui/<tema>, que carga el juego.
    Copia solo lo que cambio y quita lo que ya no esta en el origen. Tambien compila frontend/*.txt in-place
    para temas que viven directamente en re-wor/mods/ui/<tema>."""
    done = []
    for root in UI_INPUT_ROOTS:
        if not root.is_dir():
            continue
        for src in sorted(root.iterdir()):
            if not src.is_dir() or src.name.startswith("_") or not (src / "mod.toml").exists():
                continue
            dst = MODS / "ui" / src.name
            if dst.resolve() == src.resolve() or src.name in done:
                continue
            # pantallas definidas en texto (frontend/*.txt) -> qb/frontend_<pantalla>.qb.xen del tema instalado
            gen = _compile_frontend_map(src, dst)
            want = {f.relative_to(src) for f in src.rglob("*") if f.is_file()} - set(gen)
            copied = 0
            for rel, data in gen.items():
                b = dst / rel
                if not b.exists() or b.read_bytes() != data:
                    b.parent.mkdir(parents=True, exist_ok=True)
                    b.write_bytes(data)
                    copied += 1
            for rel in sorted(want):
                a, b = src / rel, dst / rel
                if not b.exists() or b.stat().st_size != a.stat().st_size or b.stat().st_mtime < a.stat().st_mtime:
                    b.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(a, b)
                    copied += 1
            if dst.is_dir():
                for f in list(dst.rglob("*")):
                    if f.is_file() and f.relative_to(dst) not in want and f.relative_to(dst) not in gen:
                        f.unlink()
            if gen:
                log(f"  interfaz {src.name}: {len(gen)} pantalla(s) de frontend/ compilada(s)", quiet)
            log(f"  interfaz {src.name}: {len(want) + len(gen)} archivo(s), {copied} actualizado(s) -> re-wor/mods/ui/{src.name}", quiet)
            done.append(src.name)

    # Compilacion in-place para temas que viven directamente en re-wor/mods/ui/<tema> (sin copia en assets/)
    ui_mods_dir = MODS / "ui"
    if ui_mods_dir.is_dir():
        for dst in sorted(ui_mods_dir.iterdir()):
            if not dst.is_dir() or dst.name.startswith("_") or dst.name in done or not (dst / "mod.toml").exists():
                continue
            fe_dir = dst / "frontend"
            if not fe_dir.is_dir() or not any(fe_dir.glob("*.txt")):
                continue
            gen = _compile_frontend_map(dst, dst)
            if not gen:
                continue
            updated = 0
            for rel, data in gen.items():
                b = dst / rel
                if not b.exists() or b.read_bytes() != data:
                    b.parent.mkdir(parents=True, exist_ok=True)
                    b.write_bytes(data)
                    updated += 1
            for old in (dst / "qb").glob("frontend_*.qb.xen"):
                if old.relative_to(dst) not in gen:
                    old.unlink()
            if updated:
                log(f"  interfaz {dst.name}: {len(gen)} pantalla(s) de frontend/ compilada(s) in-place ({updated} actualizada(s))", quiet)
            done.append(dst.name)
    return done


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--personajes", action="store_true",
                    help="registrar los personajes con malla en formato WoR (anade sus piezas a cas_pieces)")
    ap.add_argument("--prueba-cas", action="store_true",
                    help="anadir el personaje 'Prueba CAS' (copia del Skeleton del juego con otra ruta) para "
                         "comprobar que el juego usa el cas_pieces del mod")
    ap.add_argument("--solo-personaje", action="append", default=[], metavar="ID",
                    help="con --personajes, registrar solo este personaje (id o parte del nombre; se puede repetir)")
    ap.add_argument("--sin-canciones", action="store_true", help="no convertir canciones custom")
    ap.add_argument("--force", action="store_true", help="volver a copiar y convertir todo")
    ap.add_argument("--auto", action="store_true", help="modo silencioso (lo usa run_game.bat)")
    a = ap.parse_args(argv)
    quiet = a.auto
    t0 = time.time()
    log("Importando canciones, escenarios y personajes para WoR...", quiet)

    install_ui_themes(quiet)

    if not a.sin_canciones:
        import_songs(a.force, quiet)

    venues, v_copies = scan_venues()
    chars = scan_characters()
    # solo se registran los personajes cuyo modelo puede cargar: malla en formato WoR (las de GHWT y GHWT:DE
    # necesitan conversion) y con --personajes
    loadable = [c for c in chars if c["format"] in ("wor", "wt")]   # las de WT se convierten (skin_to_wor)
    pending = [c for c in chars if c["format"] not in ("wor", "wt")]
    # run_game.bat (--auto) no pasa --personajes: conserva la eleccion de la ultima ejecucion con --personajes
    prev_manifest = OUT_MOD / "importados.json"
    # tambien sin --auto: una ejecucion a mano sin --personajes NO quita los personajes ya registrados
    keep_chars = prev_manifest.exists() and bool(
        json.loads(prev_manifest.read_text(encoding="utf-8")).get("personajes_registrados"))
    if a.solo_personaje:
        want = [w.lower() for w in a.solo_personaje]
        ids = {c["id"].lower() for c in loadable}
        # un id exacto elige solo ese personaje (gerard_way no arrastra a gerard_way_2); si no, por parte del nombre
        loadable = [c for c in loadable if any(
            (c["id"].lower() == w) if w in ids else (w in c["id"].lower() or w in c["name"].lower()) for w in want)]
    elif keep_chars and not a.personajes:   # --auto: los mismos que la ultima vez
        last = set(json.loads(prev_manifest.read_text(encoding="utf-8")).get("personajes_registrados", []))
        loadable = [c for c in loadable if c["id"] in last]
    chars_reg = loadable if (a.personajes or keep_chars) else []
    if a.prueba_cas:
        chars_reg = chars_reg + [{"id": "prueba_cas", "name": "Prueba CAS", "female": 0,
                                  "mesh": "models/re_imp/prueba_cas/body", "cas_src": "models/talent/skeleton",
                                  "skin_src": None, "tex_src": None, "format": "wor", "source": "cas_pieces",
                                  "unused_meshes": []}]
    if loadable and not a.personajes and not keep_chars:
        log(f"  personajes: {len(loadable)} con malla de WoR sin registrar (usa --personajes)", quiet)

    manifest_path = OUT_MOD / "importados.json"
    old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    # el pak principal de cada escenario lo escribe build_venue_paks (con las luces convertidas); el resto
    # (.pab y paks auxiliares de los customs) se copia tal cual
    main_paks = {(REPO_ROOT / v["source"]).resolve() for v in venues}
    copied, produced = sync_copies([c for c in v_copies if c[0].resolve() not in main_paks], a.force, quiet)
    v_produced, lights_state, lights_redone = build_venue_paks(venues, v_copies, old, a.force, quiet)
    produced |= v_produced
    try:
        cas_sha1 = build_cas_archive(chars_reg, quiet)
    except Exception as ex:   # sin el archivo de piezas los personajes no tendrian modelo: no se registran
        print(f"  [!] cas_pieces: {ex}; los personajes no se registran")
        chars_reg, cas_sha1 = [], build_cas_archive([], quiet)

    # archivos que copio una ejecucion anterior y cuyo origen ya no esta: fuera del mod
    removed = 0
    for rel in old.get("files", []):
        if rel not in produced:
            p = OUT_MOD / rel
            if p.exists():
                p.unlink()
                removed += 1

    # Las zonas de los mods de interfaz NO se registran: con una zona mas en Download_Zones (20) el juego se
    # cierra en el splash. tools/port_gh_ui.py pone el escenario del menu en el hueco de una zona de WoR.
    patch_zone_list([v["zone"] for v in venues], quiet, chars_reg, chars)
    qb_src = build_qb(venues, chars_reg)
    qdir = OUT_MOD / "qb"
    qdir.mkdir(parents=True, exist_ok=True)
    (qdir / "re_importados.q").write_text(qb_src, encoding="utf-8", newline="\n")
    try:
        import qbc
        data, _names = qbc.compile_source(qb_src, "re_importados.q")
    except Exception as ex:
        print(f"  [!] no se pudo compilar el registro ({ex}); se deja el anterior")
        return 1
    qb_out = qdir / "re_importados.qb.xen"
    if not qb_out.exists() or qb_out.read_bytes() != data:
        # cambian los escenarios/personajes que ve el juego: copia de la partida antes, por si acaso
        from build_customs import backup_save
        dst = backup_save(REPO_ROOT, "importados")
        if dst:
            log(f"  registro nuevo: copia de la partida en {dst.relative_to(REPO_ROOT)}", quiet)
        qb_out.write_bytes(data)

    (OUT_MOD / "mod.toml").write_text(
        'name = "Escenarios y personajes importados"\nauthor = "universal_mod_converter"\nversion = "2"\n'
        'type = "other"\ndescription = "Escenarios (y personajes, experimental) de otros Guitar Hero y customs de '
        'GHWT:DE, registrados en WoR"\n', encoding="utf-8")
    manifest = {
        "generado": time.strftime("%Y-%m-%d %H:%M:%S"),
        "escenarios": venues,
        "personajes": chars,
        "personajes_registrados": [c["id"] for c in chars_reg],
        "cas_sha1": cas_sha1,
        "luces": lights_state,
        "files": sorted(produced),
        "qb_sha1": hashlib.sha1(data).hexdigest(),
    }
    manifest_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")

    log(f"  escenarios: {len(venues)} registrados", quiet)
    for v in venues:
        log(f"    {v['zone']:<16} {v['title']}", quiet)
    if chars_reg:
        log(f"  personajes: {len(chars_reg)} registrados", quiet)
        for c in chars_reg:
            more = f"  (sin usar: {', '.join(c['unused_meshes'])})" if c["unused_meshes"] else ""
            log(f"    GH_Talent_{c['id']:<20} {c['name']}{more}", quiet)
    if pending:
        log(f"  personajes pendientes de conversion (malla de GHWT/GHWT:DE, WoR no la lee): {len(pending)}", quiet)
        for c in pending:
            log(f"    {c['name']:<24} {c['skin_src']}", quiet)
    log(f"  archivos: {copied} copiados, {lights_redone} escenarios con luces rehechos, {removed} quitados -> "
        f"{OUT_MOD.relative_to(REPO_ROOT)}", quiet)
    log(f"Listo en {time.time() - t0:.1f} s", quiet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
