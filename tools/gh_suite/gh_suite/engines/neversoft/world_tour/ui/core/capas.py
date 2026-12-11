"""Contenedores de las plantillas de un juego dentro de las de WoR (Van Halen, Metallica...).

La estructura (scripts, menus, propiedades) es la de WoR; el dibujo es el del juego: su contenedor entero (papel, marco,
dibujos) se copia dentro de la plantilla de WoR en el mismo sitio de la pantalla, con sus imagenes en el pak del tema
(<prefijo><su nombre>: ui_shared y los paks de WoR no pueden crecer) y sus letras registradas en el tema.

z_priority es absoluto (los hijos de la pausa de WoR, z 599, van de 599 a 603): una capa copiada se aplana a una sola
altura para que no tape lo que WoR pone encima (sus fondos van a 10, sus sombras a 40...).
"""
import copy
import struct

import descs
import piezas
from descs import Desc, Node, sprite
from juego import IMG, QB, SHARED
from wt_chart import qbkey


def z(n: Node, valor: float) -> None:
    if n.p is not None:
        n.set(z_priority=valor)
    for k in n.kids():
        z(k, valor)


def _alturas(n: Node, out: list) -> None:
    if n.p is not None:
        v = n.p.get(qbkey("z_priority"))
        if v is not None:
            out.append(struct.unpack(">f", struct.pack(">I", v))[0] if isinstance(v, int) else float(v))
    for k in n.kids():
        _alturas(k, out)


def z_en_orden(n: Node, base: float, margen: float = 0.9) -> None:
    """Como z(), pero conservando el orden de la capa (el centro de la estrella de la pausa va encima de sus puntas): sus
    alturas, ordenadas, pasan a ir de base a base + margen."""
    vals: list[float] = []
    _alturas(n, vals)
    orden = sorted(set(vals))
    paso = margen / max(len(orden) - 1, 1)
    sitio = {v: base + i * paso for i, v in enumerate(orden)}

    def pon(x: Node) -> None:
        if x.p is not None:
            v = x.p.get(qbkey("z_priority"))
            if v is None:
                x.set(z_priority=base)
            else:
                x.set(z_priority=sitio[struct.unpack(">f", struct.pack(">I", v))[0] if isinstance(v, int) else float(v)])
        for k in x.kids():
            pon(k)
    pon(n)


def solo(n: Node, quedan: set[str] | None = None, fuera: set[str] = frozenset()) -> Node:
    """Deja en n solo los hijos nombrados (o quita los de fuera)."""
    c = n.st.get(qbkey("children"))
    if c is not None:
        c.values = [x for x in c.values if (quedan is None or Node(x).id in {qbkey(k) for k in quedan})
                    and Node(x).id not in {qbkey(k) for k in fuera}]
    return n


def nada(n: Node, *rutas: str) -> None:
    for r in rutas:
        n.at(r).gone()


def interruptor(d: Desc, donde: Node, prop: str, ruta: str) -> None:
    """Propiedad que tocan los scripts comunes y aqui no hace nada: un punto invisible."""
    donde.add(sprite(prop.removesuffix("_alpha"), "White", (1, 1), (0, -3000), 0.0).set(rgba=[255, 255, 255, 0]))
    d.prop(prop, ruta, "alpha", "float")


class Suyas:
    """Las plantillas de un juego leidas para la pieza en curso, y las capas que se sacan de ellas."""

    def __init__(self, prefijo: str, juego: str):
        self.prefijo, self.juego = prefijo, juego
        self.d: dict[str, Desc] = {}
        self.t = None           # el taller de la pieza en curso (las plantillas de WoR se cambian sin el)

    def carga(self, t, *nombres: tuple[str, str]) -> None:
        """nombres: (plantilla, pak)."""
        self.t = t
        descs.KEYS.update(t.keys)
        for n, pak in nombres:
            self.d[n] = Desc(t.juego.busca(QB, "uidesc_" + n, pak).data)

    def viste(self, n: Node, paks: tuple[str, ...] = ()) -> None:
        """Sus imagenes al pak del tema y sus letras a las del tema."""
        t = self.t
        tex = n.p.get(qbkey("texture"))
        if isinstance(tex, int):
            # siempre la suya, aunque WoR tenga una con el mismo nombre (dialog_bg de WoR es el cuero marron)
            img = next((x for pk in (*paks, SHARED) if (x := t.juego.por_clave(IMG, tex, pk)) is not None), None)
            if img is not None:
                n.set(texture=t.recurso_nuevo(img, f"{self.prefijo}{descs.base(tex) or f'{tex:08x}'}"))
            elif tex not in piezas._imgs_de_wor(t.wor):
                t.log.append(f"  {self.juego}: imagen {t.keys.get(tex, f'{tex:08x}')} no esta en el juego")
        f = n.p.get(qbkey("font"))
        if isinstance(f, int):
            n.set(font=piezas._letra(t, f))
        for k in n.kids():
            self.viste(k, paks)

    def capa(self, suya: str, nombre: str, pos, alto: float, paks: tuple[str, ...] = (), orden: bool = False,
             **recorte) -> Node:
        """Copia de la raiz de su plantilla como contenedor nuevo, en pos (lo que la raiz de WoR esta desplazada). orden:
        conserva el orden de sus piezas (de alto a alto + 0.9); si no, todas a la misma altura."""
        n = solo(copy.deepcopy(self.d[suya].root), **recorte)
        self.viste(n, paks)
        if orden:
            z_en_orden(n, alto)
        else:
            z(n, alto)
        return n.set(local_id=nombre, pos=pos, hiddenlocal=False)

    def plantilla_tema(self, suya: str, nuevo: str, paks: tuple[str, ...] = (), **recorte) -> Desc:
        """Su plantilla entera (o recortada) como plantilla del tema qb/uidesc_<nuevo con prefijo>, vestida como las capas.
        Devuelve la plantilla para retocarla; se escribe con escribe()."""
        d = Desc(self.d[suya].build())
        solo(d.root, **recorte)
        self.viste(d.root, paks)
        final = self.t.con_prefijo(nuevo)
        viejo = qbkey("uidesc_" + suya)
        d.q.items = [i for i in d.q.items if i.name == viejo]
        d.q.items[0].name = qbkey("uidesc_" + final)
        for m in d.s.members:
            if m.value == viejo:
                m.value = qbkey("uidesc_" + final)
        d.nombre_tema = final
        return d

    def escribe(self, d: Desc) -> None:
        self.t.archivos[f"qb/uidesc_{d.nombre_tema}.qb.xen"] = d.build()
