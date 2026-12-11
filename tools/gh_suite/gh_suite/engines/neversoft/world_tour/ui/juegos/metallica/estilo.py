"""Aspecto de Guitar Hero: Metallica: la estructura de WoR (sus pantallas y scripts) con el dibujo del juego.

Menu principal y submenus: planos, como en el juego (wt_front.q). Su main_menu_layout (hormigon, logotipo, calavera) y su
menu_frontend (la mano con la calavera); cada opcion es la fila de WoR con su letra y, de barra del foco, su garabato.

Lista, sala, avisos, pausa, 'no superada' y el menu de una cancion: sus contenedores (Setlist_B, band_play, dialog_box,
pause_menu, dialog_box_fail, Setlist_B_difficulty_desc) van enteros dentro de las plantillas de WoR, en el mismo sitio de
la pantalla (core/capas.py, ventanas.py); lo que cambia cada fila o cada recuadro de WoR se viste con sus piezas.
"""
import importlib.util
from pathlib import Path

import descs
import piezas
from descs import HALF, HUD_EXTRA, MARCADORES, WT_DESCS, Desc, hud_desc, marcadores, personaje, sprite  # noqa: F401
from juego import QB, SHARED, Falta
from wor_pak import dechnk, read_pak
from wt_chart import qbkey

_sp = importlib.util.spec_from_file_location("ventanas_metallica", Path(__file__).with_name("ventanas.py"))
ventanas = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(ventanas)
S, capa, FRONT = ventanas.S, ventanas.capa, ventanas.FRONT

PLANTILLAS_DE = ("plano",)          # templates/plano: menu principal plano y columna de la sala
NEGRO, GRANATE, CLARO = [0, 0, 0, 255], [149, 48, 48, 255], [230, 230, 230, 255]
AJUSTA = ventanas.AJUSTA
SETLIST, BANDA = "PAK/setlist.pak.xen", "PAK/band_mode.pak.xen"


# ------------------------------------------------------------------------------------------------ menu
def _fila(t) -> bytes:
    """Fila de nuestras listas (menurow_plano): la de WoR sin la posicion propia de su raiz, y de barra del foco su
    garabato granate en el centro del texto (wt_front.q le da el ancho de las letras y el saltito)."""
    by = {e.name: e for e in read_pak(dechnk((t.wor / "pak/ui_shared.pak.xen").read_bytes()))[0] if e.type == QB}
    d = Desc(by[qbkey("uidesc_menurow_txt_desc")].data)
    d.root.set(pos=(0, 0))
    r = d.s.get(qbkey("rect"))
    r.values[0] = r.values[1] = 0
    b = d.root.at("menurow_txt_desc_hmenu/menurow_txt_item/menurow_highlight_bar")
    # como la barra de WoR, desde la esquina de arriba a la izquierda del texto (wt_front.q la pone en su centro)
    b.set(texture="wt_m_garabato", rgba=GRANATE, blend="blend", just=(0.0, 0.0), pos_anchor=(-1.0, -1.0), pos=(225.0, 27.0),
          dims=(356, 96))
    for k in b.kids():
        k.gone()
    viejo, nuevo = qbkey("uidesc_menurow_txt_desc"), qbkey("uidesc_menurow_plano")
    for i in d.q.items:
        i.name = nuevo if i.name == viejo else qbkey("uidesc_menurow_plano_2")
    for m in d.s.members:
        if m.value == viejo:
            m.value = nuevo
    return d.build()


def escenario(t) -> None:
    """El menu es plano: sus dos fondos y la fila. Su z_soundcheck es el escenario de la sala de banda."""
    S.carga(t, ("main_menu_layout", SHARED), ("menu_frontend", SHARED))
    for suya, nuevo in (("main_menu_layout", "wt_main_menu"), ("menu_frontend", "wt_menu_frontend")):
        S.escribe(S.plantilla_tema(suya, nuevo, (SHARED, FRONT), fuera={"menu_items", "highlight_bars"}))
    t.recurso(t.juego.img("highlight_scribble_01", SHARED), "wt_m_garabato")
    t.archivos["qb/uidesc_menurow_plano.qb.xen"] = _fila(t)
    c = t.juego.f["escenario"]
    rel = f"ZONES/{c['zona']}.pak.xen"
    if not t.juego.existe(rel):
        raise Falta(f"escenario {c['zona']}")
    if t.zonas:
        piezas.zona_convertida(t, t.juego, dechnk((t.juego.root / rel).read_bytes()))


