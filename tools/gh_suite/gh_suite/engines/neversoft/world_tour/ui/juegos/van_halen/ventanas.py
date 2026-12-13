"""Ventanas de Van Halen sobre las plantillas de WoR: avisos, cancion no superada, pausa y el menu de una cancion.

Como la lista y la sala (estilo.py): sus contenedores (dialog_box, dialog_box_fail, pause_menu,
Setlist_B_difficulty_desc) van enteros dentro de los de WoR, en el mismo sitio de la pantalla. Sus imagenes van al pak
del tema con nombre wt_vh_<suyo> (ui_shared y los paks de WoR no pueden crecer) y sus letras son las del tema.
Las raices de las dos partes miden 1280x720 en (0, 0).
"""
import capas
import descs
from capas import interruptor, nada
from descs import Desc, Node, sprite
from wt_chart import qbkey

_S = capas.Suyas("wt_vh_", "van halen")
SUYAS = _S.d
carga, capa = _S.carga, _S.capa
_z = capas.z
TINTA = [45, 35, 30, 255]           # texto sobre su papel
ROJO = [200, 25, 20, 255]           # sus titulos (ADVERTENCIA, PRUEBA)
CLARO = [235, 228, 210, 255]        # sobre la cinta oscura
LETRA = "wt_fontgrid_text_3"        # su letra de textos (la registra estilo._letra)


# ------------------------------------------------------------------------------------------------ avisos
# dialog_box: el anillo de cadena con el papel dentro, el microfono a la izquierda y la pin-up a la derecha. En
# pantalla, el papel va de x 320 a 920 y de y 100 a 640; el titulo rojo en y 175.
def _marco(d: Desc, donde: Node, pos, z: float) -> None:
    donde.add(capa("dialog_box", "wt_vh_papel", pos, z, quedan={"dlog_BG_container"}))
    donde.add(capa("dialog_box", "wt_vh_dibujos", pos, z + 0.3, quedan={"drawings"}))


def fondo(d: Desc) -> None:
    """dialog_box_bkgd (ayudas, avisos de mando, redes)."""
    c = d.root.at("body_cont")
    for k in c.kids():
        k.gone()
    _marco(d, c, (0, 0), 1.0)


def titulo(n: Node) -> Node:
    return n.set(font="fontgrid_text_A11_Large", rgba=ROJO, use_shadow=True, shadow_rgba=[20, 10, 10, 255],
                 shadow_offs=(2, 2), fit_width="scale each line if larger", fit_height="scale down if larger")


def aviso(d: Desc) -> None:
    """dialog_box_standard."""
    r = d.root
    r.at("dlog_body_cont/dialog_box_bkgd").gone()
    _marco(d, r, (0, 0), 497.0)
    interruptor(d, r, "wt_menu_alpha", "wt_menu")
    r.at("dlog_heading_text_cont").set(pos=(650, 178))
    titulo(r.at("dlog_heading_text_cont/dlog_heading").set(dims=(440, 70)))
    # dlog_body_cont va a escala 0.9
    r.at("dlog_body_cont/dlog_body_vmenu").set(pos=(72, 268))
    r.at("dlog_body_cont/dlog_body_vmenu/dlog_body").set(dims=(560, 170), font="fontgrid_text_a6", rgba=TINTA)
    r.at("dlog_body_cont/dlog_vmenu_container").set(pos=(711, 575))


def ayuda(d: Desc) -> None:
    c = d.root.at("layout_container/dlog_body_cont/dlog_heading_text_cont").set(pos=(650, 178))
    titulo(c.at("dlog_heading").set(dims=(440, 70)))


def ayuda_fila(d: Desc) -> None:
    d.root.at("menu/text").set(rgba=TINTA)


def fallo(d: dict[str, Desc]) -> None:
    """dialog_box_alternate = su dialog_box_fail: el mismo marco, con la cancion y el porcentaje en el papel."""
    r = d["dialog_box_alternate"].root
    r.at("dialog_box_bkgd").gone()
    # la raiz de WoR esta en (0, -20): lo suyo sube 20 menos
    r.add(capa("dialog_box_fail", "wt_vh_papel", (0, 20), 496.5, quedan={"dlog_BG_container"}))
    r.at("wt_vh_papel/dlog_BG_container/dlog_fail_head").gone()
    r.add(capa("dialog_box_fail", "wt_vh_dibujos", (0, 20), 496.8, quedan={"drawings"}))
    c = r.at("dlog_body_cont")          # centrada, a escala 0.9
    c.at("dlog_heading_text_cont").set(pos=(0, -190))
    titulo(c.at("dlog_heading_text_cont/dlog_heading").set(dims=(430, 80)))
    c.at("dlog_body").set(font="fontgrid_text_a6", rgba=TINTA)
    i = c.at("dlog_fail_song_info_container").set(pos=(0, -70))
    i.at("dlog_fail_song_title").set(dims=(560, 50), font=LETRA, rgba=TINTA,
                                     fit_width="scale each line if larger", fit_height="scale down if larger")
    for path in ("dlog_fail_song_info", "dlog_fail_song_info_prac", "dlog_fail_song_info_stars_cont/dlog_fail_song_info_stars",
                 "dlog_fail_song_info_stars_cont/difficulty"):
        for k in i.at(path).kids():
            if k.p.get(qbkey("font")) is not None:
                k.set(font=LETRA, rgba=[150, 20, 20, 255])
    i.at("dlog_fail_song_info_stars_cont/dialog_fail_illo").gone()
    c.at("dlog_vmenu_container").set(pos=(0, 160))


