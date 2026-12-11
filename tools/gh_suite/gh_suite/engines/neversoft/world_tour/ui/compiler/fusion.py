"""Plantillas de un juego del mismo motor que Warriors of Rock (Guitar Hero 5, Band Hero) en el sitio de las de WoR.

Esos juegos tienen las mismas plantillas (uidesc_*) con los mismos nombres y casi las mismas propiedades. Se pone la del
juego entera, asi que el aspecto es exactamente el suyo, y se le anade al final lo que los scripts de WoR tocan y ella no
tiene: los nodos de WoR de esas propiedades y alias, ocultos. Los scripts de WoR no se enteran del cambio.

  funde()      una plantilla
  Fusion.pak() un pak de WoR entero: plantillas, imagenes con el mismo nombre y las imagenes nuevas que pidan
"""
from __future__ import annotations

import copy
import struct
from pathlib import Path
from typing import Callable

import descs
from descs import Desc, Node
from juego import FNT, IMG, QB, SHARED, Falta
from qb_io import QbArray, QbFile, QbMember, QbStruct
from wor_pak import PakEntry, chnk, compact_pak, dechnk, read_pak, write_pak
from wt_chart import qbkey

PROPS, ALIASES, PATH, NAME = (qbkey(x) for x in ("props", "aliases", "path", "name"))
TEXTURE, FONT, DESC, LOCAL, INDEX = (qbkey(x) for x in ("texture", "font", "desc", "validatelocalid", "index"))
BLANCO = qbkey("White")


# ------------------------------------------------------------------------------------------------ una plantilla
def nodo(raiz: Node, ruta: QbArray) -> Node | None:
    """El nodo al que lleva la ruta de una propiedad o de un alias."""
    cur = raiz
    for paso in ruta.values[1:]:
        kids = cur.kids()
        i = paso.get(INDEX)
        if i is None or i >= len(kids):
            return None
        cur = kids[i]
    return cur


def ruta_de(raiz: Node, destino: Node) -> QbArray | None:
    def busca(n: Node, pasos: list[QbStruct]) -> list[QbStruct] | None:
        if n.st is destino.st:
            return pasos
        for i, k in enumerate(n.kids()):
            r = busca(k, pasos + [QbStruct([QbMember("int", INDEX, i), QbMember("qbkey", LOCAL, k.id or 0),
                                            QbMember("qbkey", qbkey("includeparentowned"), qbkey("false"))])])
            if r is not None:
                return r
        return None
    r = busca(raiz, [QbStruct([QbMember("qbkey", LOCAL, raiz.id)])])
    return QbArray("struct", r) if r is not None else None


def recorre(n: Node):
    yield n
    for k in n.kids():
        yield from recorre(k)


def lista(s: QbStruct, clave: int) -> list[QbStruct]:
    v = s.get(clave)
    return [x for x in v.values if isinstance(x, QbStruct)] if isinstance(v, QbArray) else []


def pon(st: QbStruct, clave: int, valor) -> None:
    for m in st.members:
        if m.name == clave:
            m.value = valor


def anade(d: Desc, clave: int, st: QbStruct) -> None:
    for m in d.s.members:
        if m.name == clave:
            if not isinstance(m.value, QbArray) or m.value.elem != "struct":
                m.kind, m.value = "array", QbArray("struct", [])
            m.value.values.append(st)
            return
    d.s.members.append(QbMember("array", clave, QbArray("struct", [st])))


def alias(d: Desc, nombre: str, n: Node) -> None:
    """Alias nuevo de la plantilla: un script lo busca con Desc_ResolveAlias."""
    for x in lista(d.s, ALIASES):
        if x.get(NAME) == qbkey(nombre):
            pon(x, PATH, ruta_de(d.root, n))
            return
    anade(d, ALIASES, QbStruct([QbMember("array", PATH, ruta_de(d.root, n)), QbMember("qbkey", NAME, qbkey(nombre))]))


def apaga(n: Node) -> None:
    """Un nodo oculto no necesita su imagen ni su material: asi no hay que traerlos."""
    for x in recorre(n):
        x.p.members = [m for m in x.p.members if m.name != qbkey("material")]
        pon(x.p, TEXTURE, BLANCO)


def quita(n: Node, *rutas: str) -> None:
    """Fuera de la vista, y sin pedir sus imagenes. Sin rutas, el propio nodo."""
    for x in [n.at(r) for r in rutas] or [n]:
        apaga(x)
        x.gone()


def a_la_vista(n: Node):
    if n.p.get(qbkey("hiddenlocal")) == qbkey("true"):
        return
    yield n
    for k in n.kids():
        yield from a_la_vista(k)