# ------------------------------------------------------------------------------------------------ lista
def lista(d: dict[str, Desc]) -> None:
    """Su Setlist_B: el hormigon con la serpiente y las sombras debajo de las filas; su barra encima, y en el garabato de
    abajo el titulo de la pantalla (donde su juego pone las estrellas)."""
    marcadores(d["player_records"].root, d["player_records_row"].root)
    x = d["songlist"]
    r = x.root
    r.hide("songlist_tabs_cont", "songlist_cont/songlist_bg_illo", "songlist_cont/songlist_tab_subheader",
           "songlist_cont/rank_capsule", "songlist_cont/playlist_duration_cont")
    degradado = "c:/gh5_1_burn/data/ui_images/shared/gradient_256.img.xen"
    fondo = r.add(capa("Setlist_B", "wt_m_fondo", (0, 0), -2.0, (SETLIST,),
                       quedan={"setlist_B_BG_container", degradado, "graphic_elements"}))
    capas_z = ventanas.capas.z
    capas_z(fondo.at("graphic_elements"), -1.0)
    arriba = r.add(capa("Setlist_B", "wt_m_encima", (0, 0), 30.0, (SETLIST,), quedan={"setlist_scroll_container"}))
    s = arriba.at("setlist_scroll_container")
    s.at("setlist_B_scrollthumb").gone()             # la que se mueve es la de la barra de WoR
    s.at("scribble_lower").set(alpha=1.0)
    s.at("scribble_lower/number_of_stars").set(font="fontgrid_text_a6", rgba=CLARO, **AJUSTA)
    x.prop("wt_title_text", "wt_m_encima/setlist_scroll_container/scribble_lower/number_of_stars", "text", "string_wchar")
    c = r.at("songlist_cont")
    c.at("songlist_sticky_header").set(dims=(1000, 50), just=(0, 0), pos_anchor=(0, 0), pos=(-40, -196))
    r.at("songlist_smenu").set(dims=(1000, 370), pos=(100, 190))
    r.at("songlist_smenu/songlist_vmenu").set(dims=(1000, 370), spacing_between=0)
    # su barra (x 1130, de y 57 a 579): solo la pieza que se mueve; el riel es el suyo
    r.at("generic_scrollbar_wgt").set(pos=(1130, 318), scale=(1.0, 1.0), scroll_height_dims=(64, 480),
                                      Scroll_Thumb_texture="setlist_B_scrollthumb", scrollbar_track_alpha=0.0,
                                      z_priority=40.0)
    r.at("songlist_detail_cont").set(pos=(0, -3000))

    # separadores (Setlist_B_divider_desc): el trazo de rotulador con la letra clara encima
    d["songlist_header_desc"].mute("songlist_header_text_rgba")
    h = d["songlist_header_desc"].root
    h.set(dims=(1000, 50))
    h.hide("songlist_header_sprite")
    h.at("songlist_header_text").set(dims=(560, 34), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font="fontgrid_text_a6",
                                     rgba=CLARO, internal_just=(0, 0), z_priority=4.0, **AJUSTA)
    h.add(sprite("wt_m_trazo", "scribble_middle", (838, 50), (0, 2), 3.0))

    # filas (Setlist_B_listing_desc): negras sobre el hormigon
    it = d["songlist_item"]
    it.mute("songlist_item_text_rgba", "songlist_item_sub_text_rgba", "songlist_item_highlight_bar_alpha",
            "songlist_source_icon_alpha")
    i = it.root
    i.set(dims=(1000, 46))
    i.hide("songlist_source_icon", "songlist_item_sub_text", "songlist_item_highlight_bar")
    i.at("songlist_item_text").set(dims=(630, 40), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font="fontgrid_text_a6",
                                   rgba=NEGRO, internal_just=(0, 0), **AJUSTA)
    i.at("in_playlist_pos").set(just=(0, 0), pos_anchor=(0, 0), pos=(-360, 0), font="fontgrid_text_a6", rgba=GRANATE)

    ventanas.opciones(d["songlist_options"])


def wt_desc(name: str, data: bytes) -> bytes:
    """Su fila elegida (Setlist_B_info_desc) va entera. El titulo ocupaba todo el ancho (780) y los nombres largos
    pasaban por encima del grifo de la izquierda: empieza a su derecha y se encoge si no cabe."""
    if name != "Setlist_B_info_desc":
        return data
    d = Desc(data)
    d.root.at("setlist_info_text/setlist_info_title_artist").set(pos=(60, -15.18), dims=(660, 60), **AJUSTA)
    return d.build()


