"""Aspecto de Smash Hits sobre las plantillas de WoR. Mismas reglas que descs.py: no se borra ni se reordena ningun nodo.

Medidas: las de las plantillas del disco (Setlist_B, dialog_box, pause_menu, band_play_menu, generic_menu,
song_complete_4p, song_summary_details), pasadas al arbol de WoR. Para compararlas: tools/wt_ui/vista.py.
"""
import copy

import anim_origen
import lista_juego
import piezas
from descs import DETALLES, HUD_EXTRA, MARCADORES, Desc, Node, base, dato, puntos, siguiente, sprite, suelto, textos  # noqa: F401
from juego import SHARED, Falta
from build_customs import qskey
from qb_io import QbFile
from wor_pak import dechnk, read_pak
from wt_chart import qbkey

# bordello = textos y opciones; denim = titulos (los nombres son los de World Tour: ver [nombres] de la ficha)
F_DLG, F_TITLE, F_ROW = "fontgrid_text_a6", "fontgrid_text_A11_Large", "wt_title_a1"
ORO, CREMA, NEGRO = [203, 151, 51, 255], [206, 197, 161, 255], [20, 20, 20, 255]
TINTA = [30, 30, 30, 180]
SOMBRA = dict(use_shadow=True, shadow_rgba=NEGRO, shadow_offs=(3, 3))
CABE = dict(fit_width="scale each line if larger", fit_height="scale down if larger")


# ------------------------------------------------------------------------------------------------ avisos
def titulo(n: Node, w: int, h: int) -> Node:
    return n.set(font=F_TITLE, rgba=CREMA, dims=(w, h), internal_scale=(1, 1), **SOMBRA, **CABE)


def dlg_fondo(d: Desc) -> None:
    c = d.root.at("body_cont")
    for k in c.kids():
        k.gone()
    c.add(sprite("wt_dialog", "wt_dialog_bg", (1130, 700), (0, -8), 1.0))


def dlg_aviso(d: Desc) -> None:
    r = d.root
    r.at("dlog_body_cont/dialog_box_bkgd").gone()
    r.at("dlog_darken_sprite").set(rgba=[0, 0, 0, 0])
    r.add(sprite("wt_rayos", "wt_bg_a", (1280, 720), (0, 0), 492.0))
    r.add(sprite("wt_rayos2", "wt_bg_b", (1280, 720), (0, 0), 492.1))
    d.prop("wt_bg2_alpha", "wt_rayos2", "alpha", "float")
    r.add(sprite("wt_obj_l", "wt_dialog_objl", (512, 512), (-486, 18), 496.0))
    r.add(sprite("wt_obj_r", "wt_dialog_objr", (512, 512), (393, 15), 496.0))
    r.add(sprite("wt_dialog_wings", "wt_wings", (600, 512), (-1.7, -231), 494.0))
    r.add(sprite("wt_dialog", "wt_dialog_bg", (680, 677), (0.4, -25.3), 495.0))
    r.at("dlog_heading_text_cont").set(pos=(644.6, 188))
    titulo(r.at("dlog_heading_text_cont/dlog_heading"), 440, 70)
    r.at("dlog_body_cont/dlog_body_vmenu").set(pos=(3, 206))
    r.at("dlog_body_cont/dlog_body_vmenu/dlog_body").set(dims=(560, 190), font=F_DLG, rgba=ORO, **SOMBRA)
    r.at("dlog_body_cont/dlog_vmenu_container").set(pos=(642, 506))


def dlg_ayuda(d: Desc) -> None:
    titulo(d.root.at("layout_container/dlog_body_cont/dlog_heading_text_cont").set(pos=(644, 195)).at("dlog_heading"), 440, 60)


def dlg_ayuda_fila(d: Desc) -> None:
    d.root.at("menu/text").set(rgba=CREMA)


def menu_fila(d: Desc) -> None:
    d.root.at("menurow_txt_desc_hmenu/menurow_txt_item").set(font=F_DLG, rgba=ORO, **SOMBRA)


def fila_suelta(t) -> bytes:
    """Fila de nuestras listas: la de WoR (mismas propiedades) sin la posicion propia de su raiz, que descoloca una lista con
    filas de tamano fijo. Se llama menurow_plano."""
    by = {e.name: e for e in read_pak(dechnk((t.wor / "pak/ui_shared.pak.xen").read_bytes()))[0] if e.type == qbkey(".qb")}
    d = Desc(by[qbkey("uidesc_menurow_txt_desc")].data)
    menu_fila(d)
    d.root.set(pos=(0, 0))
    r = d.s.get(qbkey("rect"))
    r.values[0] = r.values[1] = 0
    viejo, nuevo = qbkey("uidesc_menurow_txt_desc"), qbkey("uidesc_menurow_plano")
    for i in d.q.items:
        i.name = nuevo if i.name == viejo else qbkey("uidesc_menurow_plano_2")
    for m in d.s.members:
        if m.value == viejo:
            m.value = nuevo
    return d.build()


