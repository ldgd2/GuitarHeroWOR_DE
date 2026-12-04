"""La animacion COMUN de World Tour: carpeta re-wor/ani/wt (junto al .exe en la version publicada).

World Tour (wt), Metallica (ghm), Smash Hits (ghsh) y Van Halen (ghvh) guardan la animacion de sus canciones igual:
  * que hace cada clip ("momento" de banda) esta en los scripts GLOBALES del juego (PAK/qb.pab), no en la cancion
  * casi todas las .ska van en el pak de la cancion; unas pocas son comunes y estan en otro pak
Una cancion suelta no basta, asi que aqui se guarda lo que a las canciones les falta, y NADA de lo que ya llevan dentro:

  ani/wt/
    juego.json                    nombre del juego y recuento de lo extraido
    clips.json                    {clip: definicion}: musicos, nodo de partida, animacion, brazos y camaras
    indice.json                   {clave: ruta} de las .ska y .ske de la carpeta
    esqueletos/*.ske.xen          musico y baterista
    comunes/*.ska.xen             las que piden las canciones (o un clip global) y no viajan en el pak de quien las usa

Si una cancion personalizada usa el clip de una cancion del disco, su animacion se lee de esa cancion ya instalada
(mods/songs/world_tour). Los demas juegos no dejan nada en ani/: al convertirlos se leen enteros de su disco a una
carpeta temporal.

Los .json usan los nombres reales cuando se conocen ("@nombre" es una clave; "@0x1234abcd", una sin nombre conocido).
La carpeta sale de la copia del juego del usuario: no se sube al repositorio.

    python tools/extraer_anim.py --src "RUTA/DATA"
"""
from __future__ import annotations

import atexit
import json
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path

from qb_io import QbArray, QbFile, QbMember, QbStruct
from wor_pak import dechnk, read_pak
from wt_chart import qbkey
from wt_song import EXT_QB, find_songs

ROOT = Path(__file__).resolve().parents[2]
ANIM = ROOT / "re-wor" / "ani"          # en la version publicada, ani/ va junto al .exe
SKA, SKE = 0x745DCD45, qbkey(".ske")
LAST = 0x2CB3EF3B
K_ANIMS, K_CHARS = qbkey("anims"), qbkey("characters")
INSTRUMENTOS = {"guitarist": "guitar", "bassist": "bass", "vocalist": "vocals", "drummer": "drum"}
VERSION = 2
ESQUELETOS = ("GH_Rocker_Male_original", "GH_Rocker_Male_Drummer")
INSTALADAS = ROOT / "re-wor" / "mods" / "songs" / "world_tour"


# ------------------------------------------------------------------------------------------------ nombres
class Nombres(dict):
    """{clave: nombre}. Los nombres salen de las listas de claves de tools/ghsdk, si estan instaladas."""

    @classmethod
    def carga(cls) -> "Nombres":
        out = cls()
        for f in (ROOT / "tools" / "ghsdk").glob("**/*keys*.txt"):
            if "node_modules" in f.parts:
                continue
            for linea in f.open(encoding="utf-8", errors="ignore"):
                p = linea.strip().split(maxsplit=1)
                if len(p) == 2 and p[1].isascii() and p[1].isprintable():
                    try:
                        k = int(p[0], 16)
                    except ValueError:
                        continue
                    if k not in out and qbkey(p[1]) == k:
                        out[k] = p[1]
        return out

    def de(self, k: int) -> str:
        k &= 0xFFFFFFFF
        return self.get(k) or f"0x{k:08x}"


def clave(nombre: str) -> int:
    return int(nombre, 16) if re.fullmatch(r"0x[0-9a-f]{8}", nombre) else qbkey(nombre)


# ------------------------------------------------------------------------------------------------ qb <-> json
_PREFIJO = {"qbkey": "@", "qbkey_s": "@s:", "qbkey_p": "@p:", "qskey": "@qs:"}


def a_json(v, kind: str, n: Nombres):
    if isinstance(v, QbStruct):
        out = {}
        for m in v.members:
            k, i = n.de(m.name), 2
            while k in out:
                k, i = f"{n.de(m.name)}#{i}", i + 1
            out[k] = a_json(m.value, m.kind, n)
        return out
    if isinstance(v, QbArray):
        return [a_json(x, v.elem, n) for x in v.values]
    if kind in _PREFIJO:
        return _PREFIJO[kind] + n.de(v)
    if kind == "string":
        return v.decode("latin-1")
    if kind == "float":
        return struct.unpack(">f", struct.pack(">I", v))[0] if isinstance(v, int) else float(v)
    if kind in ("pair", "vector"):
        return {"vec": [float(x) for x in v]}
    if isinstance(v, (bytes, bytearray)):
        return {"hex": bytes(v).hex(), "tipo": kind}
    return v