# su fila elegida no tiene setlist_info_title_artist_wrap_alpha, que solo toca World Tour ([lista] foco_props)
NO_USA = {"Setlist_B_info_desc": ["setlist_info_title_artist_wrap_alpha"]}


# ------------------------------------------------------------------------------------------------ sala
def sala(d: dict[str, Desc]) -> None:
    """band_play: sus columnas de papel con estandarte (band_play_menu) abajo, sobre su franja de hormigon; la banda,
    encima, en su z_soundcheck. Medidas de las columnas: las de Van Halen (misma sala)."""
    marcadores(d["player_records"].root, d["player_records_row"].root)
    personaje(d)
    vp = d["band_lobby_viewport"]
    vp.mute("instrument_icon_rgba")
    v = vp.root
    papel = dict(texture="Menu_Player_bg", dims=(307, 645), just=(0, 0), pos_anchor=(0, 0), pos=(-8.5, 86))
    v.at("frame/lobby_frame_sm").set(z_priority=6.0, **papel)
    v.hide("frame/viewport_cont", "frame/darken", "frame/lobby_frame_Energy01", "frame/lobby_frame_Energy02",
           "frame/block_viewport", "Player_Window_Fog_Cont",
           "menu_elements_cont/scrollbar", "player_info_cont/icon_leader/leader_glow",
           "player_info_cont/icon_instrument_cont/instrument_color",
           "player_info_cont/icon_instrument_cont/instrument_color_flame01",
           "player_info_cont/gamertag/slot", "player_info_cont/gamertag/color", "player_info_cont/gamertag/highlight")
    inst = v.at("player_info_cont/icon_instrument_cont").set(pos=(80, -59))
    for k in inst.kids():
        if k.id != qbkey("instrument_icon"):
            k.gone()
    inst.at("instrument_icon").set(dims=(70, 70), rgba=[255, 255, 255, 255])
    v.at("player_info_cont/icon_leader").set(texture="leader_indicator", dims=(64, 64), pos=(-84, -59))
    v.at("player_info_cont/gamertag").set(pos=(0, -31))
    v.at("player_info_cont/gamertag/gamertag").set(dims=(230, 34), font="fontgrid_text_a8", rgba=NEGRO, **AJUSTA)
    fr = v.at("frame")
    # su estandarte arriba de la columna, con el nombre del rockero (o el titulo del submenu) encima
    fr.add(sprite("wt_m_estandarte", "Menu_Player_banner", (270, 141), (0, -262), 6.5))
    v.at("menu_elements_cont/subheading").set(pos=(-3, -262), dims=(230, 36), font="fontgrid_text_a11", rgba=CLARO,
                                              use_shadow=False, **AJUSTA)
    v.at("menu_elements_cont/viewport_menu_cont/viewport_menu_window").set(pos=(13, -263), dims=(223, 139))
    # a quien se esta eligiendo o configurando: la columna en rojo y su flecha encima (templates/plano/wt_sala_columna.q)
    marca = v.at("frame_highlight")
    # papel algo mas oscuro (no rojo: la fila elegida va en rojo y se perdia)
    brillo = dict(papel, blend="blend", rgba=[40, 20, 15, 60])
    marca.at("lobby_frame_hl").set(z_priority=6.2, **brillo)
    marca.add(sprite("wt_sel_arrow", "list_arrow", (70, 70), (0, -350), 14.0).set(rot_angle=180.0))
    otra = sprite("wt_managed", "Menu_Player_bg", (307, 645), (-8.5, 86), 6.2).set(alpha=0.0, **brillo)
    otra.add(sprite("wt_managed_arrow", "list_arrow", (70, 70), (8.5, -436), 14.0).set(rot_angle=180.0))
    fr.add(otra)
    vp.prop("wt_managed_alpha", "frame/wt_managed", "alpha", "float")
    vp.mute("lobby_frame_sm_rgba")
    fr.add(sprite("wt_arrow_up", "list_arrow", (32, 32), (112, -166), 12.0))
    fr.add(sprite("wt_arrow_dn", "list_arrow", (32, 32), (112, -140), 12.0).set(rot_angle=180.0))
    for n in ("wt_arrow_up", "wt_arrow_dn"):
        vp.prop(n + "_alpha", "frame/" + n, "alpha", "float")

    r = d["band_lobby"].root
    r.hide("background", "paper_bg_fade")
    # su franja de hormigon (la raiz de WoR esta en (128, 72))
    r.add(capa("band_play", "wt_m_fondo", (-128, -72), 0.5, (BANDA,), quedan={"band_selec_bg"}))
    c = r.at("band_viewports_cont")
    c.at("band_viewport_vmenu").set(pos=(-118, -146 + SALA_BAJA))
    c.at("remote_players/remote_players_menu").set(pos=(-484, 20))
    t = c.at("ticker").set(pos=(222, -117))
    t.hide("friendsfeed_bord", "demigod_ampzilla")
    t.at("ticker_content").set(pos=(38, 55))
    # cabecera (modo de juego y avisos): WoR la pone con su letra a1 y su dorado; en su band_play es su letra en gris
    # claro (online_ticker_vert_text, [222 222 222])
    cabecera = dict(font="fontgrid_text_a8", rgba=[222, 222, 222, 255], use_shadow=True, shadow_rgba=[0, 0, 0, 255], shadow_offs=(2, 2))
    t.at("ticker_content/band_name_game_mode/game_state").set(**cabecera)
    t.at("ticker_content/message_cont/transient_msg_cont/msg_text").set(**cabecera)


