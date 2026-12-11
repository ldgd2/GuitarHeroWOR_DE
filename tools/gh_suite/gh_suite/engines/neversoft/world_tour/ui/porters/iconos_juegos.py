"""Iconos de los juegos para re-wor/icon (los usa juegos.toml): salen de los discos que haya y el resto se dibuja.

    python tools/iconos_juegos.py [--gh <carpeta con los juegos>] [--out re-wor/icon] [--todo]

No pisa los PNG que ya estan (asi se pueden cambiar a mano) salvo con --todo.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[8]
sys.path[:0] = [str(ROOT / d) for d in ("tools/wt_ui", "tools", "tools/wtde2wor", "re-wor/tools")]
import vista  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
from wor_pak import dechnk, read_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

WOR = ROOT / "re-wor/assets/data/pak"
SH = "Guitar Hero - Smash Hits/DATA/COMPRESSED/PAK"
SIDE = 128
# archivo: (imagen, carpeta; "" = Warriors of Rock)
DISCO = {
    "warriors_of_rock": ("icon_gh6", ""), "guitar_hero_5": ("icon_gh5", ""), "band_hero": ("icon_bh", ""),
    "world_tour": ("icon_ghwt", ""), "metallica": ("icon_ghm", ""), "smash_hits": ("icon_ghsh", ""),
    "van_halen": ("icon_ghvh", ""), "guitar_hero_1": ("icon_allgh_1", SH), "guitar_hero_2": ("icon_allgh_2", SH),
    "guitar_hero_3": ("icon_allgh_3", SH), "rocks_the_80s": ("icon_allgh_80", SH), "aerosmith": ("icon_allgh_a", SH),
}
# archivo: (texto grande, texto pequeno, color de arriba, color de abajo)
DIBUJO = {
    "rock_band_1": ("RB", "", (196, 30, 40), (70, 6, 14)), "rock_band_2": ("RB", "2", (214, 120, 20), (90, 30, 4)),
    "rock_band_3": ("RB", "3", (30, 110, 190), (6, 28, 70)), "rock_band_4": ("RB", "4", (70, 70, 84), (14, 14, 20)),
    "custom": ("", "", (38, 150, 120), (6, 44, 50)),
}


def imagenes(dirs: dict[str, Path]) -> dict[str, Image.Image]:
    quiero = {d: {qbkey(i): n for n, (i, dd) in DISCO.items() if dd == d} for d in dirs}
    out = {}
    for d, carpeta in dirs.items():
        for p in sorted(carpeta.glob("*.pak.xen")) if carpeta.is_dir() else []:
            if not quiero[d]:
                break
            if p.with_name(p.name.replace(".pak.", ".pab.")).exists():
                continue
            try:
                ents = read_pak(dechnk(p.read_bytes()))[0]
            except Exception:  # un pak de otro tipo: no tiene iconos
                continue
            for e in ents:
                if e.type == qbkey(".img") and e.name in quiero[d]:
                    im = vista.decode(e.data, vista._texinfo(e.data), 4096).convert("RGBA")
                    out[quiero[d].pop(e.name)] = im.resize((SIDE, SIDE), Image.LANCZOS)
    return out


def fuente(px: int) -> ImageFont.FreeTypeFont:
    for n in ("impact.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(n, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


def dibuja(grande: str, chico: str, a: tuple, b: tuple) -> Image.Image:
    n = SIDE * 4
    im = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(im)
    for y in range(n):
        d.line((0, y, n, y), fill=tuple(round(p + (q - p) * y / n) for p, q in zip(a, b)) + (255,))
    d.rectangle((0, 0, n - 1, n - 1), outline=(16, 16, 20, 255), width=20)
    d.rectangle((20, 20, n - 21, n - 21), outline=(226, 216, 190, 255), width=12)
    capa = Image.new("RGBA", (n, n))
    c = ImageDraw.Draw(capa)
    blanco, borde = (250, 246, 236, 255), dict(stroke_width=14, stroke_fill=(14, 12, 16, 255))
    if grande:
        c.text((n / 2, n * (0.40 if chico else 0.5)), grande, blanco, fuente(round(n * (0.5 if chico else 0.6))), "mm", **borde)
        if chico:
            c.text((n / 2, n * 0.76), chico, (255, 206, 60, 255), fuente(round(n * 0.34)), "mm", **borde)
    else:                                         # pua de guitarra con una corchea
        pua = [(0.5 + x * 0.30, y) for x, y in ((-1, 0.30), (-0.8, 0.22), (0, 0.17), (0.8, 0.22), (1, 0.30), (0.86, 0.48),
                                              (0.5, 0.68), (0.14, 0.84), (-0.14, 0.84), (-0.5, 0.68), (-0.86, 0.48))]
        c.polygon([(x * n, y * n) for x, y in pua], fill=blanco, outline=(14, 12, 16, 255), width=14)
        t = tuple(b) + (255,)
        c.ellipse((n * .38, n * .52, n * .50, n * .61), fill=t)
        c.rectangle((n * .475, n * .28, n * .50, n * .57), fill=t)
        c.polygon([(n * .475, n * .28), (n * .62, n * .35), (n * .62, n * .43), (n * .475, n * .36)], fill=t)
    sombra = Image.new("RGBA", (n, n), (0, 0, 0, 255))
    sombra.putalpha(capa.getchannel("A").filter(ImageFilter.GaussianBlur(14)).point(lambda v: v * 6 // 10))
    im.alpha_composite(sombra, (0, 10))
    im.alpha_composite(capa)
    return im.resize((SIDE, SIDE), Image.LANCZOS)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gh", type=Path, default=Path.home() / "Downloads/GH")
    ap.add_argument("--out", type=Path, default=ROOT / "re-wor/icon")
    ap.add_argument("--todo", action="store_true")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    todas = imagenes({"": WOR, SH: a.gh / SH}) | {n: dibuja(*v) for n, v in DIBUJO.items()}
    for n in [*DISCO, *DIBUJO]:
        p = a.out / f"{n}.png"
        if n not in todas:
            print(f"{p.name}: no se encuentra su imagen" + (" (se queda el que hay)" if p.exists() else ""))
        elif a.todo or not p.exists():
            todas[n].save(p)
            print(p.name)


if __name__ == "__main__":
    main()