def de_json(v, float_int: bool = False) -> tuple[str, object]:
    """(tipo, valor) de qb_io."""
    if isinstance(v, dict):
        if set(v) == {"vec"}:
            return ("pair" if len(v["vec"]) == 2 else "vector"), tuple(v["vec"])
        if set(v) == {"hex", "tipo"}:
            return v["tipo"], bytes.fromhex(v["hex"])
        ms = []
        for k, x in v.items():
            kind, val = de_json(x)
            ms.append(QbMember(kind, clave(k.split("#")[0]), val))
        return "struct", QbStruct(ms)
    if isinstance(v, list):
        vals = [de_json(x) for x in v]
        return "array", QbArray(vals[0][0] if vals else "empty", [x for _, x in vals])
    if isinstance(v, str):
        for kind in ("qbkey_s", "qbkey_p", "qskey", "qbkey"):
            if v.startswith(_PREFIJO[kind]):
                return kind, clave(v[len(_PREFIJO[kind]):])
        return "string", v.encode("latin-1")
    if isinstance(v, float):
        return "float", struct.unpack(">I", struct.pack(">f", v))[0] if float_int else v
    return "int", v


# ------------------------------------------------------------------------------------------------ paks
def archivos_pak(pak: Path) -> list[tuple[int, int, bytes]]:
    """[(tipo, clave, datos)] de un pak, entero o partido en .pak + .pab."""
    d = dechnk(pak.read_bytes())
    pab = pak.with_name(pak.name.replace(".pak.", ".pab."))
    if not pab.exists():
        return [(e.type, e.fullname, e.data) for e in read_pak(d)[0]]
    p = dechnk(pab.read_bytes())
    filas = []
    for o in range(0, len(d) - 31, 32):
        r = struct.unpack_from(">8I", d, o)
        if r[0] == LAST or (r[1] == 0 and r[2] == 0):
            break
        filas.append((o + r[1], r))
    if filas and filas[0][1][1] == 0:       # Guitar Hero 5 y Band Hero: las posiciones ya son del .pab
        return [(r[0], r[4], p[r[1]:r[1] + r[2]]) for _, r in filas]
    first = min(o for o, _ in filas)        # el .pab empieza en el primer dato, no donde acaba el .pak
    return [(r[0], r[4], p[o - first:o - first + r[2]]) for o, r in filas]


def es_clip(v) -> bool:
    return isinstance(v, QbStruct) and (isinstance(v.get(K_ANIMS), QbStruct) or isinstance(v.get(K_CHARS), QbArray))


def _qbs(archivos):
    for t, _k, d in archivos:
        if t == EXT_QB:
            try:
                yield QbFile(d)
            except Exception:       # scripts con tipos que no hacen falta aqui
                continue


# ------------------------------------------------------------------------------------------------ extraccion
def _comprimidos(data: Path) -> Path:
    for c in (data, data / "COMPRESSED", data / "DATA" / "COMPRESSED"):
        if (c / "PAK" / "qb.pak.xen").is_file():
            return c
    raise SystemExit(f"{data}: no encuentro COMPRESSED/PAK/qb.pak.xen (hace falta el juego de Xbox 360 extraido)")


def identifica(data: Path) -> tuple[str, str]:
    """(carpeta, nombre) del juego: wt, ghm, ghsh, ghvh. Se reconoce con las fichas de tools/wt_ui."""
    sys.path.insert(0, str(ROOT / "tools" / "wt_ui"))
    import juego
    f = juego.ficha(juego.reconoce(data))
    return f["prefijo"].lower(), f["nombre"]


class _Destino:
    def __init__(self, raiz: Path, n: Nombres):
        self.raiz, self.n, self.indice, self.usados = raiz, n, {}, set()

    def guarda(self, carpeta: str, k: int, ext: str, datos: bytes) -> None:
        if k in self.indice:
            return
        base = re.split(r"[\\/]", self.n.de(k))[-1]
        base = re.sub(r"(\.(ska|ske))?(\.xen)?$", "", base, flags=re.I)
        base = re.sub(r"[^\w.-]", "_", base) or f"{k:08x}"
        rel = f"{carpeta}/{base}{ext}.xen"
        if rel.lower() in self.usados:
            rel = f"{carpeta}/{base}_{k:08x}{ext}.xen"
        self.usados.add(rel.lower())
        p = self.raiz / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(datos)
        self.indice[k] = rel


def _json(p: Path, v) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, indent=1, ensure_ascii=False), encoding="utf-8")