SALA_BAJA = 340         # las columnas asoman por abajo, como en su band_play


# ------------------------------------------------------------------------------------------------ piezas
def _con(fn, *suyas: tuple[str, str]):
    """La pieza lee antes sus plantillas (las capas se copian de ellas)."""
    def pieza(t) -> None:
        S.carga(t, *suyas)
        fn(t)
    return pieza


DIALOGO = ("dialog_box", SHARED)
PIEZAS = {
    "escenario": escenario,
    "lista": _con(piezas._pantalla("pak/songlist.pak.xen"), ("Setlist_B", SETLIST),
                  ("Setlist_B_difficulty_desc", SETLIST)),
    "sala": _con(piezas._pantalla("pak/band_lobby.pak.xen"), ("band_play", BANDA)),
    "dialogos": _con(lambda t: piezas._compartidas(t, {"wt_dialog_bg": (SHARED, "dialog_bg")}, [
        "dialog_box_bkgd", "dialog_box_standard", "dialog_box_universal", "dialog_box_universal_item_sm",
        "dialog_box_universal_item_lg", "menurow_txt_desc"]), DIALOGO),
    "pausa": _con(lambda t: piezas._compartidas(t, {"wt_dialog_bg": (SHARED, "dialog_bg")}, ["pause_menu"]),
                  DIALOGO, ("pause_menu", SHARED)),
    "fallo": _con(piezas._pantalla("pak/fail_song.pak.xen"), ("dialog_box_fail", SHARED)),
}

SHARED_DESCS = dict(descs.SHARED_DESCS, dialog_box_bkgd=ventanas.fondo, dialog_box_standard=ventanas.aviso,
                    dialog_box_universal=ventanas.ayuda, dialog_box_universal_item_sm=ventanas.ayuda_fila,
                    dialog_box_universal_item_lg=ventanas.ayuda_fila, pause_menu=ventanas.pausa)

# pak de WoR -> (pak del juego, plantillas, funcion, imagenes del juego, imagenes de WoR que sobran)
SCREENS = dict(descs.SCREENS)
SCREENS["pak/songlist.pak.xen"] = (
    SETLIST, ["songlist", "songlist_header_desc", "songlist_item", "songlist_options"] + MARCADORES, lista,
    ["setlist_B_scrollthumb", "scribble_middle",
     # las de su Setlist_B_info_desc
     "setlist_B_info_BG2", "setlist_B_info_BG2b", "setlist_B_info_BG2c", "setlist_griffin", "setlist_B_db_icon",
     "icon_no_instrument", "song_complete_star", "song_complete_star_perfect"],
    descs.SCREENS["pak/songlist.pak.xen"][4])
SCREENS["pak/band_lobby.pak.xen"] = (
    BANDA, ["band_lobby", "band_lobby_viewport", "character_selection", "character_selection_item"] + MARCADORES, sala,
    ["Menu_Player_bg", "Menu_Player_banner", "leader_indicator", "list_arrow"],
    descs.SCREENS["pak/band_lobby.pak.xen"][4])
SCREENS["pak/fail_song.pak.xen"] = ("PAK/fail_song.pak.xen", ["dialog_box_alternate"], ventanas.fallo, [],
                                   descs.SCREENS["pak/fail_song.pak.xen"][4])
