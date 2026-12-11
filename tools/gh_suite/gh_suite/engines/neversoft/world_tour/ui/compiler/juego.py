"""Un juego de la familia de World Tour como origen de una interfaz.

World Tour, Metallica, Smash Hits y Van Halen (X360) comparten motor, formatos y casi todos los nombres de imagenes,
fuentes y plantillas. El resto de la herramienta (descs.py, wt_*.q) usa siempre los nombres de World Tour, que hacen de
CONTRATO; aqui se resuelve cada nombre en el juego elegido:

  1. con los nombres equivalentes de su ficha (juegos/<id>.toml, seccion [nombres]),
  2. en el pak donde lo tiene World Tour, despues en ui_shared y despues en cualquier pak del juego,
  3. si no esta, en el juego base (normalmente World Tour), si se ha dado su carpeta.

Si tampoco esta alli se lanza Falta y solo se queda sin hacer la pieza que lo pedia (ver piezas.py).
"""
from __future__ import annotations

import copy
import json
import struct
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[8]
sys.path.insert(0, str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor"))
from qb_io import QbFile, QbStruct  # noqa: E402
from wor_pak import PakEntry, dechnk, read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

FICHAS = Path(__file__).resolve().parents[1] / "juegos"
CACHE = Path(__file__).resolve().parents[1] / ".cache"
QB, IMG, FNT = qbkey(".qb"), qbkey(".img"), qbkey(".fnt")
KINDS = {QB: "plantilla", IMG: "imagen", FNT: "fuente"}
LAST = 0x2CB3EF3B
SHARED = "PAK/ui_shared.pak.xen"


class Falta(RuntimeError):
    """El juego (y su base) no tienen algo que una pieza necesita."""


def fichas() -> dict[str, dict]:
    out = {}
    for p in sorted(FICHAS.glob("*.toml")):
        f = tomllib.loads(p.read_text(encoding="utf-8"))
        f["id"] = p.stem
        out[p.stem] = f
    return out


def _mezcla(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = _mezcla(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def ficha(ident: str) -> dict:
    """Ficha con lo heredado ya mezclado (hereda = "world_tour")."""
    todas = fichas()
    if ident not in todas:
        raise SystemExit(f"no hay ficha para '{ident}' (hay: {', '.join(todas)})")
    f = todas[ident]
    if f.get("hereda"):
        base = {k: v for k, v in ficha(f["hereda"]).items() if k not in ("nombres", "reconocer")}
        f = _mezcla(base, f)
    return f


def carpeta(p: Path) -> Path:
    """La carpeta COMPRESSED del juego, dando DATA, la carpeta del juego o la propia COMPRESSED."""
    if not p.is_dir():
        raise SystemExit(f"no existe la carpeta {p}")
    for nivel in ("", "*/", "*/*/", "*/*/*/"):
        for c in ([p] if nivel == "" else sorted(p.glob(nivel.rstrip("/")))):
            for x in (c, c / "COMPRESSED"):
                if (x / SHARED).is_file() and (x / "ZONES").is_dir():
                    return x
    if next(p.rglob("ui_shared.pak.ps3"), None) or next(p.rglob("ui_shared.pak.ps2"), None):
        raise SystemExit(f"{p}: es la version de PlayStation; hace falta la de Xbox 360 (archivos .xen)")
    raise SystemExit(f"{p}: no encuentro COMPRESSED/PAK/ui_shared.pak.xen (extrae antes la imagen del juego de Xbox 360)")


class Juego:
    def __init__(self, ident: str, data: Path, base: "Juego | None" = None):
        self.f = ficha(ident)
        self.id, self.nombre, self.base = ident, self.f["nombre"], base
        self.prefijo: str = self.f["prefijo"]   # nombres propios del tema: re_<prefijo>_..., <prefijo>_frontend.pak
        self.root = carpeta(Path(data))
        self._paks: dict[str, list[PakEntry]] = {}
        self._partidos: dict[str, tuple[list[tuple], bytes]] = {}
        self._indice: dict[str, list[str]] | None = None
        self.prestado: dict[str, str] = {}      # "imagen X" -> juego del que salio

    # ------------------------------------------------------------------ paks
    def existe(self, rel: str) -> bool:
        return (self.root / rel).is_file()

    def pak(self, rel: str) -> list[PakEntry]:
        k = rel.lower()
        if k not in self._paks:
            p = self.root / rel
            self._paks[k] = read_pak(dechnk(p.read_bytes()))[0] if p.is_file() else []
        return self._paks[k]

    def indice(self) -> dict[str, list[str]]:
        """'tipo:nombre' -> paks que lo llevan. Recorre todos los paks del juego una vez y lo guarda en .cache/."""
        if self._indice is not None:
            return self._indice
        files = sorted(p for d in ("PAK", "ZONES") for p in (self.root / d).glob("*.pak.xen")
                       if not (p.parent / p.name.replace(".pak.", ".pab.")).exists())
        firma = [len(files), sum(p.stat().st_size for p in files)]
        dst = CACHE / f"{self.id}_{qbkey(str(self.root)):08x}.json"
        if dst.is_file():
            old = json.loads(dst.read_text(encoding="utf-8"))
            if old["firma"] == firma:
                self._indice = old["indice"]
                return self._indice
        out: dict[str, list[str]] = {}
        for p in files:
            try:
                ents = read_pak(dechnk(p.read_bytes()))[0]
            except Exception:       # paks de otro formato (animaciones, audio): no llevan interfaz
                continue
            rel = f"{p.parent.name}/{p.name}"
            for e in ents:
                if e.type in KINDS:
                    out.setdefault(f"{e.type:08x}:{e.name:08x}", []).append(rel)
        dst.parent.mkdir(exist_ok=True)
        dst.write_text(json.dumps({"firma": firma, "indice": out}), encoding="utf-8")
        self._indice = out
        return out

    # ------------------------------------------------------------------ busquedas
    def nombres(self, nombre: str) -> list[str]:
        """Como puede llamarse en este juego un nombre del contrato."""
        v = {k.lower(): x for k, x in self.f.get("nombres", {}).items()}.get(nombre.lower(), [])
        return ([v] if isinstance(v, str) else list(v)) + [nombre]

    def propio(self, tipo: int, nombre: str, *paks: str) -> PakEntry | None:
        # por orden de nombres: el equivalente de la ficha manda aunque el juego traiga tambien uno con el de World Tour
        for n in self.nombres(nombre):
            k = qbkey(n)
            for rel in (*paks, SHARED):
                for e in self.pak(rel):
                    if e.type == tipo and e.name == k:
                        return e
            for rel in self.indice().get(f"{tipo:08x}:{k:08x}", []):
                return next(e for e in self.pak(rel) if e.type == tipo and e.name == k)
            if tipo == FNT and (d := self._fuente_de_zona(n)) is not None:
                return PakEntry(FNT, 0, qbkey(nombre), qbkey(nombre), 0, 0, d, 4096)
        return None

    def busca(self, tipo: int, nombre: str, *paks: str) -> PakEntry:
        """Entrada del pak (copia) con el nombre del contrato."""
        e = self.propio(tipo, nombre, *paks)
        if e is None:
            if self.base is None:
                raise Falta(f"{KINDS[tipo]} {nombre}")
            e = self.base.busca(tipo, nombre, *paks)
            self.prestado[f"{KINDS[tipo]} {nombre}"] = self.base.nombre
        e = copy.copy(e)
        if e.name != qbkey(nombre):
            e.name = e.fullname = qbkey(nombre)
        return e

    def por_clave(self, tipo: int, clave: int, pak: str) -> PakEntry | None:
        """Entrada de un pak por su clave, del juego o de su base (las que nombra una plantilla)."""
        e = next((copy.copy(x) for x in self.pak(pak) if x.type == tipo and x.name == clave), None)
        return e or (self.base.por_clave(tipo, clave, pak) if self.base else None)

    def img(self, nombre: str, *paks: str) -> PakEntry:
        return self.busca(IMG, nombre, *paks)

    def plantilla(self, nombre: str, *paks: str, props: tuple[str, ...] = ()) -> PakEntry:
        """uidesc_<nombre>. Si le falta alguna propiedad que usan los scripts, se toma la del juego base."""
        e = self.busca(QB, "uidesc_" + nombre, *paks)
        faltan = [p for p in props if p.lower() not in propiedades(e.data)]
        if faltan:
            if self.base is None:
                raise Falta(f"plantilla {nombre}: sin {', '.join(faltan)}")
            e = self.base.plantilla(nombre, *paks, props=props)
            self.prestado[f"plantilla {nombre} (la suya no tiene {', '.join(faltan[:3])})"] = self.base.nombre
        return e

    # ------------------------------------------------------------------ paks partidos (.pak + .pab)
    def _partido(self, rel: str) -> tuple[list[tuple], bytes]:
        if rel not in self._partidos:
            self._partidos[rel] = self._lee_partido(rel)
        return self._partidos[rel]

    def _lee_partido(self, rel: str) -> tuple[list[tuple], bytes]:
        idx = dechnk((self.root / rel).read_bytes())
        pab = dechnk((self.root / rel.replace(".pak.", ".pab.")).read_bytes())
        rows = []
        for p in range(0, len(idx) - 31, 32):
            r = struct.unpack_from(">8I", idx, p)
            if r[0] == LAST or (r[1] == 0 and r[2] == 0):
                break
            rows.append((p + r[1], r))
        first = min(o for o, _r in rows)        # el .pab empieza en el primer dato, no donde acaba el .pak
        if max(o + r[2] for o, r in rows) - first > len(pab):     # Band Hero: posiciones absolutas, no desde cada fila
            first = min(r[1] for _o, r in rows)
            return [(r[1] - first, r) for _o, r in rows], pab
        return [(o - first, r) for o, r in rows], pab

    def qb_global(self, nombre: str) -> bytes:
        """Un qb del qb.pak del juego."""
        for n in self.nombres(nombre):
            for o, r in self._partido("PAK/qb.pak.xen")[0]:
                if r[5] == qbkey(n):
                    data = self._partido("PAK/qb.pak.xen")[1][o:o + r[2]]
                    if struct.unpack_from(">I", data, 0x20)[0] != qbkey(n):
                        raise RuntimeError(f"{n}: el dato del qb.pab no es el esperado")
                    return data
        if self.base is None:
            raise Falta(f"qb {nombre}")
        self.prestado[f"qb {nombre}"] = self.base.nombre
        return self.base.qb_global(nombre)

    def _fuente_de_zona(self, nombre: str) -> bytes | None:
        if not self.existe("ZONES/global.pab.xen"):     # Guitar Hero 5: sin partir y sin fuentes
            return None
        rows, pab = self._partido("ZONES/global.pak.xen")
        for o, r in rows:
            if r[0] == FNT and r[4] == qbkey(nombre):
                data = pab[o:o + r[2]]
                if data[0x14:0x18] != bytes.fromhex("000200a8"):
                    raise RuntimeError(f"{nombre}: lo que hay en global.pab no es una fuente")
                return data
        return None

    def fuente_global(self, nombre: str) -> bytes:
        """Una fuente de la zona global o, si alli no esta, de cualquier pak del juego."""
        for n in self.nombres(nombre):
            if (d := self._fuente_de_zona(n)) is not None:
                return d
        if (e := self.propio(FNT, nombre)) is not None:
            return e.data
        if self.base is None:
            raise Falta(f"fuente {nombre}")
        self.prestado[f"fuente {nombre}"] = self.base.nombre
        return self.base.fuente_global(nombre)


def propiedades(qb: bytes) -> set[str]:
    """Nombres (o claves 0x...) de las propiedades de una plantilla; se comparan por clave."""
    q = QbFile(qb)
    root = next(i.value for i in q.items if isinstance(i.value, QbStruct) and i.value.get(qbkey("props")) is not None)
    return _Claves(p.get(qbkey("name")) for p in root.get(qbkey("props")).values)


class _Claves(set):
    def __contains__(self, nombre) -> bool:
        return super().__contains__(qbkey(nombre) if isinstance(nombre, str) else nombre)


def reconoce(data: Path) -> str:
    """Que juego es una carpeta, por sus zonas (seccion reconocer de cada ficha)."""
    zonas = {p.name.split(".")[0].lower() for p in (carpeta(data) / "ZONES").glob("*.pak.xen")}
    votos = {i: len(zonas & {z.lower() for z in f["reconocer"]}) / len(f["reconocer"])
             for i, f in fichas().items() if f.get("reconocer")}
    mejor = max(votos, key=votos.get)
    if votos[mejor] < 0.5:
        raise SystemExit("no reconozco el juego por sus escenarios; dilo con --juego")
    return mejor
