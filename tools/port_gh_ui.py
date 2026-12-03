"""Interfaz de un juego de la familia de World Tour (World Tour, Metallica, Smash Hits, Van Halen) para Warriors of Rock.

Los cuatro comparten motor, formatos y casi todos los nombres, asi que la misma herramienta los convierte todos. WoR
sigue llevando la logica (opciones, saltos, guardado); el juego elegido pone el aspecto. Sale un tema de interfaz normal:

    re-wor/assets/data/pak/mods/ui/<tema>/      lo instala universal_mod_converter.py (run_game.bat)

Uso (carpeta extraida de la version de Xbox 360):

    python tools/port_gh_ui.py --data "<carpeta del juego>"
    python tools/port_gh_ui.py --data "<Metallica>" --base "<World Tour>"
    python tools/port_gh_ui.py --data "<carpeta>" --inventario      # que tiene y que le falta, sin escribir nada

--base: de donde sale lo que el juego elegido no tenga (normalmente World Tour). Sin ella, la pantalla a la que le falte
algo se queda como en WoR; las demas se hacen igual.

Cada juego es una ficha: tools/wt_ui/juegos/<id>.toml. Cada pantalla, una pieza: tools/wt_ui/piezas.py.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "wt_ui"))
import piezas  # noqa: E402
from juego import FNT, IMG, KINDS, Juego, fichas, reconoce  # noqa: E402
from port_ghwt_ui import ROOT, WOR_DATA, load_keys  # noqa: E402

TEMAS = WOR_DATA / "pak" / "mods" / "ui"


def inventario(t: piezas.Taller, estado: dict[str, str]) -> str:
    """Resumen para completar la ficha de un juego."""
    j = t.juego
    out = [f"{j.nombre}  ({j.root})", "", "Piezas:"]
    for n, p in piezas.PIEZAS.items():
        out.append(f"  {'hecha' if not estado[n] else 'NO   '}  {n:<11} {p.titulo}" + (f"  [{estado[n]}]" if estado[n] else ""))
    if j.prestado:
        out += ["", "No esta en este juego y sale del juego base. Si tiene un equivalente con otro nombre, ponlo en "
                    f"[nombres] de juegos/{j.id}.toml:"]
        out += [f"  {k}  <-  {v}" for k, v in sorted(j.prestado.items())]
        out += ["", "Imagenes y fuentes del juego parecidas a lo que falta:"]
        mias: dict[str, str] = {}
        for k in j.indice():
            tipo, clave = (int(x, 16) for x in k.split(":"))
            if tipo in (IMG, FNT):
                nombre = t.keys.get(clave, "").replace("\\", "/").split("/")[-1].split(".")[0]
                if nombre:
                    mias[nombre.lower()] = f"{nombre} ({', '.join(j.indice()[k][:2])})"
        for k in sorted(j.prestado):
            if not k.startswith(("imagen ", "fuente ")):
                continue
            falta = k.split(" ", 1)[1]
            partes = {x for x in re.split(r"_|(?<=[a-z])(?=[A-Z])", falta.lower()) if len(x) > 2}
            votos = sorted(((len(partes & set(m.split("_"))), m) for m in mias), reverse=True)[:6]
            out.append(f"  {falta}: " + (", ".join(mias[m] for v, m in votos if v > 0) or "nada parecido"))
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, help="carpeta extraida del juego (la que contiene DATA/COMPRESSED)")
    ap.add_argument("--juego", choices=sorted(fichas()), help="por defecto se reconoce por sus escenarios")
    ap.add_argument("--base", default=os.environ.get("GHWT_DATA"), help="carpeta de World Tour, para lo que falte")
    ap.add_argument("--out", help="carpeta del tema")
    ap.add_argument("--piezas", nargs="+", choices=list(piezas.PIEZAS), help="solo estas (el resto queda como en WoR)")
    ap.add_argument("--sin-escenario", action="store_true", help="no volver a convertir la zona 3D ya escrita")
    ap.add_argument("--inventario", action="store_true", help="solo informar de lo que tiene y le falta")
    a = ap.parse_args(argv)
    t0 = time.time()
    ident = a.juego or reconoce(Path(a.data))
    base = None
    if a.base and ident != "world_tour":
        base = Juego("world_tour", Path(a.base))
    j = Juego(ident, Path(a.data), base)
    if ident == "world_tour":
        piezas.actualiza_contrato(j)
    t = piezas.Taller(j, WOR_DATA, load_keys(), zonas=not (a.sin_escenario or a.inventario))
    estado = piezas.construye(t, a.piezas)
    informe = inventario(t, estado)
    print(informe)
    if a.inventario:
        return 0
    if all(estado.values()):
        print("No se ha podido hacer ninguna pieza: no se escribe el tema.")
        return 1
    out = Path(a.out) if a.out else TEMAS / j.f["tema"]
    piezas.escribe(t, out)
    (out / "LEEME.txt").write_text(informe + "\n\n" + "\n".join(t.log) + "\n", encoding="utf-8")
    print(f"\nTema escrito en {out} ({time.time() - t0:.0f} s). Se instala al abrir el juego con run_game.bat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