def dlg_fallo(d: dict[str, Desc]) -> None:
    r = d["dialog_box_alternate"].root
    r.at("dialog_box_bkgd").gone()
    r.add(sprite("wt_dialog_wings", "wt_wings", (600, 512), (1.5, -220), 494.5))
    r.add(sprite("wt_dialog", "wt_dialog_bg", (780, 777), (2.9, 3), 495.0))
    c = r.at("dlog_body_cont")
    c.at("dlog_heading_text_cont").set(pos=(1.5, -206))
    titulo(c.at("dlog_heading_text_cont/dlog_heading"), 440, 70)
    i = c.at("dlog_fail_song_info_container").set(pos=(0, -66))
    i.at("dlog_fail_song_title").set(dims=(620, 56), font=F_DLG, rgba=ORO, **SOMBRA)
    for path in ("dlog_fail_song_info", "dlog_fail_song_info_prac", "dlog_fail_song_info_stars_cont/dlog_fail_song_info_stars",
                 "dlog_fail_song_info_stars_cont/difficulty"):
        for k in i.at(path).kids():
            if k.p.get(qbkey("font")) is not None:
                k.set(font=F_TITLE, rgba=CREMA, **SOMBRA)
    i.at("dlog_fail_song_info_stars_cont/dialog_fail_illo").gone()
    c.at("dlog_vmenu_container").set(pos=(0, 150))


# ------------------------------------------------------------------------------------------------ pausa
def pausa(d: Desc) -> None:
    r = d.root
    r.at("pause_menu_darken").set(rgba=[0, 0, 0, 110])
    b = r.at("pause_menu_bg_cont")
    # los dos tickets, corridos a la derecha: a la izquierda WoR pone la cancion, los retos y los poderes
    b.add(sprite("wt_ticket2", "wt_pause_ticket", (712, 712), (231, 112), 599.5).set(rot_angle=-16.0))
    b.add(sprite("wt_ticket", "wt_pause_ticket", (712, 712), (284, 98), 600.0).set(rot_angle=-10.0))
    b.at("pause_menu_title").set(just=(0, 0), internal_just=(0, 0), pos_anchor=(0, 0), pos=(222, -190), dims=(330, 78),
                                 rot_angle=-10.0, font=F_TITLE, rgba=[0, 0, 0, 255], use_shadow=False, **CABE)
    b.at("pause_menu_barrel_cont").set(just=(0, -1), pos_anchor=(0, 0), pos=(272, -112), rot_angle=-10.0)
    d.prop("wt_ticket_pos", "pause_menu_bg_cont", "pos", "pair")        # re_wt_pause_anim
    b.add(sprite("wt_song_strip", "wt_plate", (620, 110), (-322, -270), 600.0))
    b.at("pause_menu_song_name").set(font=F_TITLE, rgba=CREMA, pos=(-512, -270), dims=(384, 44), **SOMBRA, **CABE)
    for k in r.at("menu_header_deco").kids():
        k.gone()
    x, y = b.at("artist_info").p.get(qbkey("pos"))
    b.at("artist_info").set(pos=(x, y + 16))
    b.at("artist_info/intro_performed").set(font=F_DLG, rgba=ORO)
    b.at("artist_info/artist_name").set(font=F_DLG, rgba=ORO)
    for box in (b.at("challenge_bg_1"), r.at("power_bg"), r.at("challenge_bg_2"), r.at("power_challenge_bg")):
        c = box.at("bg_box_pieces")
        for k in c.kids():
            k.gone()
        c.add(sprite("wt_patch", "wt_dialog_bg", (540, 440), (196, 141), 602.0))
        if box.id not in (qbkey("power_bg"), qbkey("power_challenge_bg")):
            t = box.at("challenge_progress")
            for k in t.kids():
                k.gone()
            x, y = t.p.get(qbkey("pos"))
            titulo(t.set(pos=(x - 25, y + 2)), 280, 40)


