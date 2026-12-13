"""Ventanas de Metallica sobre las plantillas de WoR: avisos, cancion no superada, pausa y el menu de una cancion.

Sus contenedores (dialog_box, dialog_box_fail, pause_menu, Setlist_B_difficulty_desc) van enteros dentro de los de WoR, en
el mismo sitio de la pantalla (core/capas.py). Las raices de las dos partes miden 1280x720 en (0, 0).
"""
import capas
from capas import interruptor, nada
from descs import Desc, Node, sprite
from juego import SHARED
from wt_chart import qbkey

S = capas.Suyas("wt_m_", "metallica")
carga = S.carga


def capa(*a, **k) -> Node:
    """Sus capas conservan el orden de sus piezas (el centro de la estrella encima de las puntas)."""
    return S.capa(*a, orden=True, **k)
FRONT = "ZONES/z_frontend.pak.xen"
CLARO = [230, 230, 230, 255]        # titulos de los avisos, sobre su panel negro
GRIS = [170, 170, 170, 255]         # textos sobre el panel
GRANATE = [149, 48, 48, 255]        # sus titulos rojos ('no superada') y el garabato
TINTA = [40, 40, 40, 255]           # sobre su papel blanco
AJUSTA = dict(fit_width="scale each line if larger", fit_height="scale down if larger")


# ------------------------------------------------------------------------------------------------ avisos
# dialog_box: el hormigon de fondo y encima su panel negro de bordes rotos con los cuatro rayos en las esquinas. En
# pantalla el panel va de x 290 a 1010 y de y 80 a 580; el titulo en y 136, el texto debajo y las opciones abajo.
def _marco(donde: Node, suya: str, pos, z: float) -> None:
    donde.add(capa(suya, "wt_m_hormigon", pos, z, quedan={"main_menu_bg"}))
    donde.add(capa(suya, "wt_m_panel", pos, z + 0.3, quedan={"dlog_BG_container"}))


def titulo(n: Node, rgba=CLARO) -> Node:
    return n.set(font="fontgrid_text_a6", rgba=rgba, use_shadow=False, **AJUSTA)


def fondo(d: Desc) -> None:
    """dialog_box_bkgd (ayudas, avisos de mando, redes)."""
    c = d.root.at("body_cont")
    for k in c.kids():
        k.gone()
    _marco(c, "dialog_box", (0, 0), 1.0)


def aviso(d: Desc) -> None:
    """dialog_box_standard."""
    r = d.root
    r.at("dlog_body_cont/dialog_box_bkgd").gone()
    _marco(r, "dialog_box", (0, 0), 497.0)
    interruptor(d, r, "wt_menu_alpha", "wt_menu")
    r.at("dlog_heading_text_cont").set(pos=(645, 140))
    titulo(r.at("dlog_heading_text_cont/dlog_heading").set(dims=(560, 70)))
    # dlog_body_cont va a escala 0.9
    r.at("dlog_body_cont/dlog_body_vmenu").set(pos=(2, 250))
    r.at("dlog_body_cont/dlog_body_vmenu/dlog_body").set(dims=(620, 200), font="fontgrid_text_a8", rgba=GRIS)
    r.at("dlog_body_cont/dlog_vmenu_container").set(pos=(711, 575))


def ayuda(d: Desc) -> None:
    c = d.root.at("layout_container/dlog_body_cont/dlog_heading_text_cont").set(pos=(645, 140))
    titulo(c.at("dlog_heading").set(dims=(560, 70)))


def ayuda_fila(d: Desc) -> None:
    d.root.at("menu/text").set(rgba=GRIS)


def fallo(d: dict[str, Desc]) -> None:
    """dialog_box_alternate = su dialog_box_fail: el mismo panel, el titulo en rojo, la cancion en grande y el porcentaje
    en rojo."""
    r = d["dialog_box_alternate"].root
    r.at("dialog_box_bkgd").gone()
    # la raiz de WoR esta en (0, -20): lo suyo baja 20
    _marco(r, "dialog_box_fail", (0, 20), 496.5)
    r.at("wt_m_panel/dlog_BG_container/dlog_fail_head").gone()
    c = r.at("dlog_body_cont")          # centrada, a escala 0.9
    c.at("dlog_heading_text_cont").set(pos=(0, -232))
    titulo(c.at("dlog_heading_text_cont/dlog_heading").set(dims=(500, 80)), GRANATE)
    c.at("dlog_body").set(font="fontgrid_text_a8", rgba=GRIS)
    i = c.at("dlog_fail_song_info_container").set(pos=(0, -60))
    i.at("dlog_fail_song_title").set(dims=(660, 80), font="fontgrid_text_A11_Large", rgba=GRIS, **AJUSTA)
    for path in ("dlog_fail_song_info", "dlog_fail_song_info_prac", "dlog_fail_song_info_stars_cont/dlog_fail_song_info_stars",
                 "dlog_fail_song_info_stars_cont/difficulty"):
        for k in i.at(path).kids():
            if k.p.get(qbkey("font")) is not None:
                k.set(font="fontgrid_text_a8", rgba=GRANATE)
    i.at("dlog_fail_song_info_stars_cont/dialog_fail_illo").gone()
    c.at("dlog_vmenu_container").set(pos=(0, 150))