def _ska_que_pide(archivos, cancion: str, clips: dict[int, QbStruct]) -> set[int]:
    """Animaciones que usan los eventos de una cancion (sueltas y las de sus clips)."""
    from wt_clipdefs import _anims_de
    qbs = list(_qbs(archivos))
    propios = {it.name: it.value for q in qbs for it in q.items if es_clip(it.value)}
    perf = next((it for q in qbs if (it := q.find(qbkey(f"{cancion}_performance"))) is not None), None)
    out: set[int] = set()
    if perf is None or not isinstance(perf.value, QbArray) or perf.value.elem != "struct":
        return out
    for ev in perf.value.values:
        par = ev.get(qbkey("params"))
        if not isinstance(par, QbStruct):
            continue
        if isinstance(par.get(qbkey("anim")), int):
            out.add(par.get(qbkey("anim")))
        c = par.get(qbkey("clip"))
        d = propios.get(c) or clips.get(c)
        if d is not None:
            out |= _anims_de(d)
    return out


def extrae(data: Path, dest: Path | None = None, log=print, completo: bool = False,
           personalizadas: Path = ROOT / "song") -> Path:
    """Crea ani/<juego>/ a partir de la carpeta DATA del juego. completo: todas las animaciones, no solo las comunes que
    hacen falta (para un juego que se lee de paso y no se guarda). personalizadas: carpeta con canciones de GHWT:DE; lo
    comun que pidan ellas tambien se guarda."""
    from lista_juego import canciones
    from wt_clipdefs import _anims_de
    data = Path(data)
    comp = _comprimidos(data)
    ident, nombre = identifica(data)
    raiz = Path(dest) if dest else ANIM / ident
    log(f"{nombre} -> {raiz}")
    n = Nombres.carga()
    if not n:
        log("  (sin tools/ghsdk: los archivos se llamaran por su clave; funciona igual)")

    clips: dict[int, QbStruct] = {}
    comunes: dict[int, bytes] = {}
    esqueletos: dict[int, bytes] = {}
    for pak in [*sorted((comp / "PAK").glob("*.pak.xen")), comp / "ZONES" / "global.pak.xen"]:
        if not pak.is_file() or pak.name.lower().startswith("frontend"):      # frontend: los de los menus
            continue
        try:
            archivos = archivos_pak(pak)
        except Exception as e:
            log(f"  {pak.name}: no se lee ({e})")
            continue
        for t, k, d in archivos:
            if t in (SKA, SKE):
                (comunes if t == SKA else esqueletos).setdefault(k, d)
        for q in _qbs(archivos):
            for it in q.items:
                if it.kind == "struct" and es_clip(it.value):
                    clips[it.name] = it.value

    # Que animaciones pide cada cancion y no lleva en su pak
    pedidas = set().union(*(_anims_de(d) for d in clips.values())) & set(comunes)
    de_otra: dict[int, bytes] = {}
    faltan: set[int] = set()
    lista, vistas = canciones(data), set()
    for s in find_songs(comp / "SONGS"):
        if s.name in vistas or s.name.lower() not in lista:
            continue
        vistas.add(s.name)
        archivos = archivos_pak(s.pak_path)
        propias = {k: d for t, k, d in archivos if t == SKA}
        de_otra.update({k: d for k, d in propias.items() if k not in comunes and k not in de_otra})
        faltan |= _ska_que_pide(archivos, s.name, clips) - set(propias)
    for s in find_songs(personalizadas) if personalizadas.is_dir() and not completo else []:
        pedidas |= _ska_que_pide(archivos_pak(s.pak_path), s.name, clips) & set(comunes)
    pedidas |= faltan

    out = _Destino(raiz, n)
    todas = comunes | de_otra
    for k in sorted(todas if completo else pedidas & set(todas)):
        out.guarda("comunes", k, ".ska", todas[k])
    for nom in ESQUELETOS:
        if qbkey(nom) in esqueletos:
            out.guarda("esqueletos", qbkey(nom), ".ske", esqueletos[qbkey(nom)])
    _json(raiz / "clips.json", {n.de(k): a_json(v, "struct", n) for k, v in clips.items()})
    _json(raiz / "indice.json", {f"{k:08x}": v for k, v in sorted(out.indice.items())})
    mb = sum((raiz / v).stat().st_size for v in out.indice.values()) / 1e6
    _json(raiz / "juego.json", {"version": VERSION, "id": ident, "nombre": nombre, "clips": len(clips),
                                "animaciones": len(out.indice) - len(ESQUELETOS), "canciones": len(vistas)})
    log(f"  {len(clips)} clips, {len(out.indice)} archivos ({mb:.0f} MB) para {len(vistas)} canciones")
    return raiz