# ------------------------------------------------------------------------------------------------ lista de canciones
def lista(d: dict[str, Desc]) -> None:
    marcadores(d["player_records"].root, d["player_records_row"].root)
    x = d["songlist"]
    r = x.root
    title = copy.deepcopy(r.at("songlist_tabs_cont/songlist_tab_in_focus/songlist_title_text"))
    r.hide("songlist_tabs_cont", "songlist_cont/songlist_bg_illo", "songlist_cont/songlist_tab_subheader",
           "songlist_cont/rank_capsule", "songlist_cont/playlist_duration_cont")
    c = r.at("songlist_cont")
    c.add(sprite("wt_black", "White", (1500, 720), (0, 0), -2.0).set(rgba=[0, 0, 0, 255]))
    c.add(sprite("wt_paper", "stone_regular_bg_2", (1520, 720), (0, 0), -1.0))
    c.add(sprite("wt_shade", "stone_regular_bg_4", (1400, 742), (27, 0.3), 0.5))
    # el marco va por encima de las filas, como el de WoR (songlist_frame_r, z 130)
    c.add(sprite("wt_frame", "stone_regular_bg_3", (1350, 730), (0, 0), 100.0))
    c.add(sprite("wt_frame2", "wt_stone_bg", (1350, 730), (0, 0), 100.1))
    x.prop("wt_bg2_alpha", "songlist_cont/wt_frame2", "alpha", "float")
    c.add(sprite("wt_title_plate", "wt_plate_title", (512, 256), (-1.5, -274), 101.0))
    c.add(sprite("wt_scrollbar", "setlist_B_scrollbar", (30, 540), (485, 11), 102.0))
    title.set(local_id="wt_title", hiddenlocal=False, alpha=1.0, just=(0, 0), pos_anchor=(0, 0), internal_just=(0, 0),
              pos=(-4.5, -278.5), z_priority=103.0)
    c.add(titulo(title, 340, 50))
    x.prop("wt_title_text", "songlist_cont/wt_title", "text", "string_wchar")
    c.at("songlist_sticky_header").set(dims=(1000, 50), just=(0, 0), pos_anchor=(0, 0), pos=(0, -206))
    r.at("songlist_smenu").set(dims=(1000, 440), pos=(140, 184))
    r.at("songlist_smenu/songlist_vmenu").set(dims=(1000, 440), spacing_between=0)
    r.at("generic_scrollbar_wgt").set(pos=(1125, 371), scale=(1.7, 1.7), scroll_height_dims=(64, 250),
                                      Scroll_Thumb_texture="setlist_B_scrollthumb", scrollbar_track_alpha=0.0,
                                      z_priority=120.0)
    r.at("songlist_detail_cont").set(pos=(0, -3000))
    # la tienda comparte el fondo
    m = r.at("music_store_cont/songlist_bg_illo")
    m.set(texture="stone_regular_bg_2", rgba=[130, 130, 130, 255])
    m.at("songlist_list_bg").set(texture="White", rgba=[0, 0, 0, 255])

    d["songlist_header_desc"].mute("songlist_header_text_rgba")
    h = d["songlist_header_desc"].root
    h.set(dims=(1000, 50))
    h.hide("songlist_header_sprite")
    h.at("songlist_header_text").set(dims=(420, 42), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font=F_DLG,
                                     rgba=[255, 255, 255, 255], internal_just=(0, 0), **SOMBRA)
    for n, px in (("wt_div_l", -332), ("wt_div_r", 332)):
        h.add(sprite(n, "setlist_B_list_divider_R", (230, 15), (px, 0), 3.0).set(rgba=NEGRO, alpha=0.5))

    it = d["songlist_item"]
    it.mute("songlist_item_text_rgba", "songlist_item_sub_text_rgba", "songlist_item_highlight_bar_alpha",
            "songlist_source_icon_alpha")
    i = it.root
    i.set(dims=(1000, 46))
    i.hide("songlist_source_icon", "songlist_item_sub_text", "songlist_item_highlight_bar")
    i.at("songlist_item_text").set(dims=(700, 36), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font=F_ROW, rgba=TINTA,
                                   text_case="upper", internal_just=(0, 0))
    i.at("in_playlist_pos").set(just=(0, 0), pos_anchor=(0, 0), pos=(425, 0), font=F_ROW, rgba=[130, 0, 0, 255])

    # menu de una cancion: la plancha de la dificultad (Setlist_B_difficulty_desc)
    o = d["songlist_options"].root.at("songlist_options_main_cont")
    o.at("songlist_options_bg").set(texture="setlist_popup_sm_frame", dims=(640, 560), pos=(-13, 31), z_priority=1.5)
    titulo(o.at("songlist_options_text").set(pos=(-14, 52)), 440, 46)
    o.at("songlist_options_scrollbar_cont").gone()
    o.at("songlist_options_smenu").set(dims=(400, 370), pos=(44, 122))


def wt_desc(name: str, data: bytes) -> bytes:
    """Setlist_B_info_desc: fuera lo que su lista usa en su carrera y aqui no hay (doble pedal, instrumentos)."""
    if name != "Setlist_B_info_desc":
        return data
    d = Desc(data)
    d.root.hide("setlist_info_text/double_kick", "setlist_info_text/icon_difficulty_expert_plus", "no_instrument_icon")
    return d.build()


# ------------------------------------------------------------------------------------------------ sala de banda
# band_play: cuatro columnas con la franja oscura (jugador), la dorada (menu) y las opciones.
SALA_BAJA = 340


