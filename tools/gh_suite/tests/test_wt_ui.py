"""Simula los otros juegos de la familia a partir de World Tour: se le quita lo que, segun las listas de nombres del SDK,
cada juego no tiene. Comprueba que con World Tour de base salen todas las piezas y que sin el solo caen las afectadas.
Smash Hits tiene aspecto propio y se prueba con sus archivos.

    set GHWT_DATA=<carpeta de World Tour>  &&  set GHSH_DATA=<carpeta de Smash Hits>  &&  python tools/wt_ui/tests/test_juegos.py
"""
import os
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gh_suite  # noqa: F401), str(Path(__file__).resolve().parents[5])]
import piezas  # noqa: E402
from juego import Juego, reconoce  # noqa: E402
from port_ghwt_ui import WOR_DATA, load_keys  # noqa: E402
from qb_io import QbArray, QbFile, QbStruct  # noqa: E402
from wor_pak import dechnk, read_pak  # noqa: E402

WT, SH = os.environ.get("GHWT_DATA"), os.environ.get("GHSH_DATA")
PAUSA = {"menu_pause_bg", "menu_pause_bg_overlay"}
NO_TIENE = {
    "metallica": PAUSA | {"new_bio_bg", "setlist_B_list_divider_R", "song_complete_leather_shape"},
    "van_halen": PAUSA | {"fontgrid_text_A11_Large", "new_bio_bg", "setlist_B_BG_runnerL", "setlist_B_BG_runnerR",
                          "setlist_B_list_divider_R", "song_complete_leather_shape", "leather_strips_title"},
}


class Recortado(Juego):
    def __init__(self, ident, data, base=None):
        super().__init__(ident, data, base)
        self.f["escenario"]["zona"] = "z_diner"       # un escenario sin las pantallas del menu
        self.fuera = NO_TIENE[ident]

    def propio(self, tipo, nombre, *paks):
        return None if nombre in self.fuera else super().propio(tipo, nombre, *paks)