def juegos_de_bucles(q: QbFile, cancion: str) -> dict[str, dict[str, int]]:
    """{hombre|mujer: {musico: clave del juego de bucles}} que pide la cancion (car_male_anim_struct_<cancion>)."""
    out = {}
    for sexo, s in (("hombre", "male"), ("mujer", "female")):
        it = q.find(qbkey(f"car_{s}_anim_struct_{cancion}"))
        if it is None or not isinstance(it.value, QbStruct):
            continue
        out[sexo] = {}
        for musico, inst in INSTRUMENTOS.items():
            v = it.value.get(qbkey(inst))
            k = v.get(qbkey("anim_set")) if isinstance(v, QbStruct) else None
            if k:
                out[sexo][musico] = k
    return out


# ------------------------------------------------------------------------------------------------ lectura
class AnimOrigen:
    """Una carpeta como ani/wt."""

    def __init__(self, raiz: Path):
        self.raiz = Path(raiz)
        self.id = self._lee("juego.json")["id"]
        self.indice = {int(k, 16): v for k, v in self._lee("indice.json").items()}
        self._clips = {clave(k): v for k, v in self._lee("clips.json").items()}

    def _lee(self, rel: str) -> dict:
        return json.loads((self.raiz / rel).read_text(encoding="utf-8"))

    def clip(self, k: int) -> QbStruct | None:
        v = self._clips.get(k)
        return de_json(v)[1] if v is not None else None

    def archivo(self, k: int) -> bytes | None:
        rel = self.indice.get(k)
        return (self.raiz / rel).read_bytes() if rel else None


class Instaladas:
    """Las animaciones que llevan dentro las canciones de World Tour ya instaladas (en formato de WoR)."""

    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        self._donde: dict[int, tuple[Path, int, int]] | None = None

    def _indice(self) -> dict[int, tuple[Path, int, int]]:
        out = {}
        for p in sorted(self.carpeta.glob("*/data/*_song.pak.xen")):
            with p.open("rb") as f:
                for o in range(0, 1 << 20, 32):
                    r = f.read(32)
                    if len(r) < 32 or r[:4] == b"CHNK":
                        break
                    t, off, tam, _ctx, k, *_ = struct.unpack(">8I", r)
                    if t == LAST or (off == 0 and tam == 0):
                        break
                    if t == SKA:
                        out.setdefault(k, (p, o + off, tam))
        return out

    def archivo(self, k: int) -> bytes | None:
        if self._donde is None:
            self._donde = self._indice()
        if k not in self._donde:
            return None
        p, off, tam = self._donde[k]
        with p.open("rb") as f:
            f.seek(off)
            return f.read(tam)


class Origenes:
    """Varios juegos en orden de preferencia: lo que no tenga el primero se busca en los siguientes y, al final, en las
    canciones instaladas (las personalizadas usan clips de cualquier cancion del disco)."""

    def __init__(self, juegos: list[AnimOrigen], instaladas: Instaladas | None = None):
        self.juegos, self.instaladas = juegos, instaladas

    def __bool__(self) -> bool:
        return bool(self.juegos)

    def clip(self, k: int) -> QbStruct | None:
        return next((c for j in self.juegos if (c := j.clip(k)) is not None), None)

    def archivo(self, k: int) -> bytes | None:
        d = next((d for j in self.juegos if (d := j.archivo(k)) is not None), None)
        return self.instaladas.archivo(k) if d is None and self.instaladas else d


_CACHE: dict[str, Origenes] = {}


def origenes(primero: str | Path | None = None) -> Origenes:
    """ani/wt y, por delante, la carpeta `primero` (la que da carpeta_de)."""
    k = str(primero or "")
    if k not in _CACHE:
        raices = [Path(k)] if k else []
        if (ANIM / "wt" / "juego.json").is_file() and ANIM / "wt" not in raices:
            raices.append(ANIM / "wt")
        _CACHE[k] = Origenes([AnimOrigen(r) for r in raices], Instaladas(INSTALADAS))
    return _CACHE[k]


def carpeta_de(data: Path, log=print) -> Path:
    """La animacion del juego de `data`: World Tour se queda en ani/wt; los demas, en una carpeta temporal que se borra al
    acabar el programa."""
    ident, _ = identifica(Path(data))
    if ident != "wt":
        tmp = Path(tempfile.mkdtemp(prefix=f"ani_{ident}_"))
        atexit.register(shutil.rmtree, tmp, ignore_errors=True)
        return extrae(Path(data), tmp, log, completo=True)
    j = ANIM / "wt" / "juego.json"
    if not j.is_file() or json.loads(j.read_text(encoding="utf-8")).get("version") != VERSION:
        extrae(Path(data), log=log)
        _CACHE.clear()
    return ANIM / "wt"


def asegura(data: Path | None, log=print) -> Origenes:
    """Los origenes para convertir canciones del juego de `data` (None: solo lo que haya en ani/wt)."""
    return origenes(carpeta_de(Path(data), log) if data else None)