def sala(d: dict[str, Desc]) -> None:
    marcadores(d["player_records"].root, d["player_records_row"].root)
    personaje(d)
    d["band_lobby_viewport"].mute("instrument_icon_rgba")
    v = d["band_lobby_viewport"].root
    v.at("frame/lobby_frame_sm").set(texture="Menu_Player_bg", dims=(307, 645), just=(0, 0), pos_anchor=(0, 0),
                                     pos=(-2.7, 84), z_priority=6.0)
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
    v.at("player_info_cont/gamertag/gamertag").set(dims=(215, 34), font=F_TITLE, rgba=CREMA, fit_height="scale down if larger")
    v.at("menu_elements_cont/subheading").set(pos=(-3, -277), dims=(215, 34), font=F_TITLE, rgba=[0, 0, 0, 255],
                                              use_shadow=False, fit_height="scale down if larger")
    v.at("menu_elements_cont/viewport_menu_cont/viewport_menu_window").set(pos=(13, -263), dims=(223, 139))
    # a quien se esta eligiendo o configurando (Formacion del grupo): su columna brilla en dorado y lleva una flecha encima.
    # WoR enciende y hace latir frame_highlight mientras se elige; mientras se configura, re_wt_lobby_column
    marca = v.at("frame_highlight")
    brillo = dict(texture="Menu_Player_bg", dims=(307, 645), just=(0, 0), pos_anchor=(0, 0), pos=(-2.7, 84), blend="add",
                  rgba=[255, 190, 60, 255])
    marca.at("lobby_frame_hl").set(z_priority=6.2, **brillo)
    marca.add(sprite("wt_sel_arrow", "wt_list_arrow", (70, 70), (0, -290), 14.0).set(rot_angle=180.0))
    otra = sprite("wt_managed", "Menu_Player_bg", (307, 645), (-2.7, 84), 6.2).set(alpha=0.0, **brillo)
    otra.add(sprite("wt_managed_arrow", "wt_list_arrow", (70, 70), (2.7, -374), 14.0).set(rot_angle=180.0))
    fr = v.at("frame")
    fr.add(otra)
    d["band_lobby_viewport"].prop("wt_managed_alpha", "frame/wt_managed", "alpha", "float")
    d["band_lobby_viewport"].mute("lobby_frame_sm_rgba")
    fr.add(sprite("wt_arrow_up", "wt_list_arrow", (30, 30), (106, -166), 12.0))
    fr.add(sprite("wt_arrow_dn", "wt_list_arrow", (30, 30), (106, -145), 12.0).set(rot_angle=180.0))
    for n in ("wt_arrow_up", "wt_arrow_dn"):
        d["band_lobby_viewport"].prop(n + "_alpha", "frame/" + n, "alpha", "float")

    r = d["band_lobby"].root
    r.hide("background")
    # la sombra de abajo (band_selec_bg), detras de las columnas
    r.at("paper_bg_fade").set(texture="band_selec_bg", dims=(1280, 640), pos=(0, 40), alpha=0.7)
    # en su disco las columnas asoman desde y = 506; aqui un poco mas, que las ayudas de WoR ocupan el pie
    c = r.at("band_viewports_cont")
    c.at("band_viewport_vmenu").set(pos=(-118, -146 + SALA_BAJA))
    c.at("remote_players/remote_players_menu").set(pos=(-484, 20))
    t = c.at("ticker").set(pos=(222, -117))
    t.hide("friendsfeed_bord", "demigod_ampzilla")
    t.at("ticker_content").set(pos=(38, 55))


# ------------------------------------------------------------------------------------------------ creador y personajes
def plancha(root: Node) -> None:
    """generic_bg: la plancha de metal con su cinta, a la izquierda."""
    m = root.at("menu")
    for k in m.kids():
        k.gone()
    m.add(sprite("wt_plancha", "wt_generic_bg", (686, 1253), (-388, -172), 1.0))


def cinta(t: Node, text: str, pos) -> None:
    for k in t.kids():
        if k.id != qbkey(text):
            k.gone()
    titulo(t.at(text).set(pos=pos, internal_just=(0, 0)), 325, 56)


def personaje(d: dict[str, Desc]) -> None:
    r = d["character_selection"].root
    plancha(r)
    cinta(r.at("generic_menu_title"), "character_selection_item_title", (71, 12))
    r.hide("fx/Dragon_Flame_CONT", "fx/Smoke_Container")
    r.at("character_selection_barrel_cont").set(pos=(61, -117))
    i = d["character_selection_item"].root
    i.at("character_selection_item_text").set(pos=(100, 113))
    i.at("character_selection_item_text/character_selection_item_window/character_selection_item_bio").set(
        dims=(340, 100), rgba=CREMA)


def creador(d: dict[str, Desc]) -> None:
    personaje(d)
    lista_emergente(d)
    r = d["generic_menu"].root
    plancha(r)
    cinta(r.at("generic_menu_title"), "generic_menu_title_text", (73, 12))
    r.hide("Smoke_Container", "Dragon_Flame_CONT")
    r.at("generic_menu_anchor/generic_menu_smenu").set(pos=(353, 175), dims=(400, 440))
    for n in ("generic_car_menu_text_item", "generic_car_hub_text_item"):
        d[n].root.at("generic_menu_smenu_textitem_text").set(font=F_DLG, rgba=ORO, **SOMBRA)
        d[n].root.hide("highlight_btn")
    d["generic_car_hub_text_item"].root.at("generic_menu_smenu_textitem_text/Value").set(pos=(506, 18.5), rgba=CREMA)
    d["generic_car_menu_icon_item"].root.hide("highlight_btn")


def lista_emergente(d: dict[str, Desc]) -> None:
    c = d["generic_list_menu"].root.at("generic_list_menu_container")
    c.add(sprite("wt_list", "wt_list_bg", (560, 450), (-54, 4), 1.5))
    c.at("Skull/proj_skull01").gone()
    titulo(c.at("Skull/Submenu_Title").set(pos=(-641, -381)), 260, 36)
    i = d["generic_list_menu_item"].root
    i.at("generic_list_menu_item_text").set(font=F_DLG, rgba=ORO)
    i.hide("highlight", "rule")