def funde(gd: bytes, wd: bytes, retoca: Callable[[Desc, Desc], None] | None = None,
          iguala: dict[str, str] | None = None) -> tuple[Desc, list[str]]:
    """Plantilla del juego (gd) con todo lo que tiene la de WoR (wd).

    retoca(d, w) cambia la del juego antes de completarla: si cuelga de ella un nodo de w, sus propiedades y alias van a
    ese nodo. iguala: propiedad o alias de WoR -> el de la plantilla del juego que hace lo mismo (o la ruta de un nodo);
    si la del juego ya lo tiene, se cambia de sitio."""
    d, w = Desc(gd), Desc(wd)
    if retoca:
        retoca(d, w)
    iguala = {qbkey(a): b for a, b in (iguala or {}).items()}
    ocultos: list[str] = []
    por_id: dict[int, list[Node]] = {}
    for n in recorre(d.root):
        por_id.setdefault(n.id, []).append(n)
    visibles = {id(n.st) for n in a_la_vista(d.root)}

    def mudado(x: QbStruct, org: Node) -> Node | None:
        """El nodo de retoca que hace lo del que se quito: se llama igual, es de la misma clase y se ve."""
        n = nodo(d.root, x.get(PATH))
        if n is None or id(n.st) in visibles:
            return None
        v = [m for m in por_id.get(org.id, []) if id(m.st) in visibles and m.p.get(qbkey("Type")) == org.p.get(qbkey("Type"))]
        return v[0] if len(v) == 1 else None
    pendientes: list[tuple[int, QbStruct, Node]] = []

    def a_nodo(clave: int, x: QbStruct, destino: Node) -> None:
        y = copy.deepcopy(x)
        pon(y, PATH, ruta_de(d.root, destino))
        anade(d, clave, y)

    for clave in (PROPS, ALIASES):
        tiene = {x.get(NAME): x for x in lista(d.s, clave)}
        for x in lista(w.s, clave):
            k = x.get(NAME)
            if k in tiene:
                org = nodo(w.root, x.get(PATH))
                if k not in iguala and org is not None and (m := mudado(tiene[k], org)):
                    pon(tiene[k], PATH, ruta_de(d.root, m))
                if k not in iguala:
                    continue
                y = d.s.get(clave).values
                y[:] = [z for z in y if z.get(NAME) != k]
            org = nodo(w.root, x.get(PATH))
            if org is None:
                continue
            if k in iguala:
                igual = [y for y in lista(d.s, clave) if y.get(NAME) == qbkey(iguala[k])]
                for y in igual:
                    z = copy.deepcopy(y)
                    pon(z, NAME, k)
                    anade(d, clave, z)
                if not igual:
                    a_nodo(clave, x, d.root if iguala[k] == "" else d.root.at(iguala[k]))
                continue
            mismos = por_id.get(org.id, [])
            mismos = [m for m in mismos if id(m.st) in visibles] or mismos
            if org.st is w.root.st:
                mismos = [d.root]
            if len(mismos) == 1 and mismos[0].p.get(qbkey("Type")) == org.p.get(qbkey("Type")):
                a_nodo(clave, x, mismos[0])
                continue
            pendientes.append((clave, x, org))
    if pendientes:
        # solo las ramas de WoR que hacen falta: el camino hasta cada nodo, y lo que cuelgue de un alias
        quedan: set[int] = set()
        for clave, x, org in pendientes:
            cur = w.root
            quedan.add(id(cur.st))
            for paso in x.get(PATH).values[1:]:
                cur = cur.kids()[paso.get(INDEX)]
                quedan.add(id(cur.st))
            if clave == ALIASES:
                quedan |= {id(n.st) for n in recorre(org)}
        copias: dict[int, Node] = {}

        def copia(n: Node) -> Node:
            st = QbStruct([QbMember("struct", qbkey("props"), copy.deepcopy(n.p))])
            c = Node(st)
            copias[id(n.st)] = c
            for k in n.kids():
                if id(k.st) in quedan:
                    c.add(copia(k))
            return c

        r = copia(w.root)
        apaga(r)
        r.set(local_id="re_wor").gone()
        d.root.add(r)
        for clave, x, org in pendientes:
            a_nodo(clave, x, copias[id(org.st)])
            ocultos.append(descs.KEYS.get(x.get(NAME), f"{x.get(NAME):08x}"))
    return d, ocultos


def pasa(destino: Node, origen: Node, **props) -> Node:
    """Cuelga de destino una copia de origen (con todo lo suyo)."""
    n = Node(copy.deepcopy(origen.st))
    if props:
        n.set(**props)
    return destino.add(n)


# ------------------------------------------------------------------------------------------------ paks
def claves(d: bytes) -> set[int]:
    n = len(d) // 4
    return set(struct.unpack(f">{n}I", d[:n * 4]))


