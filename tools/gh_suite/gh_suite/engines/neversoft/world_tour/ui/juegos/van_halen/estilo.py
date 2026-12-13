"""Aspecto de Guitar Hero: Van Halen. Se hace pantalla a pantalla con las plantillas del propio juego (desc_propia); lo
que aun no esta hecho queda como en WoR.

Menu principal y submenus: planos, como en el juego. Fondo main_menu_layout (franjas que entran y se mueven, wt_front.q)
con el escenario detras, y cada opcion es una de sus cintas (menu_tape_01..05) con sus dos spinners.

El juego pone detras un video (VHstage02, 145 MB). WoR no reproduce videos en streaming despues del arranque (ni los
suyos: probado con logo_intro en las ranuras 0 y 3) y en el bufer de bink no cabe, asi que van tres fotogramas suyos
que se funden uno en otro (el plano es fijo; cambian las luces).

Lista de canciones y sala de banda: la estructura de WoR (sus scripts) con el dibujo de Van Halen. Los contenedores de
sus plantillas (Setlist_B, band_play) van enteros dentro de las de WoR, en el mismo sitio de la pantalla; lo que cambia
cada fila o cada recuadro de WoR se viste con sus piezas (letra fontgrid_text_3, cinta del foco, papel de la columna).
"""
import copy
import io
import struct

import importlib.util
from pathlib import Path

import piezas
import descs
from descs import HALF, HUD_EXTRA, MARCADORES, WT_DESCS, Desc, Node, hud_desc, marcadores, personaje, replace_keys, sprite  # noqa: F401
from gh_suite.formats.graphics.gh_tex import swap16, tile
from juego import IMG, QB, SHARED, Falta
from wor_pak import PakEntry, dechnk, read_pak
from wt_chart import qbkey

_sp = importlib.util.spec_from_file_location("ventanas_van_halen", Path(__file__).with_name("ventanas.py"))
ventanas = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(ventanas)

CINTAS = [f"menu_tape_0{i}" for i in range(1, 6)]
PELICULA = "VHstage02"
FOTOGRAMAS = {"wt_vh_stage_a": 300, "wt_vh_stage_b": 900, "wt_vh_stage_c": 1800}   # luces amarillas, rojas, moradas
MOLDE = 0xCDF14FAF      # una imagen de 1024x512 DXT1 de su ui_shared: su cabecera vale para las nuestras