# ------------------------------------------------------------------------------------------------ resultados
# song_complete: el cartel con cadenas y la caja de los datos. Las estrellas las pinta wt_results.q.
def fondo_resultados(b: Node, *rest: str) -> None:
    b.at("song_summary_bg").set(texture="White", rgba=[0, 0, 0, 120])
    b.hide("song_summary_illo", "darken", *rest)




def fila_dato(x: Node, frame: str, menu: str, value: str, caption: str, pos, w: int) -> None:
    dato(x, frame, menu, value, caption, pos, w)
    m = x.at(frame).at(menu)
    m.at(value).set(font=F_TITLE, rgba=CREMA, **SOMBRA)
    m.at(caption).set(font=F_TITLE, rgba=ORO, **SOMBRA)


def resultados(d: dict[str, Desc]) -> None:
    estadisticas(d)
    r = d["song_summary_single"].root
    fondo_resultados(r.at("background"), "title_frame")
    r.hide("star")
    r.add(sprite("wt_title", "wt_plate", (1282, 154), (0, -274), 2.0))
    r.add(sprite("wt_caja", "wt_res_patch", (760, 380), (0, -8), 1.0))
    c = suelto(r.at("stat column"))
    titulo(c.at("song_title").set(just=(0, 0), pos=(640, 102), internal_just=(0, 0)), 780, 58)
    c.at("band_name").set(just=(0, 0), pos=(640, 224), dims=(560, 30), internal_just=(0, 0), font=F_DLG, rgba=ORO, **SOMBRA)
    b = puntos(c.at("points_frame"), (640, 330))
    b.at("score_main").set(font=F_TITLE, rgba=CREMA, fit_height="scale down if larger", **SOMBRA)
    b.at("inst_icon_cont").set(pos=(-250, 93))
    fila_dato(c.at("notes_hit"), "streak_frame", "streak_text", "accuracy_main", "accuracy_caption", (500, 412), 260)
    fila_dato(c.at("note_streak"), "streak_frame", "streak_text", "streak_main", "streak_caption", (780, 412), 260)
    f = r.at("frames_l")
    f.at("career_meter/frame_anim/streak_frame").set(texture="wt_res_patch")
    f.at("career_meter/frame_anim/career_star_amount").set(font=F_DLG, rgba=CREMA)
    f.at("career_meter/frame_anim/career_character_name").set(font=F_DLG, rgba=ORO)
    f.at("challenges").set(pos=(100, 130))
    q = f.at("challenges/challenge_frame/frame_texture_qp").set(texture="wt_res_patch", dims=(560, 180))
    q.at("gamertag_label").set(font=F_DLG, rgba=ORO, pos=(280, 34))
    q.at("you_rock_label").set(font=F_DLG, rgba=CREMA)
    q.at("challenge_title").set(font=F_DLG, rgba=ORO, pos=(280, 34))
    for n, y in (("top", 14), ("mid", 14), ("bot", 24)):
        f.at(f"challenges/challenge_frame/quickplay_bonus_badge_menu_{n}").set(scale=(1.5, 1.5), pos=(0, y))
    f.at("challenges/challenge_frame/you_rock_power_challenge").set(font=F_DLG, rgba=CREMA)
    f.at("GHTracks/GHTracks_frame").set(texture="wt_res_patch")
    f.at("GHTracks/GHTracks_description").set(font=F_DLG, rgba=CREMA)
    sigue(r)

    d["song_summary_multi"].mute("center_column_pos", "right_column_pos")
    r = d["song_summary_multi"].root
    fondo_resultados(r.at("background"))
    t = r.at("background/title_frame").set(texture="wt_plate", flip_v=False, dims=(1282, 154), scale=(1, 1), pos=(0, -274))
    t.hide("title_coin", "titlebar_r")
    titulo(t.at("song_title").set(just=(0, 0), pos=(641, 93), scale=(1, 1), internal_just=(0, 0)), 780, 58)
    t.at("band_name").set(just=(0, 0), pos=(381, 220), dims=(480, 30), internal_just=(0, 0), font=F_DLG, rgba=ORO, **SOMBRA)
    r.hide("star")
    r.add(sprite("wt_caja", "wt_res_patch", (640, 360), (-260, -16), 1.0))
    c = suelto(r.at("center column"))
    puntos(c.at("points_frame"), (380, 312)).at("score_main").set(font=F_TITLE, rgba=CREMA, fit_height="scale down if larger",
                                                                  **SOMBRA)
    for n, fr in (("band_streak", "SCORE_STREAK"), ("band_multiplier", "notes_hit")):
        x = c.at(n)
        x.at("song_summary_mainstats_bg").hide("HIGHEST_caption")
        v = "streak" if n == "band_streak" else "accuracy"
        fila_dato(x, "song_summary_mainstats_bg", fr, v + "_main", v + "_caption", (262 if v == "streak" else 498, 392), 212)
    k = r.at("right column").set(pos=(1010, 150), scale=(0.8, 0.8))
    k.at("song_summary_heading_bg").set(texture="wt_res_head", dims=(500, 70))
    k.at("song_summary_heading_bg/stat title").set(font=F_TITLE, rgba=CREMA, pos=(0, 4))
    for i in (1, 2, 3, 4):
        x = k.at(f"player_stat_list/p{i}")
        x.at("song_summary_playerheading_bg/player_title_bar").at(f"p{i}_name").set(font=F_TITLE)
        x.at(f"song_summary_playerStats_BG_{i}").set(texture="wt_res_patch", dims=(460, 140))
    q = r.at("qp_band_award_menu")
    q.at("frame_bot").set(texture="wt_res_patch", dims=(620, 200))
    for n in ("gamertag_label", "challenge_title"):
        q.at(n).set(font=F_DLG, rgba=ORO)
    q.at("you_rock_label").set(font=F_DLG, rgba=CREMA)
    q.set(pos=(860, 364))
    m = r.at("award_and_career_frame/career_meter/transform_meter")
    m.at("song_summary_mainstats_bg").set(texture="wt_res_patch")
    m.at("character_name").set(font=F_DLG, rgba=ORO)
    m.at("career_star_amount").set(font=F_DLG, rgba=CREMA)
    r.at("GHTracks/GHTracks_frame").set(texture="wt_res_patch")
    r.at("GHTracks/GHTracks_description").set(font=F_DLG, rgba=CREMA)
    sigue(r)