def valores(v) -> set[int]:
    """Claves que nombra una plantilla, sin los nombres de sus nodos (muchos se llaman como una imagen)."""
    if isinstance(v, QbStruct):
        out = set()
        for m in v.members:
            if m.name not in (LOCAL, qbkey("local_id")):
                out |= {m.value} if m.kind == "qbkey" else valores(m.value)
        return out
    if isinstance(v, QbArray):
        return set().union(*(valores(x) if isinstance(x, (QbStruct, QbArray)) else {x} for x in v.values if not isinstance(x, (bytes, str, tuple))))
    return set()


BOTONES = qbkey("buttons_x360")     # los dibujos de los botones estan en otro orden: se quedan los de WoR


class Crece(RuntimeError):
    """El pak no cabe en el tamano del de WoR."""


def es_plantilla(d: bytes) -> bool:
    return any(isinstance(i.value, QbStruct) and i.value.get(qbkey("elements")) is not None for i in QbFile(d).items)


class Fusion:
    """Los paks de WoR con el aspecto del juego. t = piezas.Taller.

    retoques: plantilla -> funcion(d, w) o (funcion, iguala), sobre la del juego (ver funde)
    wor: plantilla -> funcion(d, f), sobre la de WoR: las que el juego no tiene o arma de otra manera. f.de(nombre) da
         cualquier plantilla del juego, para coger sus nodos
    deja: plantillas que se quedan como en WoR."""

    def __init__(self, t, retoques: dict, wor: dict, deja: set[str] = frozenset()):
        descs.KEYS.update(t.keys)
        self.t, self.j = t, t.juego
        self.retoques = {qbkey("uidesc_" + k): (v if isinstance(v, tuple) else (v, {})) for k, v in retoques.items()}
        self.solo_wor = {qbkey("uidesc_" + k): v for k, v in wor.items()}
        self.deja = {qbkey("uidesc_" + k) for k in deja}
        self.scripts = claves(dechnk((t.wor / "pak/qb.pab.xen").read_bytes()))
        self.comunes: dict[int, bytes] = {}          # imagenes de ui_shared tal como quedan
        self.prefijo = t.juego.prefijo + "_"
        self.traidas: dict[int, str] = {}            # textura del juego -> recurso ya en el pak comun
        self.ensaya = False
        self.piden: dict[int, set[str]] = {}         # textura del juego -> paks que la necesitan

    def ensayo(self, haz: Callable[[], None]) -> None:
        """Una vuelta sin armar nada, para saber que imagenes piden varios paks. Esas van en el pak comun: si dos paks llevan
        una imagen con el mismo nombre, al descargar uno se borra la del otro y el juego se cierra al pintarla."""
        self.ensaya = True
        archivos, log = dict(self.t.archivos), list(self.t.log)
        haz()
        self.t.archivos.clear()
        self.t.archivos.update(archivos)
        self.t.log[:] = log
        self.ensaya = False

    def nombre(self, k: int) -> str:
        return descs.base(k) or f"{k:08x}"

    def imagen(self, k: int, *paks: str) -> bytes | None:
        for rel in (*paks, SHARED):
            for e in self.j.pak(rel):
                if e.type == IMG and k in (e.name, e.fullname):
                    return e.data
        for rel in self.j.indice().get(f"{IMG:08x}:{k:08x}", []):
            return next(e.data for e in self.j.pak(rel) if e.type == IMG and e.name == k)
        return None

    def de(self, nombre: str, *paks: str) -> Desc:
        return Desc(self.j.plantilla(nombre, *paks).data)

    def plantilla(self, k: int, wd: bytes, *paks: str) -> bytes | None:
        """La plantilla k ya hecha; None = se queda la de WoR."""
        if k in self.deja or not es_plantilla(wd):
            return None
        nombre = self.nombre(k)
        gd = next((e.data for rel in (*paks, SHARED) for e in self.j.pak(rel) if e.type == QB and e.name == k), None)
        if gd is None:
            for rel in self.j.indice().get(f"{QB:08x}:{k:08x}", []):
                gd = next(e.data for e in self.j.pak(rel) if e.type == QB and e.name == k)
                break
        if gd is None or k in self.solo_wor:
            if k not in self.solo_wor:
                return None
            d = Desc(wd)
            self.solo_wor[k](d, self)
            return d.build()
        if gd == wd:
            return None
        retoca, iguala = self.retoques.get(k, (None, {}))
        d, ocultos = funde(gd, wd, retoca, iguala)
        if ocultos:
            self.t.log.append(f"  {nombre}: de WoR y ocultas: {', '.join(ocultos)}")
        return d.build()

    def guarda_comunes(self, rel: str, ents: list[PakEntry]) -> None:
        if rel.endswith("ui_shared.pak.xen"):
            self.comunes = {c: e.data for e in ents if e.type == IMG for c in (e.name, e.fullname)}

    def pak(self, rel: str, *paks: str, anade: bool = True, quita: bool = True) -> bytes:
        """anade = False: el pak no admite entradas nuevas (ui_shared, z_in_game); lo nuevo va en el pak comun."""
        raw = (self.t.wor / rel).read_bytes()
        orig = dechnk(raw)
        ents, last, first = read_pak(orig)
        hechas = 0
        for e in ents:
            if e.type == QB and (d := self.plantilla(e.name, e.data, *paks)) is not None:
                if len(d) and d != e.data:
                    e.data, hechas = d, hechas + 1
        # imagenes y fuentes que se llaman igual: en su sitio, si caben en el de WoR
        propias: dict[int, PakEntry] = {}
        cambiadas = 0
        for e in ents:
            if e.type == IMG:
                g = self.imagen(e.name, *paks)
                if g is not None and g != e.data and len(g) <= len(e.data):
                    e.data, cambiadas = g, cambiadas + 1
                propias[e.name] = propias[e.fullname] = e
            elif e.type == FNT and e.name != BOTONES and (f := self.j.propio(FNT, self.nombre(e.name), *paks)) and len(f.data) <= len(e.data):
                e.data = f.data
        # las que piden las plantillas
        nuevas: dict[int, bytes] = {}
        for e in ents:
            if e.type != QB:
                continue
            q = QbFile(e.data)
            usa: set[int] = set()

            def junta(v) -> None:
                if isinstance(v, QbStruct):
                    for m in v.members:
                        if m.kind == "qbkey" and m.name == TEXTURE:
                            usa.add(m.value)
                        else:
                            junta(m.value)
                elif isinstance(v, QbArray):
                    for x in v.values:
                        junta(x)
            for i in q.items:
                junta(i.value)
            tabla: dict[int, int] = {}
            for k in usa:
                g = self.imagen(k, *paks)
                if g is None:
                    continue
                hay = propias[k].data if k in propias else self.comunes.get(k)
                if hay == g:
                    continue
                if k in self.traidas:
                    tabla[k] = qbkey(self.traidas[k])
                    continue
                nuevas[k] = g
                tabla[k] = qbkey(self.prefijo + self.nombre(k).lower())
            if tabla:
                for i in q.items:
                    descs.replace_keys(i.value, tabla)
                e.data = q.build()
        for k in nuevas:
            self.piden.setdefault(k, set()).add(rel)
        if self.ensaya:
            self.guarda_comunes(rel, ents)
            return raw
        # fuera las de WoR que ya no pide nadie
        if quita and anade:
            usadas = set(self.scripts)
            for e in ents:
                if e.type == QB:
                    for i in QbFile(e.data).items:
                        usadas |= valores(i.value)
                elif e.type != IMG:
                    usadas |= claves(e.data)
            sobran = [e for e in ents if e.type == IMG and not {e.name, e.fullname} & usadas]
            ents = [e for e in ents if not any(e is s for s in sobran)]
        modelo = next((e for e in ents if e.type == IMG), None)

        def arma(dentro: list[int]) -> bytes:
            mas = [PakEntry(IMG, modelo.ctx, (c := qbkey(self.prefijo + self.nombre(k).lower())), c, modelo.parent,
                            modelo.flags, nuevas[k], 4096) for k in dentro] if modelo else []
            return write_pak(ents + mas, header_area=first, last=last)

        dentro = sorted((k for k in nuevas if len(self.piden[k]) == 1), key=lambda k: len(nuevas[k])) if anade and modelo else []
        if anade:
            while len(out := arma(dentro)) > len(orig):
                if not dentro:
                    raise Crece(f"{rel}: crece ({len(out)} > {len(orig)})")
                dentro.pop()
        else:
            out = compact_pak(orig, {e.fullname: e.data for e in ents})
            if len(out) > len(orig):
                raise Crece(f"{rel}: crece ({len(out)} > {len(orig)})")
        fuera = 0
        for k, g in nuevas.items():
            if k not in dentro:
                n = self.prefijo + self.nombre(k).lower()
                self.traidas[k] = n
                self.t.recurso(PakEntry(IMG, 0, 0, 0, 0, 0, g, 4096), n)
                fuera += len(g)
        self.guarda_comunes(rel, ents)
        self.t.log.append(f"{rel}: {hechas} plantillas, {cambiadas} imagenes con el mismo nombre, {len(dentro)} nuevas dentro y "
                          f"{len(nuevas) - len(dentro)} en el pak comun ({fuera // 1024} KB), {len(out)} bytes (original {len(orig)})")
        return chnk(out) if raw[:4] == b"CHNK" else out


def paks_con(t, wor: Path, carpeta: str = "pak") -> list[str]:
    """Paks de pantalla de WoR."""
    return [f"{carpeta}/{p.name}" for p in sorted((wor / carpeta).glob("*.pak.xen"))
            if not (p.parent / p.name.replace(".pak.", ".pab.")).exists()]