def _fotogramas(t) -> None:
    import cv2
    from PIL import Image
    f = t.juego.root.parent / f"MOVIES/BIK/{PELICULA}.bik.xen"
    if not f.is_file():
        raise Falta(f"video {PELICULA}")
    molde = t.juego.por_clave(IMG, MOLDE, SHARED)
    if molde is None or struct.unpack_from(">HH", molde.data, 8) != (1024, 512) or molde.data[0x16] != 1:
        raise Falta("imagen de 1024x512 para el escenario")
    c = cv2.VideoCapture(str(f))
    quiero, i = {v: k for k, v in FOTOGRAMAS.items()}, 0
    while quiero:
        ok, img = c.read()
        if not ok:
            raise Falta(f"video {PELICULA}: no llega al fotograma {min(quiero)}")
        if i in quiero:
            im = Image.fromarray(cv2.cvtColor(cv2.resize(img, (1024, 512), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB))
            b = io.BytesIO()
            im.save(b, "DDS", pixel_format="DXT1")
            dxt = b.getvalue()[128:128 + 1024 * 512 // 2]
            data = molde.data[:0x1000] + swap16(tile(dxt, 256, 128, 8))
            t.recurso(PakEntry(IMG, 0, 0, 0, 0, 0, data, 4096), quiero.pop(i))
        i += 1
    c.release()


def _cinta(t, n: str) -> None:
    """Una cinta con las propiedades de la fila de WoR: sus pantallas cambian texto, color y letra por ellas."""
    piezas.desc_propia(t, n, (SHARED,), "wt_" + n, ("item_text", "item_color"))
    rel = f"qb/uidesc_{t.con_prefijo('wt_' + n)}.qb.xen"
    data = piezas.con_props(t.archivos[rel], {"menurow_txt_item_text": "item_text", "menurow_txt_item_rgba": "item_color"})
    d = Desc(data)
    d.prop("menurow_txt_item_font", "text", "font", "checksum")
    t.archivos[rel] = d.build()


def _fila_wor(t) -> None:
    """Las pantallas de WoR (opciones...) cambian sus filas por las propiedades de su plantilla (menurow_txt_item_text,
    menurow_ico_item_texture...): alli la fila es la suya, sin la posicion propia de su raiz, con la letra de las cintas."""
    by = {e.name: e for e in read_pak(dechnk((t.wor / "pak/ui_shared.pak.xen").read_bytes()))[0] if e.type == QB}
    d = Desc(by[qbkey("uidesc_menurow_txt_desc")].data)
    d.root.set(pos=(0, 0))
    r = d.s.get(qbkey("rect"))
    r.values[0] = r.values[1] = 0
    final = t.con_prefijo("wt_menurow_plano")
    viejo = qbkey("uidesc_menurow_txt_desc")
    d.q.items = [i for i in d.q.items if i.name == viejo]
    d.q.items[0].name = qbkey("uidesc_" + final)
    for m in d.s.members:
        if m.value == viejo:
            m.value = qbkey("uidesc_" + final)
    t.archivos[f"qb/uidesc_{final}.qb.xen"] = d.build()


def escenario(t) -> None:
    """El menu es plano: el fondo, las cintas y el escenario. La zona 3D solo la usa la sala de banda."""
    piezas.desc_propia(t, "main_menu_layout", (SHARED,), "wt_main_menu_layout",
                       ("MM_bg_top_pos", "MM_black_stripe_02_alpha", "logoGH_VH_alpha"))
    for n in CINTAS:
        _cinta(t, n)
    _fila_wor(t)
    _fotogramas(t)
    # la sala de banda es la de World Tour: su escenario z_soundcheck (Van Halen no tiene), en el hueco de WoR
    j, c = t.juego, t.juego.f["escenario"]
    rel = f"ZONES/{c['zona']}.pak.xen"
    while not j.existe(rel):
        if j.base is None:
            raise Falta(f"escenario {c['zona']} para la sala")
        j = j.base
    if j is not t.juego:
        t.juego.prestado[f"escenario {c['zona']} (sala de banda)"] = j.nombre
    if t.zonas:
        piezas.zona_convertida(t, j, dechnk((j.root / rel).read_bytes()))
    for n in c["particulas"]:
        t.archivos[f"qb/{n}.qb.xen"] = j.qb_global(n)


# ------------------------------------------------------------------------------------------------ lista y sala
LETRA = "wt_fontgrid_text_3"            # su letra de listas y columnas (WoR no la tiene; tiene ene y acentos)
NEGRO, GRANATE = [20, 20, 20, 255], [150, 20, 20, 255]
_SUYAS: dict[str, Desc] = {}            # sus plantillas, leidas por la pieza antes de montar el pak


def _letra(t) -> None:
    t.recurso(t.juego.busca(piezas.FNT, "fontgrid_text_3"), LETRA)


def _solo(n: Node, quedan: set[str] | None = None, fuera: set[str] = frozenset()) -> Node:
    """Deja en n solo los hijos nombrados (o quita los de fuera). Es una copia suya: se puede recortar."""
    c = n.st.get(qbkey("children"))
    c.values = [x for x in c.values if (quedan is None or Node(x).id in {qbkey(k) for k in quedan})
                and Node(x).id not in {qbkey(k) for k in fuera}]
    return n


def _z(n: Node, z: float) -> None:
    """Todo a la misma altura de dibujo: la suya (fondo a 10, sombras a 40...) tapaba los menus de WoR que salen encima
    (menu de una cancion, filtros)."""
    if n.p is not None:
        n.set(z_priority=z)
    for k in n.kids():
        _z(k, z)


def _capa(suya: Desc, nombre: str, pos, z: float, **recorte) -> Node:
    """Copia de la raiz de su plantilla como contenedor nuevo, en pos (lo que la raiz de WoR esta desplazada)."""
    n = _solo(copy.deepcopy(suya.root), **recorte)
    _z(n, z)
    return n.set(local_id=nombre, pos=pos)


def lista(d: dict[str, Desc]) -> None:
    marcadores(d["player_records"].root, d["player_records_row"].root)
    x = d["songlist"]
    r = x.root
    r.hide("songlist_tabs_cont", "songlist_cont/songlist_bg_illo", "songlist_cont/songlist_tab_subheader",
           "songlist_cont/rank_capsule", "songlist_cont/playlist_duration_cont")
    suya = _SUYAS["Setlist_B"]
    # papel y sombras debajo de las filas; dibujo, barra, flechas y cinta encima (z como en su plantilla)
    fondo = r.add(_capa(suya, "wt_vh_fondo", (0, 0), -2.0, quedan={"setlist_B_BG_container", "graphic_elements"}))
    _z(fondo.at("graphic_elements"), -1.0)          # las sombras, sobre el papel
    arriba = r.add(_capa(suya, "wt_vh_encima", (0, 0), 30.0,
                         quedan={"setlist_scroll_container", "drawings", "setlist_number_banner"}))
    arriba.at("setlist_scroll_container/setlist_B_scrollthumb").gone()     # el cohete lo mueve la barra de WoR
    arriba.at("setlist_scroll_container/scribble_lower").gone()
    # el titulo de la pantalla, en su cinta amarilla (donde su juego pone las estrellas)
    arriba.at("setlist_number_banner/number_of_stars").set(font=LETRA, rgba=NEGRO, fit_width="scale each line if larger",
                                                           fit_height="scale down if larger")
    x.prop("wt_title_text", "wt_vh_encima/setlist_number_banner/number_of_stars", "text", "string_wchar")
    c = r.at("songlist_cont")
    c.at("songlist_sticky_header").set(dims=(1000, 50), just=(0, 0), pos_anchor=(0, 0), pos=(-40, -196))
    r.at("songlist_smenu").set(dims=(1000, 410), pos=(100, 190))
    r.at("songlist_smenu/songlist_vmenu").set(dims=(1000, 410), spacing_between=0)
    # su barra (x 1130, de 180 a 590): solo el cohete; el riel es el suyo
    r.at("generic_scrollbar_wgt").set(pos=(1130, 392), scale=(1.0, 1.0), scroll_height_dims=(64, 330),
                                      Scroll_Thumb_texture="setlist_B_scrollthumb", scrollbar_track_alpha=0.0,
                                      z_priority=40.0)
    r.at("songlist_detail_cont").set(pos=(0, -3000))
    m = r.at("music_store_cont/songlist_bg_illo")       # la tienda comparte el fondo
    m.set(texture="setlist_bg", rgba=[150, 150, 150, 255])
    m.at("songlist_list_bg").set(texture="White", rgba=[0, 0, 0, 255])

    # separadores (Setlist_B_divider_desc): el trazo de rotulador con la letra clara encima
    d["songlist_header_desc"].mute("songlist_header_text_rgba")
    h = d["songlist_header_desc"].root
    h.set(dims=(1000, 50))
    h.hide("songlist_header_sprite")
    h.at("songlist_header_text").set(dims=(560, 34), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font=LETRA,
                                     rgba=[235, 228, 210, 255], internal_just=(0, 0), z_priority=4.0,
                                     fit_width="scale each line if larger", fit_height="scale down if larger")
    h.add(sprite("wt_vh_trazo", "scribble_middle", (700, 46), (0, 2), 3.0))

    # filas (Setlist_B_listing_desc): negro sobre el papel
    it = d["songlist_item"]
    it.mute("songlist_item_text_rgba", "songlist_item_sub_text_rgba", "songlist_item_highlight_bar_alpha",
            "songlist_source_icon_alpha")
    i = it.root
    i.set(dims=(1000, 46))
    i.hide("songlist_source_icon", "songlist_item_sub_text", "songlist_item_highlight_bar")
    i.at("songlist_item_text").set(dims=(700, 40), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font=LETRA, rgba=NEGRO,
                                   internal_just=(0, 0), fit_width="scale each line if larger",
                                   fit_height="scale down if larger")
    i.at("in_playlist_pos").set(just=(0, 0), pos_anchor=(0, 0), pos=(-380, 0), font=LETRA, rgba=GRANATE)

    # menu de una cancion (tocar, anadir, ordenar, filtrar): su Setlist_B_difficulty_desc
    ventanas.opciones(d["songlist_options"])


def wt_desc(name: str, data: bytes) -> bytes:
    """Sus plantillas que van enteras en el pak de la lista: con su letra (en el tema con otro nombre). En la fila
    elegida el titulo ocupaba todo el ancho (840) y los nombres largos pasaban por encima del grifo de la izquierda:
    empieza a su derecha y se encoge si no cabe."""
    from qb_io import QbFile
    q = QbFile(data)
    for i in q.items:
        replace_keys(i.value, {qbkey("fontgrid_text_3"): qbkey(LETRA)})
    data = q.build()
    if name != "Setlist_B_info_desc":
        return data
    d = Desc(data)
    d.root.at("setlist_info_text/setlist_info_title_artist").set(
        pos=(70, -22.68), dims=(690, 70), fit_width="scale each line if larger", fit_height="scale down if larger")
    return d.build()


# la fila elegida es su Setlist_B_info_desc: la cinta americana gris con el titulo en rojo y las puas de dificultad.
# No tiene setlist_info_title_artist_wrap_alpha, que solo toca World Tour ([lista] foco_props)
NO_USA = {"Setlist_B_info_desc": ["setlist_info_title_artist_wrap_alpha"]}


def sala(d: dict[str, Desc]) -> None:
    """band_play: las cuatro columnas de papel (band_play_menu) abajo, sobre su caja de papel y la franja azul, con sus
    dibujos a los lados; la banda, encima, en su escenario. Medidas de las columnas: las de Smash Hits (misma sala)."""
    marcadores(d["player_records"].root, d["player_records_row"].root)
    personaje(d)
    vp = d["band_lobby_viewport"]
    vp.mute("instrument_icon_rgba")
    v = vp.root
    papel = dict(texture="Menu_Player_bg", dims=(300, 645), just=(0, 0), pos_anchor=(0, 0), pos=(-2.7, 84))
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
    v.at("player_info_cont/gamertag/gamertag").set(dims=(230, 34), font=LETRA, rgba=NEGRO,
                                                   fit_width="scale each line if larger",
                                                   fit_height="scale down if larger")
    fr = v.at("frame")
    v.at("menu_elements_cont/subheading").set(pos=(-3, -277), dims=(240, 34), font=LETRA, rgba=NEGRO,
                                              use_shadow=False, fit_width="scale each line if larger",
                                              fit_height="scale down if larger")
    v.at("menu_elements_cont/viewport_menu_cont/viewport_menu_window").set(pos=(13, -263), dims=(223, 139))
    # a quien se esta eligiendo o configurando: la columna en rojo y su flecha encima (wt_sala_columna.q)
    marca = v.at("frame_highlight")
    # papel algo mas oscuro (no rojo: la fila elegida va en rojo y se perdia)
    brillo = dict(papel, blend="blend", rgba=[40, 20, 15, 60])
    marca.at("lobby_frame_hl").set(z_priority=6.2, **brillo)
    marca.add(sprite("wt_sel_arrow", "setlist_popup_scroll_arrow", (70, 70), (0, -330), 14.0).set(rot_angle=180.0))
    otra = sprite("wt_managed", "Menu_Player_bg", (300, 645), (-2.7, 84), 6.2).set(alpha=0.0, **brillo)
    otra.add(sprite("wt_managed_arrow", "setlist_popup_scroll_arrow", (70, 70), (2.7, -414), 14.0).set(rot_angle=180.0))
    fr.add(otra)
    vp.prop("wt_managed_alpha", "frame/wt_managed", "alpha", "float")
    vp.mute("lobby_frame_sm_rgba")
    fr.add(sprite("wt_arrow_up", "setlist_popup_scroll_arrow", (32, 32), (112, -166), 12.0))
    fr.add(sprite("wt_arrow_dn", "setlist_popup_scroll_arrow", (32, 32), (112, -140), 12.0).set(rot_angle=180.0))
    for n in ("wt_arrow_up", "wt_arrow_dn"):
        vp.prop(n + "_alpha", "frame/" + n, "alpha", "float")

    r = d["band_lobby"].root
    r.hide("background", "paper_bg_fade")
    # su band_play entera (la raiz de WoR esta en (128, 72)): franja azul y caja de papel debajo de las columnas,
    # los dibujos de los lados encima
    suya = _SUYAS["band_play"]
    for capa in (r.add(_capa(suya, "wt_vh_fondo", (-128, -72), 0.5, quedan={"band_selec_bg", "paper"})),
                 r.add(_capa(suya, "wt_vh_dibujos", (-128, -72), 40.0, quedan={"drawings"}))):
        _a_recursos(capa, GRANDES)
    c = r.at("band_viewports_cont")
    c.at("band_viewport_vmenu").set(pos=(-118, -146 + SALA_BAJA))
    c.at("remote_players/remote_players_menu").set(pos=(-484, 20))
    t = c.at("ticker").set(pos=(222, -117))
    t.hide("friendsfeed_bord", "demigod_ampzilla")
    t.at("ticker_content").set(pos=(38, 55))
    # cabecera (modo de juego y avisos): WoR la pone con su letra a1 y su dorado; en su band_play es su letra en gris
    # claro (online_ticker_vert_text, [222 222 222])
    cabecera = dict(font=LETRA, rgba=[222, 222, 222, 255], use_shadow=True, shadow_rgba=[0, 0, 0, 255], shadow_offs=(2, 2))
    t.at("ticker_content/band_name_game_mode/game_state").set(**cabecera)
    t.at("ticker_content/message_cont/transient_msg_cont/msg_text").set(**cabecera)


SALA_BAJA = 340         # las columnas asoman por abajo, como en su band_play
# las grandes no caben en el pak de la sala (no puede crecer): van al pak del tema con nombre propio
GRANDES = {"band_selec_bg": "wt_vh_band_selec_bg", "matchmaking_box": "wt_vh_matchmaking_box",
           "band_selec_left": "wt_vh_band_selec_left", "band_selec_right": "wt_vh_band_selec_right"}


def _a_recursos(n: Node, nombres: dict[str, str]) -> None:
    tex = n.p.get(qbkey("texture"))
    for viejo, nuevo in nombres.items():
        if tex == qbkey(viejo):
            n.set(texture=nuevo)
    for k in n.kids():
        _a_recursos(k, nombres)


def _con(nombre: str, pak: str, fn, *otras: tuple[str, str]):
    def pieza(t) -> None:
        _letra(t)
        descs.KEYS.update(t.keys)
        _SUYAS[nombre] = Desc(t.juego.busca(QB, "uidesc_" + nombre, pak).data)
        ventanas.carga(t, *otras)
        fn(t)
    return pieza


def _ventanas(fn, *suyas: tuple[str, str]):
    def pieza(t) -> None:
        _letra(t)
        ventanas.carga(t, *suyas)
        fn(t)
    return pieza


DIALOGO = ("dialog_box", SHARED)
PLANTILLAS_DE = ("plano",)          # templates/plano/wt_ui.q: menu principal plano
PIEZAS = {
    "escenario": escenario,
    "lista": _con("Setlist_B", "PAK/setlist.pak.xen", piezas._pantalla("pak/songlist.pak.xen", recursos=piezas.CUERO),
                  ("Setlist_B_difficulty_desc", "PAK/setlist.pak.xen")),
    "sala": _con("band_play", "PAK/band_mode.pak.xen", piezas._pantalla(
        "pak/band_lobby.pak.xen", recursos=piezas.CUERO | {n: ("PAK/band_mode.pak.xen", v) for v, n in GRANDES.items()})),
    "dialogos": _ventanas(lambda t: piezas._compartidas(t, {"wt_dialog_bg": (SHARED, "dialog_bg"), "wt_dialog_bg_menu": (SHARED, "dialog_bg_menu")}, ["dialog_box_bkgd", "dialog_box_standard",
                                                                 "dialog_box_universal", "dialog_box_universal_item_sm",
                                                                 "dialog_box_universal_item_lg", "menurow_txt_desc"]),
                          DIALOGO),
    "pausa": _ventanas(lambda t: piezas._compartidas(t, {}, ["pause_menu"]), DIALOGO, ("pause_menu", SHARED)),
    "fallo": _ventanas(piezas._pantalla("pak/fail_song.pak.xen"), ("dialog_box_fail", SHARED)),
}

SHARED_DESCS = dict(descs.SHARED_DESCS, dialog_box_bkgd=ventanas.fondo, dialog_box_standard=ventanas.aviso,
                    dialog_box_universal=ventanas.ayuda, dialog_box_universal_item_sm=ventanas.ayuda_fila,
                    dialog_box_universal_item_lg=ventanas.ayuda_fila, pause_menu=ventanas.pausa)

# pak de WoR -> (pak del juego, plantillas, funcion, imagenes del juego, imagenes de WoR que sobran)
SCREENS = dict(descs.SCREENS)
SCREENS["pak/songlist.pak.xen"] = (
    "PAK/setlist.pak.xen", ["songlist", "songlist_header_desc", "songlist_item", "songlist_options"] + MARCADORES, lista,
    ["setlist_bg", "inner_shadow", "bottom_right_seetlist", "setlist_number_banner", "setlist_B_scrollbar",
     "setlist_B_scrollthumb", "setlist_popup_scroll_arrow", "scribble_lower", "scribble_middle",
     # las de su Setlist_B_info_desc
     "setlist_highlight", "setlist_griffin", "setlist_B_db_icon", "icon_no_instrument", "45_highlight_spinner",
     "setlist_popup_sm_frame", "setlist_popup_white_bkgd"],
    descs.SCREENS["pak/songlist.pak.xen"][4])
SCREENS["pak/band_lobby.pak.xen"] = (
    "PAK/band_mode.pak.xen", ["band_lobby", "band_lobby_viewport", "character_selection", "character_selection_item"]
    + MARCADORES, sala,
    ["Menu_Player_bg", "leader_indicator", "setlist_popup_scroll_arrow"],
    descs.SCREENS["pak/band_lobby.pak.xen"][4])
SCREENS["pak/fail_song.pak.xen"] = ("PAK/fail_song.pak.xen", ["dialog_box_alternate"], ventanas.fallo, [],
                                   descs.SCREENS["pak/fail_song.pak.xen"][4])


_VH_PANEL = dict(texture="dialog_bg", rgba=[72, 64, 58, 240])


def _estadisticas_vh(d: dict[str, Desc], im: str = "wt_det") -> None:
    descs.estadisticas(d, im)
    d["song_summary_details_gh5"].root.at("wt_leather").set(**_VH_PANEL)


def _resultados_vh(d: dict[str, Desc]) -> None:
    descs.resultados(d)
    r = d["song_summary_single"].root
    r.at("wt_leather").set(**_VH_PANEL)
    f = r.at("frames_l")
    f.at("career_meter/frame_anim/streak_frame").set(**_VH_PANEL)
    f.at("challenges/challenge_frame/frame_texture_qp").set(**_VH_PANEL)
    f.at("GHTracks/GHTracks_frame").set(**_VH_PANEL)
    m = d["song_summary_multi"].root
    m.at("wt_leather").set(**_VH_PANEL)
    m.at("qp_band_award_menu/frame_bot").set(**_VH_PANEL)
    m.at("award_and_career_frame/career_meter/transform_meter/song_summary_mainstats_bg").set(**_VH_PANEL)
    m.at("GHTracks/GHTracks_frame").set(**_VH_PANEL)
    k = m.at("right column")
    for i in (1, 2, 3, 4):
        k.at(f"player_stat_list/p{i}/song_summary_playerStats_BG_{i}").set(**_VH_PANEL)
    d["song_summary_details_gh5"].root.at("wt_leather").set(**_VH_PANEL)


_res_base = descs.SCREENS["pak/song_breakdown.pak.xen"]
SCREENS["pak/song_breakdown.pak.xen"] = (
    _res_base[0], _res_base[1], _resultados_vh,
    {k: v for k, v in _res_base[3].items() if k != "wt_res_leather"}, _res_base[4])
_det_base = descs.SCREENS["pak/song_summary_details.pak.xen"]
SCREENS["pak/song_summary_details.pak.xen"] = (
    _det_base[0], _det_base[1], _estadisticas_vh,
    {k: v for k, v in _det_base[3].items() if k != "wt_det_leather"}, _det_base[4])