def sigue(r: Node) -> None:
    siguiente(r)
    r.at("next_song_cont/next_song_text_1").set(rgba=CREMA)
    r.at("next_song_cont/next_song_text_2").set(rgba=ORO)


def marcadores(r: Node, row: Node) -> None:
    r.at("background").set(texture="White", rgba=[0, 0, 0, 160])
    r.at("backgrounds").gone()
    r.hide("scroll/dialog_bord_scroll")
    r.add(sprite("wt_pizarra", "wt_dialog_bg", (1130, 760), (0, 0), 1.5))
    r.at("data_container/headline").set(font=F_TITLE, rgba=CREMA)
    r.at("data_container/gamertag").set(font=F_TITLE, rgba=ORO)
    row.at("column_L").set(font=F_DLG, rgba=ORO)
    row.at("column_R").set(font=F_DLG, rgba=CREMA)


def estadisticas(d: dict[str, Desc]) -> None:
    """La tabla de WoR sobre el pergamino de song_summary_details, dentro de su marco de metal."""
    r = d["song_summary_details_gh5"].root
    r.at("paper_bg").set(texture="White", rgba=[0, 0, 0, 160])
    r.hide("frame_big", "final_scroll_bkgd_wgt", "stats_darken")
    r.add(sprite("wt_paper", "wt_det_paper", (1550, 560), (0, 60), 1.2))
    r.add(sprite("wt_marco", "wt_det_frame", (1580, 710), (0, 54), 1.6))
    r.add(sprite("wt_title", "wt_plate", (1282, 154), (0, -284), 2.0))
    titulo(r.at("band_header_container/title/title").set(pos=(-104, -377)), 552, 52)
    r.at("song_title").set(font=F_DLG, rgba=ORO, **SOMBRA)
    for k in r.at("rows_and_columns").kids():
        k.set(rgba=[40, 25, 10, 140])
    textos(r.at("yellow_sub_title"), ORO)
    for k in r.at("gamer_tag_window/gamer_tag_container").kids():
        for x in k.kids():
            if base(x.id).startswith("gamer_tag_frame"):
                x.set(rgba=[190, 170, 130, 255])
    textos(d["song_summary_details_list_entry_gh5"].root, [20, 20, 20, 235], F_TITLE)
    e = d["song_summary_details_song_header_gh5"].root
    textos(e.at("stuff"), NEGRO, F_TITLE)
    for k in e.at("stuff").kids():
        k.set(fit_width="scale each line if larger")
    textos(e.at("header_stats_window"), NEGRO, F_TITLE)
    marcadores(d["player_records"].root, d["player_records_row"].root)


# ------------------------------------------------------------------------------------------------ medidores
# propiedades de las plantillas de World Tour que aqui no hay o no se usan
NO_USA = {"band_meter": ["multiplier_text"], "Setlist_B_info_desc": ["setlist_info_title_artist_wrap_alpha"],
          "player_mult_1g": ["glow0_scale", "glow0_texture", "glow1_scale", "glow1_texture", "glow2_scale", "glow2_texture",
                             "note_streak_text"]}


