"""Dibuja una plantilla uidesc_* en un PNG sin abrir el juego: la del disco (para ver como es la pantalla original) o la
de un tema ya hecho (para ver como ha quedado).

    python tools/wt_ui/vista.py --data "<juego>" --pak PAK/setlist.pak.xen Setlist_B salida.png
    python tools/wt_ui/vista.py --tema re-wor/mods/ui/GH_SmashHits --pak pak/songlist.pak.xen songlist salida.png

Aproximado: coloca sprites y textos con su ancla, giro, escala y orden z; no hace materiales, mascaras ni menus con
desplazamiento. Sirve para comparar posiciones y colores, no para dar por buena una pantalla sin verla en el juego.
"""
from __future__ import annotations

import argparse
import math
import re
import struct
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parents[1]
ROOT = AQUI.parents[6]
sys.path[:0] = [str(AQUI), str(ROOT / "tools"), str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor"), str(ROOT / "DEStudio")]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from descs import Desc, Node  # noqa: E402
from editor.formats.texture import decode  # noqa: E402
from editor.ui.gameimg import _texinfo  # noqa: E402
from juego import FNT, IMG, QB, Juego, reconoce  # noqa: E402
from qb_io import QbArray  # noqa: E402
from wor_pak import dechnk, read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

W, H = 1280, 720


class Fuentes:
    """Letras de un .fnt como imagen."""

    def __init__(self):
        self.hechas: dict[int, tuple] = {}

    def carga(self, clave: int, d: bytes):
        if clave not in self.hechas:
            cmap = struct.unpack_from(">65536H", d, 0x18)
            t = d.find(b"\x0a\x28", 0x200A8 + (max(cmap) + 1) * 36 - 36)
            img = decode(d[t:], _texinfo(d[t:]), 4096)
            self.hechas[clave] = (d, cmap, img, struct.unpack_from(">5f", d, 0))
        return self.hechas[clave]

    def linea(self, f, txt: str, extra: float = 0) -> Image.Image:
        d, cmap, img, (_a, sp, esp, _b, alto) = f
        aw, ah = img.size
        gl, x = [], 0.0
        for c in txt:
            g = cmap[ord(c)] if ord(c) < 65536 else 0
            if not g:
                x += sp or alto * 0.3
                continue
            u0, v0, u1, v1, w, h, baja, ox, av = struct.unpack_from(">9f", d, 0x200A8 + g * 36)
            gl.append((x + ox, h, baja, img.crop((round(u0 * aw), round(v0 * ah), round(u1 * aw), round(v1 * ah)))))
            x += w + av + esp + extra
        sube = max([h - b for _, h, b, _ in gl], default=alto * 0.8)
        out = Image.new("RGBA", (max(1, math.ceil(x) + 4), max(1, math.ceil(max(alto, sube + max([b for _, _, b, _ in gl], default=0))))))
        for gx, h, b, im in gl:
            if im.width and im.height:
                out.alpha_composite(im, (max(0, round(gx)), max(0, round(sube - (h - b)))))
        return out


class Origen:
    """De donde salen imagenes, letras y textos. capas: listas de entradas de pak, la primera manda."""

    def __init__(self, juego: Juego | None, entradas, textos: dict[int, str]):
        self.j, self.textos = juego, textos
        self.por = {}
        for e in entradas:
            self.por.setdefault((e.type, e.name), e.data)
            self.por.setdefault((e.type, e.fullname), e.data)
        self.img: dict[int, Image.Image | None] = {}

    def dato(self, tipo: int, clave: int) -> bytes | None:
        d = self.por.get((tipo, clave))
        if d is None and self.j:
            for rel in self.j.indice().get(f"{tipo:08x}:{clave:08x}", []):
                d = next(e.data for e in self.j.pak(rel) if e.type == tipo and e.name == clave)
                break
            else:
                if tipo == FNT:
                    rows, pab = self.j._partido("ZONES/global.pak.xen")
                    d = next((pab[o:o + r[2]] for o, r in rows if r[0] == FNT and r[4] == clave), None)
        return d

    def imagen(self, clave: int) -> Image.Image | None:
        if clave not in self.img:
            d = self.dato(IMG, clave)
            try:
                self.img[clave] = decode(d, _texinfo(d), 4096) if d else None
            except Exception:
                self.img[clave] = None
        return self.img[clave]


def _fl(v, por: float) -> float:
    if v is None:
        return por
    return struct.unpack(">f", struct.pack(">I", v))[0] if isinstance(v, int) else float(v)


def _par(v, por=(0.0, 0.0)):
    if v is None:
        return por
    if isinstance(v, QbArray):
        return tuple(_fl(x, 0) for x in v.values)
    return tuple(float(x) for x in v)


class Vista:
    def __init__(self, o: Origen, cambios: dict[str, dict] | None = None, fondo=(40, 40, 60)):
        self.o, self.fu, self.lista = o, Fuentes(), []
        self.cambios = {qbkey(k): v for k, v in (cambios or {}).items()}
        self.fondo = fondo
        self.faltan: set[int] = set()

    def nodo(self, n: Node, m, pd, z: float, alfa: float, orden: list[int], pos_menu=None) -> None:
        """m: matriz 2x3 del padre (esquina superior izquierda de su caja); pd: tamano del padre."""
        p = {x.name: x.value for x in n.p.members}
        g = lambda k: p.get(qbkey(k))  # noqa: E731
        camb = self.cambios.get(g("local_id"), {})
        if g("hiddenlocal") == qbkey("true") or camb.get("oculto"):
            return
        dims = _par(g("dims"), (0, 0))
        just, anc = _par(g("just"), (-1, -1)), _par(g("pos_anchor"), (-1, -1))
        pos, esc = _par(camb.get("pos") or g("pos")), _par(g("scale"), (1, 1))
        if pos_menu is not None:
            pos, anc, just = pos_menu, (-1, -1), (-1, -1)
        a = alfa * float(camb.get("alpha", _fl(g("alpha"), 1)))
        zz = _fl(g("z_priority"), z)     # absoluto, como en el juego (los hijos de la pausa, z 599, van de 599 a 603)
        ang = math.radians(_fl(g("rot_angle"), 0))
        co, si = math.cos(ang), math.sin(ang)
        # punto del padre -> giro y escala alrededor del punto propio -> esquina
        px, py = pd[0] * (anc[0] + 1) / 2 + pos[0], pd[1] * (anc[1] + 1) / 2 + pos[1]
        loc = np.array([[co * esc[0], -si * esc[1], 0], [si * esc[0], co * esc[1], 0], [0, 0, 1.0]])
        j = np.array([[1, 0, -dims[0] * (just[0] + 1) / 2], [0, 1, -dims[1] * (just[1] + 1) / 2], [0, 0, 1.0]])
        t = np.array([[1, 0, px], [0, 1, py], [0, 0, 1.0]])
        mm = m @ t @ loc @ j
        rgba = [x & 255 for x in g("rgba").values] if isinstance(g("rgba"), QbArray) else [255] * 4
        tipo = g("type")
        orden[0] += 1
        if tipo == qbkey("SpriteElement") and g("texture"):
            im = self.o.imagen(g("texture"))
            if im is None:
                self.faltan.add(g("texture"))
            else:
                if g("flip_v") == qbkey("true"):
                    im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if g("flip_h") == qbkey("true"):
                    im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                self.lista.append((zz, orden[0], im, mm, dims, rgba, a, g("blend")))
        elif tipo == qbkey("TextBlockElement") or tipo == qbkey("TextElement"):
            self.texto(p, g, camb, mm, dims, zz, orden[0], rgba, a)
        kids = n.kids()
        if tipo == qbkey("menuelement") and g("position_children") == qbkey("true") and g("isvertical") is not None:
            sep, vert = (g("spacing_between") or 0), g("isvertical") == qbkey("true")
            sep = sep - (1 << 32) if sep > 1 << 31 else sep
            ij, c = _par(g("internal_just"), (0, -1)), 0.0
            for k in kids:
                kd, ks = _par(k.p.get(qbkey("dims"))), _par(k.p.get(qbkey("scale")), (1, 1))
                w, h = kd[0] * ks[0], kd[1] * ks[1]
                x, y = ((dims[0] - w) * (ij[0] + 1) / 2, c) if vert else (c, (dims[1] - h) * (ij[1] + 1) / 2)
                self.nodo(k, mm, dims, zz, a, orden, (x, y))
                c += (h if vert else w) + sep
        else:
            for k in kids:
                self.nodo(k, mm, dims, zz, a, orden)

    def texto(self, p, g, camb, mm, dims, z, o, rgba, a) -> None:
        t = camb.get("texto")
        if t is None:
            v = g("text")
            t = self.o.textos.get(v, f"#{v:08x}") if isinstance(v, int) else (v or b"").decode("utf-16-be", "ignore") \
                if isinstance(v, bytes) else ""
        t = re.sub(r"\\(L|c.|b.|s.)", "", t)
        if not t.strip():
            return
        d = self.o.dato(FNT, g("font"))
        if d is None:
            self.faltan.add(g("font"))
            return
        if g("text_case") == qbkey("upper"):
            t = t.upper()
        f = self.fu.carga(g("font"), d)
        esc, ij = _par(g("internal_scale"), (1, 1)), _par(g("internal_just"), (-1, -1))
        esp = g("font_spacing") or 0
        esp = esp - (1 << 32) if isinstance(esp, int) and esp > 1 << 31 else esp
        lineas = [t]
        if g("fit_width") == qbkey("wrap") and dims[0]:
            lineas, cur = [], ""
            for w in t.split():
                if cur and self.fu.linea(f, cur + " " + w, esp).width * esc[0] > dims[0]:
                    lineas.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            lineas.append(cur)
        ims = [self.fu.linea(f, x, esp) for x in lineas]
        bw, bh = max(i.width for i in ims), sum(i.height for i in ims)
        im = Image.new("RGBA", (bw, bh))
        y = 0
        for i in ims:
            im.paste(i, (int((bw - i.width) * (ij[0] + 1) / 2), y))
            y += i.height
        w, h = bw * esc[0], bh * esc[1]
        fw, fh = g("fit_width"), g("fit_height")
        if fw in (qbkey("scale each line if larger"), qbkey("scale down if larger")) and dims[0] and w > dims[0]:
            h, w = (h * dims[0] / w if g("scale_mode") == qbkey("proportional") else h), dims[0]
        if fh == qbkey("scale to fit") and dims[1] and h:
            k = dims[1] / h
            w, h = (w * k if w * k <= dims[0] or not dims[0] else dims[0]), dims[1]
        elif fh == qbkey("scale down if larger") and dims[1] and h > dims[1]:
            w, h = w * dims[1] / h, dims[1]
        x, y = (dims[0] - w) * (ij[0] + 1) / 2, (dims[1] - h) * (ij[1] + 1) / 2
        if g("use_shadow") == qbkey("true"):
            sx, sy = _par(g("shadow_offs"), (2, 2))
            sr = [q & 255 for q in g("shadow_rgba").values] if isinstance(g("shadow_rgba"), QbArray) else [0, 0, 0, 255]
            self.lista.append((z - 0.01, o, im, mm @ np.array([[1, 0, x + sx], [0, 1, y + sy], [0, 0, 1.0]]), (w, h), sr, a, 0))
        self.lista.append((z, o, im, mm @ np.array([[1, 0, x], [0, 1, y], [0, 0, 1.0]]), (w, h), rgba, a, 0))

    def plantilla(self, d: bytes, pos=(0, 0), z: float = 0, dims=(W, H), alfa: float = 1.0) -> None:
        m = np.array([[1, 0, pos[0]], [0, 1, pos[1]], [0, 0, 1.0]])
        self.nodo(Desc(d).root, m, dims, z, alfa, [len(self.lista) * 1000])

    def dibuja(self) -> Image.Image:
        out = np.zeros((H, W, 3), np.float32) + np.array(self.fondo, np.float32)
        for _z, _o, im, m, (w, h), rgba, a, mezcla in sorted(self.lista, key=lambda x: (x[0], x[1])):
            if w <= 0 or h <= 0 or a <= 0:
                continue
            mi = m @ np.diag([w / im.width, h / im.height, 1.0])
            if abs(np.linalg.det(mi[:2, :2])) < 1e-9:
                continue
            inv = np.linalg.inv(mi)
            s = np.asarray(im.transform((W, H), Image.Transform.AFFINE, tuple(inv[:2].ravel()),
                                        Image.Resampling.BILINEAR), np.float32)
            c = s[..., :3] * (np.array(rgba[:3], np.float32) / 255)
            al = s[..., 3:] / 255 * (rgba[3] / 255) * a
            if mezcla == qbkey("add"):
                out = np.minimum(255, out + c * al)
            elif mezcla == qbkey("subtract"):
                out = np.maximum(0, out - c * al)
            else:
                out = out * (1 - al) + c * al
        return Image.fromarray(out.astype(np.uint8))


def textos(j: Juego, pak: str = "qs_s") -> dict[int, str]:
    from carga import textos as t
    return t(j, pak)


def de_juego(j: Juego, rel: str) -> Origen:
    return Origen(j, j.pak(rel), textos(j))


def de_tema(tema: Path, rel: str, wor: Path) -> Origen:
    """Lo que el juego tendria cargado con ese tema: sus paks, el pak de la pantalla y ui_shared."""
    ents = []
    for p in [*sorted((tema / "data/pak").glob("*_frontend.pak.xen")), tema / "data" / rel, wor / rel,
              tema / "data/pak/ui_shared.pak.xen", wor / "pak/ui_shared.pak.xen"]:
        if p.is_file():
            ents += read_pak(dechnk(p.read_bytes()))[0]
    for f in (tema / "qb").glob("uidesc_*.qb.xen"):
        n = qbkey(f.name.split(".")[0])
        e = type(ents[0])(QB, 0, n, n, 0, 0, f.read_bytes(), 0)
        ents.insert(0, e)
    tx: dict[int, str] = {}
    for p in (wor / "pak").glob("qs_s.pak.xen"):
        for e in read_pak(dechnk(p.read_bytes()))[0]:
            if e.data[:2] == b"\xff\xfe":
                for k, v in re.findall(r'^\s*([0-9a-fA-F]{8})\s+"(.*)"\s*$', e.data[2:].decode("utf-16-le", "ignore"), re.M):
                    tx[int(k, 16)] = v
    return Origen(None, ents, tx)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--tema", type=Path)
    ap.add_argument("--pak", default="PAK/ui_shared.pak.xen")
    ap.add_argument("--texto", nargs=2, action="append", default=[], metavar=("NODO", "TEXTO"))
    ap.add_argument("plantilla")
    ap.add_argument("salida", type=Path)
    a = ap.parse_args()
    o = de_juego(Juego(reconoce(a.data), a.data), a.pak) if a.data else de_tema(a.tema, a.pak, ROOT / "re-wor/assets/data")
    d = o.dato(QB, qbkey("uidesc_" + a.plantilla))
    if d is None:
        raise SystemExit(f"no esta uidesc_{a.plantilla} en {a.pak}")
    v = Vista(o, {n: {"texto": t} for n, t in a.texto})
    v.plantilla(d)
    v.dibuja().save(a.salida)
    from port_ghwt_ui import load_keys
    k = load_keys()
    print(a.salida, "faltan:", ", ".join(sorted(k.get(x, f"{x:08x}") for x in v.faltan)) or "nada")
    return 0


if __name__ == "__main__":
    sys.exit(main())