# ------------------------------------------------------------------------------------------------ pausa
# pause_menu: la estrella ninja (cinco piezas) en el centro, sobre el degradado; el titulo arriba de la estrella y las
# opciones en su centro. Al abrirse la estrella entra girando (wt_pausa.q).
ESTRELLA = "pause_menu_bg_cont/wt_m_pausa/pause_ninjastar_container/ninjastar"


def pausa(d: Desc) -> None:
    r = d.root
    r.at("pause_menu_darken").set(alpha=0.0)       # su degradado va en la capa
    b = r.at("pause_menu_bg_cont")
    # por debajo de las opciones de WoR (599)
    p = b.add(capa("pause_menu", "wt_m_pausa", (0, 0), 590.0))
    nada(p, "pause_ninjastar_container/ninjastar/menu")
    d.prop("wt_star_rot_angle", ESTRELLA, "rot_angle", "float")
    for pieza in ("bottom", "left", "top", "RIGHT"):
        d.prop(f"wt_star_{pieza.lower()}_pos", f"{ESTRELLA}/{pieza}", "pos", "pair")
    d.prop("wt_star_center_scale", ESTRELLA + "/center", "scale", "pair")
    # su titulo, arriba del centro negro de la estrella; las opciones, debajo
    b.at("pause_menu_title").set(internal_just=(0, 0), just=(0, 0), pos_anchor=(0, 0), pos=(-5, -112), dims=(325, 66),
                                 rot_angle=0.0, font="fontgrid_text_A11_Large", rgba=CLARO, use_shadow=False,
                                 z_priority=603.0, **AJUSTA)
    b.at("pause_menu_barrel_cont").set(just=(0, -1), pos_anchor=(0, 0), pos=(0, -75), rot_angle=0.0)
    # la cancion y su artista arriba, dentro del centro negro de la estrella (fuera de el caian sobre sus puntas blancas)
    b.at("pause_menu_song_name").set(font="fontgrid_text_a6", rgba=CLARO, just=(0, 0), internal_just=(0, 0), pos=(0, -205),
                                     dims=(440, 40), z_priority=603.0, **AJUSTA)
    b.at("artist_info").set(just=(-1, 0), pos=(420, 190), z_priority=603.0)
    for k in r.at("menu_header_deco").kids():
        k.gone()
    pl = b.at("pause_menu_playlist_cont")
    pl.set(pos=(250, 165))          # abajo, en el centro negro de la estrella (girada -18 grados)
    pl.at("pause_menu_playlist_header").set(font="fontgrid_text_a8", rgba=GRIS)
    b.at("artist_info/intro_performed").set(font="fontgrid_text_a8", rgba=GRIS)
    b.at("artist_info/artist_name").set(font="fontgrid_text_a8", rgba=GRIS)
    for box in (b.at("challenge_bg_1"), r.at("power_bg"), r.at("challenge_bg_2"), r.at("power_challenge_bg")):
        c = box.at("bg_box_pieces")
        for k in c.kids():
            k.gone()
        c.add(sprite("wt_patch", "wt_dialog_bg", (430, 430), (196, 141), 602.0))
        if box.id != qbkey("power_bg") and box.id != qbkey("power_challenge_bg"):
            t = box.at("challenge_progress")
            for k in t.kids():
                k.gone()
            x, y = t.p.get(qbkey("pos"))
            titulo(t.set(pos=(x - 25, y + 9), dims=(270, 46)))


# ------------------------------------------------------------------------------------------------ menu de una cancion
# Setlist_B_difficulty_desc: su ventanita de papel blanco con marco, mas grande (le caben seis opciones de WoR). En
# pantalla el marco va de x 317 a 967 y de y 116 a 548; el titulo arriba, en y 174.
def opciones(d: Desc) -> None:
    r = d.root
    p = r.add(capa("Setlist_B_difficulty_desc", "wt_m_papel", (0, 0), 0.2, ("PAK/setlist.pak.xen",),
                   quedan={"darken_bkgd", "Setlist_B_difficulty_container"}))
    capas.z_en_orden(p, 0.2, 0.3)
    c = p.at("Setlist_B_difficulty_container").set(scale=(1.3, 1.35))
    nada(c, "difficulty_B_menu", "difficulty", "difficulty_icons_menu", "highlight_bars")
    o = r.at("songlist_options_main_cont").set(z_priority=5.0)
    nada(o, "songlist_options_bg", "songlist_options_scrollbar_cont")
    for k in o.kids():
        if (k.p.get(qbkey("texture")) or 0) == qbkey("c:/gh6_burn/data/ui_images/songlist/songlist_menu_wide_rule_bg.img.xen"):
            k.gone()
    # songlist_options_main_cont (512x512) cuelga del centro de arriba de la pantalla, en (285, 102): va de x 669 a 1181.
    # El titulo se mide desde su centro de arriba (925, 102); el menu, desde su esquina (669, 102); flechas y rueda, desde
    # su centro (925, 358).
    o.at("songlist_options_text").set(dims=(420, 56), pos=(-283, 72), font="fontgrid_text_A11_Large", rgba=GRANATE, **AJUSTA)
    o.at("songlist_options_smenu").set(dims=(410, 320), pos=(-232, 113))
    o.at("songlist_options_smenu/songlist_options_vmenu").set(dims=(410, 320))
    o.at("Scroll_Arrow_up").set(pos=(-25, -128))
    o.at("Scroll_Arrow_dn").set(pos=(-25, 162))
    o.at("instrument_spinner").set(pos=(-283, 22))