def hud_desc(name: str, d: Desc, todas: dict[str, Desc]) -> None:
    r = d.root
    if name.startswith("player_mult"):
        # no trae texto para los multiplicadores sin dibujo (x5, x10, x12...): una copia del numero de la racha
        n = copy.deepcopy(todas["solo_play_rock_meter"].root.at("streak/streak_number"))
        r.add(n.set(local_id="note_streak", hiddenlocal=False, alpha=1.0, dims=(90, 44), pos=(98, 12), just=(-1, -1),
                    pos_anchor=(-1, -1), scale=(0.8, 0.8), z_priority=6.5, font="fontgrid_text_a6",
                    rgba=[235, 235, 235, 255]))
        d.prop("note_streak_text", "note_streak", "text", "string_wchar")
    elif name == "band_meter":
        d.prop("wt_streak_alpha", "score_container/streak", "alpha", "float")
        # en WoR el medidor va mas a la izquierda que en el juego (hud.banda): la caja se queda en su sitio
        x, y = r.at("score_container").p.get(qbkey("pos"))
        r.at("score_container").set(pos=(x + 110, y))
        r.at("score_container/star_meter_container").hide("fire", "band_hud_silver_star_frame", "band_hud_silver_star_overlay")
    else:
        d.prop("wt_streak_alpha", "streak", "alpha", "float")
        r.hide("star_meter_container/fire")


# ------------------------------------------------------------------------------------------------ imagenes y piezas
FRONT = "ZONES/z_frontend.pak.xen"
RAYOS = {"wt_bg_a": (SHARED, "main_menu_BG_1"), "wt_bg_b": (SHARED, "main_menu_bg_2")}
MENU = RAYOS | {"wt_wings": (SHARED, "Wings_bg"), "wt_front_a": (SHARED, "Frontend_menu_bg_1"),
                "wt_front_b": (SHARED, "Frontend_menu_bg_2"), "wt_logo": (SHARED, "GH_Spirit_Logo"),
                "wt_front_objects": (SHARED, "career_menu_objects"), "wt_main_objects": (FRONT, "Object_bg"),
                "wt_star": (SHARED, "Highlight_star")}
PIZARRA = {"wt_dialog_bg": (SHARED, "dialog_bg")}
# el cartel de los resultados y la tabla de las estadisticas: en tres pantallas, y en sus paks de WoR no caben
TABLA = PIZARRA | {"wt_plate": ("PAK/song_breakdown.pak.xen", "paper_top"),
                   "wt_det_paper": ("PAK/song_summary_details.pak.xen", "detailed_stats_bkgd_2"),
                   "wt_det_frame": ("PAK/song_summary_details.pak.xen", "detailed_stats_bkgd")}
METAL = PIZARRA | {"wt_generic_bg": (SHARED, "generic_bg"), "wt_list_bg": (SHARED, "list_bg")}


def _imgs(t, imgs: dict[str, tuple[str, str]]) -> None:
    for nuevo, (pak, nombre) in imgs.items():
        t.recurso(t.juego.img(nombre, pak), nuevo)


def escenario(t) -> None:
    """El menu es plano: solo hacen falta sus imagenes. El escenario es el de la sala de banda."""
    _imgs(t, MENU)
    t.archivos["qb/uidesc_menurow_plano.qb.xen"] = fila_suelta(t)
    j, c = t.juego, t.juego.f["escenario"]
    rel = f"ZONES/{c['zona']}.pak.xen"
    if not j.existe(rel):
        raise Falta(f"escenario {c['zona']}")
    if t.zonas:
        piezas.zona_convertida(t, j, dechnk((j.root / rel).read_bytes()))


def entrada(t) -> None:
    _imgs(t, {k: MENU[k] for k in ("wt_bg_a", "wt_bg_b", "wt_logo")})


def dialogos(t) -> None:
    piezas._compartidas(t, RAYOS | PIZARRA | {"wt_wings": MENU["wt_wings"], "wt_star": MENU["wt_star"],
                                              "wt_dialog_objl": (SHARED, "Object_Left"),
                                              "wt_dialog_objr": (SHARED, "Object_Right")},
                        ["dialog_box_bkgd", "dialog_box_standard", "dialog_box_universal", "dialog_box_universal_item_sm",
                         "dialog_box_universal_item_lg", "menurow_txt_desc"])


def pieza_pausa(t) -> None:
    piezas._compartidas(t, PIZARRA | {"wt_pause_ticket": (SHARED, "pause_menu_Ticket"),
                                      "wt_plate": TABLA["wt_plate"]}, ["pause_menu"])


def canciones_de_wor(wor) -> list[str]:
    """Claves de las canciones del disco de Warriors of Rock."""
    k = qbkey("gh6_songlist_props")
    for _t, _k, d in anim_origen.archivos_pak(wor / "pak" / "qb.pak.xen"):
        if k.to_bytes(4, "big") in d and (it := QbFile(d).find(k)) is not None and hasattr(it.value, "members"):
            return [f"#0x{m.name:08x}" for m in it.value.members]
    raise RuntimeError("no encuentro la lista de canciones de Warriors of Rock")