@unittest.skipUnless(WT, "falta GHWT_DATA")
class Juegos(unittest.TestCase):
    keys = load_keys()

    def haz(self, j):
        t = piezas.Taller(j, WOR_DATA, self.keys, zonas=False)
        return t, piezas.construye(t)

    def test_reconoce(self):
        self.assertEqual(reconoce(Path(WT)), "world_tour")

    def test_con_base(self):
        for i in NO_TIENE:
            with self.subTest(i):
                t, estado = self.haz(Recortado(i, Path(WT), Juego("world_tour", Path(WT))))
                self.assertFalse({k: v for k, v in estado.items() if v})
                self.assertTrue(t.juego.prestado)

    def test_sin_base(self):
        caen = {"metallica": {"escenario", "pausa", "creador", "sala", "lista", "resultados", "estadisticas"}}
        for i, malas in caen.items():
            with self.subTest(i):
                t, estado = self.haz(Recortado(i, Path(WT)))
                self.assertEqual({k for k, v in estado.items() if v}, malas, estado)
                # nada de una pieza caida se queda a medias
                self.assertNotIn("data/pak/songlist.pak.xen", t.archivos)
                self.assertNotIn("qb/wt_setlist.qb.xen", t.archivos)
                self.assertNotIn("qb/uidesc_pause_menu.qb.xen", t.archivos)
                p = t.juego.prefijo
                self.assertTrue(f"qb/{p}_apagado.qb.xen" in t.archivos)
                self.assertFalse(f"qb/{p}_setlist.qb.xen" in t.archivos)
                nombres = {e.name for e in read_pak(t.archivos[f"data/pak/{p}_frontend.pak.xen"])[0]}
                self.assertFalse(piezas.qbkey(f"{p}_pause_banner") in nombres)

    def test_partes(self):
        """Cada archivo tiene su parte y dos temas no comparten ningun nombre propio."""
        t, _ = self.haz(Juego("world_tour", Path(WT)))
        self.assertEqual(set(t.partes.values()), {"comun", *piezas.PARTES})
        self.assertEqual(set(t.partes), set(t.archivos))
        self.assertEqual(t.partes["data/pak/songlist.pak.xen"], "setlist")
        self.assertEqual(t.partes["qb/uidesc_solo_play_rock_meter.qb.xen"], "hud")
        o, _ = self.haz(Recortado("metallica", Path(WT), Juego("world_tour", Path(WT))))
        mias = {r for r in t.archivos if "uidesc" not in r and "gp_fx" not in r and "data/pak/" not in r}
        self.assertFalse(mias & set(o.archivos))
        a, b = ({e.name for e in read_pak(x.archivos[f"data/pak/{x.juego.prefijo}_frontend.pak.xen"])[0]} for x in (t, o))
        self.assertLessEqual(len(a & b), 1)         # solo la entrada .last
        # lo que las plantillas piden esta en el pak con el nombre nuevo
        self.assertFalse(any(piezas.qbkey("wt_dialog_bg").to_bytes(4, "big") in d for r, d in o.archivos.items()
                             if r.startswith("qb/uidesc_")))

    @unittest.skipUnless(SH, "falta GHSH_DATA")
    def test_smash_hits(self):
        """Sale entero de su disco y no se queda ningun nombre de World Tour ni imagen sin dueno."""
        self.assertEqual(reconoce(Path(SH)), "smash_hits")
        t, estado = self.haz(Juego("smash_hits", Path(SH)))
        self.assertFalse({k: v for k, v in estado.items() if v})
        self.assertFalse(t.juego.prestado)
        tema = {e.name for e in read_pak(t.archivos["data/pak/ghsh_frontend.pak.xen"])[0]}
        estilo = (piezas.AQUI / "juegos/smash_hits/estilo.py").read_text(encoding="utf-8")
        textura = piezas.qbkey("texture")
        propias = {piezas.qbkey("ghsh_" + n[3:]): n for n in re.findall(r'"(wt_\w+)"', estilo)}

        def texturas(v):
            if isinstance(v, QbStruct):
                for m in v.members:
                    if m.name == textura and isinstance(m.value, int):
                        yield m.value
                    yield from texturas(m.value)
            elif isinstance(v, QbArray):
                for x in v.values:
                    yield from texturas(x)

        def vistas(n):
            p = {m.name: m.value for m in n.p.members} if n.p else {}
            if p.get(piezas.qbkey("alpha"), 1) == 0 or p.get(piezas.qbkey("hiddenlocal")) == piezas.qbkey("true"):
                return
            if isinstance(p.get(textura), int):
                yield p[textura]
            for h in n.kids():
                yield from vistas(h)

        comunes = {e.name for e in read_pak(t.archivos["data/pak/ui_shared.pak.xen"])[0]}

        def mira(donde, qb, hay):
            for i in QbFile(qb).items:
                for k in texturas(i.value):
                    if k in propias:
                        self.assertIn(k, hay, f"{donde}: no esta la imagen {propias[k]}")

        for r, d in t.archivos.items():
            if r.startswith("qb/uidesc_"):
                mira(r, d, tema)
            elif r.startswith("data/pak/") and "ui_shared" not in r and "frontend" not in r:
                ents = read_pak(dechnk(d))[0]
                hay = tema | {e.name for e in ents}
                for e in ents:
                    if e.type == piezas.qbkey(".qb"):
                        mira(r, e.data, hay)
                # las que van enteras del disco: todas sus imagenes a la vista, no solo las nuestras
                for n in piezas.descs.WT_DESCS.get(r[5:], []):
                    claves = {piezas.qbkey("uidesc_" + x) for x in (n, "ghsh_" + n)}
                    d = next(e.data for e in ents if e.type == piezas.qbkey(".qb") and e.name in claves)
                    faltan = set(vistas(piezas.descs.Desc(d).root)) - hay - comunes
                    self.assertFalse({hex(k) for k in faltan}, n)

    def test_sin_letras_solo_imagenes(self):
        j = Recortado("van_halen", Path(WT))
        j.f["nombres"] = {}
        self.assertEqual({k for k, v in self.haz(j)[1].items() if not v}, {"iconos", "carga"})


if __name__ == "__main__":
    unittest.main()