# ------------------------------------------------------------------------------------------------ pausa
# pause_menu: el papel grande, los dibujos de los lados y la cadena que gira; el titulo en la cinta oscura de arriba
# a la derecha y las opciones en el centro del papel.
def pausa(d: Desc) -> None:
    r = d.root
    r.at("pause_menu_darken").set(rgba=[0, 0, 0, 150])
    b = r.at("pause_menu_bg_cont")
    p = b.add(capa("pause_menu", "wt_vh_pausa", (0, 0), 590.0, fuera={"spinners"}))
    m = p.at("VH Menu")
    nada(m, "Title", "menu", "SongInfo")
    for n, z in (("pause_bg", 590.0), ("chain_01", 590.2), ("pause_left", 590.4), ("pause_right", 590.4)):
        _z(m.at(n), z)
    d.prop("wt_chain_rot_angle", "pause_menu_bg_cont/wt_vh_pausa/VH Menu/chain_01", "rot_angle", "float")
    b.at("pause_menu_title").set(internal_just=(0, 0), just=(0, 0), pos_anchor=(0, 0), pos=(259, -250), dims=(360, 60),
                                 rot_angle=0.0, font=LETRA, rgba=CLARO, use_shadow=False, z_priority=603.0,
                                 fit_width="scale each line if larger", fit_height="scale down if larger")
    b.at("pause_menu_barrel_cont").set(just=(0, -1), pos_anchor=(0, 0), pos=(30, -105), rot_angle=0.0, z_priority=603.0)
    b.at("pause_menu_song_name").set(font="fontgrid_text_A11_Large", rgba=[150, 20, 20, 255], pos=(-432, -262),
                                     dims=(410, 52), z_priority=603.0)
    for k in r.at("menu_header_deco").kids():
        k.gone()
    # "Siguiente" de las listas de reproduccion: abajo, en el papel y no sobre el tambor
    pl = b.at("pause_menu_playlist_cont")
    x, y = pl.p.get(qbkey("pos"))
    pl.set(pos=(x + 230, y - 20))
    pl.at("pause_menu_playlist_header").set(font=LETRA, rgba=TINTA)
    b.at("artist_info/intro_performed").set(font="fontgrid_text_a6", rgba=TINTA)
    b.at("artist_info/artist_name").set(font="fontgrid_text_a6", rgba=TINTA)
    for box in (b.at("challenge_bg_1"), r.at("power_bg"), r.at("challenge_bg_2"), r.at("power_challenge_bg")):
        c = box.at("bg_box_pieces")
        for k in c.kids():
            k.gone()
        c.add(sprite("wt_patch", "wt_dialog_bg", (430, 500), (196, 141), 602.0))
        if box.id != qbkey("power_bg") and box.id != qbkey("power_challenge_bg"):
            t = box.at("challenge_progress")
            for k in t.kids():
                k.gone()
            x, y = t.p.get(qbkey("pos"))
            titulo(t.set(pos=(x - 25, y + 9), dims=(270, 46)))


# ------------------------------------------------------------------------------------------------ menu de una cancion
# Setlist_B_difficulty_desc: papel con la cinta amarilla del titulo y la guitarra y el extintor a los lados. En
# pantalla el papel va de x 280 a 980 y de y 120 a 580; la cinta, arriba, en y 140.
def opciones(d: Desc) -> None:
    r = d.root
    r.add(capa("Setlist_B_difficulty_desc", "wt_vh_papel", (0, -56), 0.5, ("PAK/setlist.pak.xen",),
               quedan={"Setlist_B_difficulty_container"}))
    nada(r.at("wt_vh_papel/Setlist_B_difficulty_container"), "difficulty_B_menu", "difficulty", "difficulty_icons_menu",
         "highlight_bars", "banner_root/Title")
    r.add(capa("Setlist_B_difficulty_desc", "wt_vh_dibujos", (0, -56), 0.8, ("PAK/setlist.pak.xen",),
               quedan={"drawings"}))
    o = r.at("songlist_options_main_cont").set(z_priority=5.0)
    nada(o, "songlist_options_bg", "songlist_options_scrollbar_cont")
    for k in o.kids():
        if descs.base(k.id).endswith("songlist_menu_wide_rule_bg.img.xen"):
            k.gone()
    # songlist_options_main_cont (512x512) cuelga del centro de arriba de la pantalla, en (285, 102): va de x 669 a 1181.
    # El titulo se mide desde su centro de arriba (925, 102) y el menu desde su esquina (669, 102).
    o.at("songlist_options_text").set(dims=(360, 40), pos=(-205, 41), font=LETRA, rgba=TINTA,
                                      fit_width="scale each line if larger", fit_height="scale down if larger")
    o.at("songlist_options_smenu").set(dims=(410, 330), pos=(-234, 93))
    o.at("songlist_options_smenu/songlist_options_vmenu").set(dims=(410, 330))
    # flechas y rueda de espera, medidas desde el centro de la caja (925, 358): a la derecha del menu y en medio del papel
    o.at("Scroll_Arrow_up").set(pos=(-55, -153))
    o.at("Scroll_Arrow_dn").set(pos=(-55, 157))
    o.at("instrument_spinner").set(pos=(-285, 12))