def pieza_lista(t) -> None:
    piezas._pantalla("pak/songlist.pak.xen", recursos=PIZARRA | {
        "wt_stone_bg": (SHARED, "stone_regular_bg"), "wt_plate_title": (SHARED, "Career_title_bg")})(t)
    ic = t.juego.f["iconos"]
    juegos = {n: i for n, i in ic.items() if n not in ("de_smash_hits", "de_wor", "por_juego")}
    # su lista dice de que juego es cada cancion (ghver, mismo orden que en su ui_setlist)
    de = {n: [] for n in ("icon_allgh_1", "icon_allgh_2", "icon_allgh_80", "icon_allgh_3", "icon_allgh_a")}
    for nombre, c in lista_juego.canciones(t.juego.root).items():
        if c.get("ghver"):
            de[list(de)[c["ghver"] - 1]] += [nombre, "ghsh_" + nombre]      # las de WoR y las importadas
    ic["de_smash_hits"] = "\n    ".join(
        f"if ArrayContains array = [ {' '.join(x)} ] contains = <song>\n        return icon = {i}\n    endif"
        for i, x in de.items() if x)
    ic["de_wor"] = " ".join(canciones_de_wor(t.wor))
    por = {}
    for n, i in juegos.items():
        por.setdefault(i, []).append(qskey("\\L" + n))
    ic["por_juego"] = "\n    ".join(f"if (<album> = qs(0x{k:08x}))\n        return icon = {i}\n    endif"
                                    for i, ks in por.items() for k in ks)


PIEZAS = {
    "escenario": escenario, "entrada": entrada, "dialogos": dialogos, "pausa": pieza_pausa,
    "creador": piezas._pantalla("pak/cas_ui.pak.xen", recursos=METAL),
    "sala": piezas._pantalla("pak/band_lobby.pak.xen", recursos=METAL | {"wt_list_arrow": (SHARED, "list_arrow")}),
    "lista": pieza_lista,
    "fallo": piezas._pantalla("pak/fail_song.pak.xen", recursos=PIZARRA | {"wt_wings": MENU["wt_wings"]}),
    "resultados": piezas._pantalla("pak/song_breakdown.pak.xen", recursos=TABLA),
    "estadisticas": piezas._pantalla("pak/song_summary_details.pak.xen", recursos=TABLA),
}

SHARED_DESCS = {"dialog_box_bkgd": dlg_fondo, "dialog_box_standard": dlg_aviso, "dialog_box_universal": dlg_ayuda,
                "dialog_box_universal_item_sm": dlg_ayuda_fila, "dialog_box_universal_item_lg": dlg_ayuda_fila,
                "menurow_txt_desc": menu_fila, "pause_menu": pausa}

# pak de WoR -> (pak del juego, plantillas, funcion, imagenes del juego, imagenes de WoR que sobran)
SCREENS = {
    "pak/cas_ui.pak.xen": ("PAK/cas_ui.pak.xen", ["character_selection", "character_selection_item", "generic_menu",
                                                  "generic_car_menu_text_item", "generic_car_hub_text_item",
                                                  "generic_car_menu_icon_item", "generic_list_menu", "generic_list_menu_item"],
                           creador, [], ["mainmenu_bg_frames"]),
    "pak/band_lobby.pak.xen": ("PAK/band_mode.pak.xen", ["band_lobby", "band_lobby_viewport", "character_selection",
                                                         "character_selection_item"] + MARCADORES, sala,
                               ["Menu_Player_bg", "leader_indicator", "band_selec_bg"],
                               ["bandlobby_bg", "paper_bg_sm", "bandlobby_bord_career"]),
    "pak/songlist.pak.xen": ("PAK/setlist.pak.xen", ["songlist", "songlist_header_desc", "songlist_item", "songlist_options"]
                             + MARCADORES, lista,
                             ["stone_regular_bg_2", "stone_regular_bg_3", "stone_regular_bg_4", "highlight_Setlist",
                              "setlist_B_scrollbar", "setlist_B_scrollthumb", "setlist_B_list_divider_R", "song_complete_star",
                              "setlist_popup_sm_frame", "icon_ALLGH_1", "icon_ALLGH_2", "icon_ALLGH_3", "icon_ALLGH_80",
                              "icon_ALLGH_A"],
                             ["songlist_bg_illo", "songlist_list_bg", "songlist_frame_t", "songlist_frame_l",
                              "songlist_frame_r", "songlist_frame_info", "songlist_frame_rb2", "songlist_frame_tally_body",
                              "songlist_frame_tally_cap", "songlist_heading", "songlist_menu_bg",
                              "songlist_meter_difficulty_full"]),
    "pak/fail_song.pak.xen": ("PAK/fail_song.pak.xen", ["dialog_box_alternate"], dlg_fallo, [], ["dialog_fail_illo"]),
    "pak/song_breakdown.pak.xen": ("PAK/song_breakdown.pak.xen", ["song_summary_single", "song_summary_multi"] + DETALLES
                                   + MARCADORES, resultados,
                                   {"wt_res_patch": "player_patch", "wt_res_star": "song_complete_star",
                                    "wt_res_head": "form_songcomplete_header"},
                                   ["songsummary_illo", "songsummary_bord_titlebar", "songsummary_bord_titlebar2"]),
    "pak/song_summary_details.pak.xen": ("PAK/song_summary_details.pak.xen", DETALLES + MARCADORES, estadisticas, [],
                                         ["bigframe_bord", "bandlobby_bg"]),
}
WT_DESCS = {"pak/songlist.pak.xen": ["Setlist_B_info_desc", "Setlist_B_stars"]}
HALF = set()
