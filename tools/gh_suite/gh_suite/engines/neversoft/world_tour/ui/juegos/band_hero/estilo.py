"""Aspecto de Band Hero. Comparte motor con Guitar Hero 5 y Warriors of Rock: sus plantillas van enteras,
completadas con lo que tocan los scripts de WoR (fusion.py).

Ademas de adaptar las rutas propias de Band Hero, BandHeroFusion limpia automaticamente en todas las plantillas:
  1) los sprites de ui_visualizer piden la textura viva de WoR, que wt_ui.q enciende con los dibujos de Band Hero,
  2) corrige bkgd_darken (en Band Hero es mascara blanca; sin tinte oscuro lava las tarjetas en blanco),
  3) cambia fontgrid_title_a1 por bh_title_a1 (la fuente punteada original de Band Hero en el pak comun),
  4) remapea claves qs exclusivas de Band Hero a sus equivalentes de WoR para que no salgan #xxxxxxxx,
  5) pone el valor de los colores que se piden por nombre y WoR no tiene o tiene distintos (GH51_*, p1_md...).

Las animaciones (destellos, burbujas, barridos) y los dibujos del visualizador son los del juego, ya compilados
(ANIMACIONES, VISUALES): originales.py los copia a qb/bh_anim.qb.xen.
"""
import re

import carga
import descs
from descs import Desc, Node, sprite
import originales
from fusion import ALIASES, NAME, PATH, QB, TEXTURE, Crece, Fusion, alias, lista as anotadas, nodo, pasa, paks_con, pon, quita, recorre
from juego import FNT, IMG, SHARED
from qb_io import QbArray, QbFile, QbStruct
from wor_pak import PakEntry, dechnk, read_pak
from wt_chart import qbkey

SCRIPTS = ("wt_loading",)       # de los wt_*.q comunes, solo este: los demas son para las plantillas de World Tour

# Paleta de Band Hero (magenta/rosa, morado oscuro, lavanda y dorado brillante)
ROSA = [245, 70, 155, 255]
ORO = [255, 215, 90, 255]
LILA = [225, 215, 255, 255]
LILA_OSC = [127, 114, 196, 255]
LUZ = [255, 195, 235, 255]
LUZ_SUAVE = [190, 110, 195, 255]
PANEL = [36, 14, 62, 220]
PANEL_BAR = [195, 50, 130, 190]

POMO = qbkey("Scroll_Thumb_texture")
FONT_TITLE_WOR = qbkey("fontgrid_title_a1")
FONT_TITLE_BH = qbkey("bh_title_a1")
VIS_TEX = {
    qbkey("c:/gh6_burn/data/ui_images/shared/ui_visualizer.img.xen"),
    qbkey("ui_visualizer"),
}
DARK_TEX = {
    qbkey("c:/gh6_burn/data/ui_images/shared/bkgd_darken.img.xen"),
    qbkey("bh_bkgd_darken"),
}

COLORES = {qbkey(x) for x in ("rgba", "shadow_rgba", "font_rgba", "color")}

# Claves qs frecuentes de Band Hero que no existen en WoR -> clave equivalente de WoR (en los 5 idiomas)
QS_FALLBACK = {
    0x11C64716: 0xAE6CF896,  # SONGLIST -> SONG LIBRARY
    0x9E6B95F3: 0x00A93373,  # SORT: -> SORT
    0x87251A1F: 0xA1AE7E56,  # LEADERBOARD -> LEADERBOARDS
    0x0971106F: 0x8BECB85A,  # UNLOCKED! -> UNLOCKED
    0x93F14DDD: 0xAA163738,  # ATTENTION -> WARNING
    0x15AD514F: 0x27B7DFE5,  # FREE -> Free
}


def barra(n: Node, fuego: str, luz: list = LUZ) -> None:
    """La barra de la fila elegida: luz rosa/lila de Band Hero en vez del fuego de WoR."""
    n.set(texture="light_bar", rgba=luz)
    quita(n.at(fuego))


def al_fondo(n: Node, z: float) -> Node:
    """Coloca un contenedor importado por debajo de los textos de la pantalla."""
    n.set(z_priority=z)
    for k in n.kids():
        al_fondo(k, z)
    return n


def muestra(n: Node) -> Node:
    """Desoculta un nodo y todos sus descendientes."""
    for x in recorre(n):
        x.set(hiddenlocal=False)
    return n


# ------------------------------------------------------------------------------------------------ comunes
def fila(d: Desc, f: Fusion) -> None:
    barra(d.root.at("menurow_txt_desc_hmenu/menurow_txt_item/menurow_highlight_bar"), "menurow_firebar")
    d.prop("menurow_txt_item_char_spacing", "menurow_txt_desc_hmenu/menurow_txt_item", "font_spacing", "int")


def marco(d: Desc, f: Fusion) -> None:
    """dialog_box_bkgd: la barra degradada morado-magenta de Band Hero con caja translucida limpia."""
    c = d.root.at("body_cont")
    for k in c.kids():
        quita(k)
    g = f.de("dialog_box_standard", SHARED).root
    fr = pasa(c, g.at("dialog_frame_container/frame"), z_priority=1.0)
    quita(fr.at("generic_rounded_box_desc"))
    fr.add(sprite("bh_dialog_glass", "White", (680, 260), (0, -90), 1.5).set(rgba=[26, 8, 50, 200], just=(0, 0), pos_anchor=(0, 0)))


def aviso(d: Desc, w: Desc) -> None:
    quita(d.root.at("Type/highlight_btn"))          # en WoR la luz va en cada fila
    # Quita las 4 esquinas negras sueltas de generic_rounded_box_desc y pone un panel morado limpio detras del texto
    fr = d.root.at("dialog_frame_container/frame")
    quita(fr.at("generic_rounded_box_desc"))
    fr.add(sprite("bh_alert_glass", "White", (680, 225), (0, -75), 472.0).set(rgba=[24, 8, 48, 195], just=(0, 0), pos_anchor=(0, 0)))
    # Band Hero ya trae error_indicator (ruedas magenta); solo anadimos instrument_spinner de WoR
    pasa(d.root, w.root.at("instrument_spinner"))


def titulo_aviso(n: Node) -> None:
    n.set(rgba=[255, 235, 250, 255])


def ayuda(d: Desc, f: Fusion) -> None:
    titulo_aviso(d.root.at("layout_container/dlog_body_cont/dlog_heading_text_cont/dlog_heading"))


def fallo(d: Desc, w: Desc) -> None:
    d.root.at("dlog_vmenu_container").set(pos=(0, 138), scale=(0.9, 0.9))   # WoR tiene una opcion mas
    fr = d.root.at("dialog_bkgd_image/dialog_frame_container/frame")
    quita(fr.at("generic_rounded_box_desc"))
    fr.add(sprite("bh_fail_glass", "White", (680, 240), (0, -55), 472.0).set(rgba=[24, 8, 48, 195], just=(0, 0), pos_anchor=(0, 0)))
    c = d.root.at("dlog_fail_song_info_container")
    s = pasa(c, w.root.at("dlog_body_cont/dlog_fail_song_info_container/dlog_fail_song_info_stars_cont"))
    quita(s.kids()[-1])                             # el dibujo de WoR
    pasa(d.root, w.root.at("dlog_body_cont/net_host_wait_text"))


# ------------------------------------------------------------------------------------------------ menu principal
def menu(d: Desc, w: Desc) -> None:
    """Tal cual: fondo negro, barra de luz que corre, visualizador a la izquierda y la lista a la derecha."""
    quita(d.root.at("background/generic_background"))       # subplantilla: su negro va como un sprite
    d.root.at("background").add(sprite("bh_negro", "White", (1280, 720), (0, 0), 0.0).set(
        rgba=[0, 0, 0, 255], just=(0, 0), pos_anchor=(0, 0)))
    d.root.at("background/grad_bar_reflection_bg").set(z_priority=1.0)


# ------------------------------------------------------------------------------------------------ pausa
def pausa(d: Desc, w: Desc) -> None:
    r = d.root
    b = pasa(r, w.root.at("pause_menu_bg_cont"), z_priority=600.0)
    quita(b, "pause_menu_title", "pause_menu_song_name", "pause_menu_playlist_cont", "menu_arrows")
    b.at("pause_menu_barrel_cont").set(just=(0, -1), pos_anchor=(0, 0), pos=(101, -150), z_priority=616.0)
    b.at("artist_info").set(pos=(-3000, 0))
    for n in ("pause_menu_challenges_cont", "power_bg", "career_single_power_menu", "career_boss_battle_powers_menu",
              "challenge_bg_2", "excessive_pause", "competitive_text_cont", "menu_header_deco", "power_challenge_bg"):
        pasa(r, w.root.at(n))
    for c in (b.at("challenge_bg_1"), r.at("power_bg"), r.at("challenge_bg_2"), r.at("power_challenge_bg")):
        p = c.at("bg_box_pieces")
        for k in p.kids():
            quita(k)
        p.add(sprite("wt_panel", "White", (500, 310), (196, 150), 602.0).set(rgba=PANEL))
        p.add(sprite("wt_panel_top", "light_bar", (560, 60), (196, 0), 603.0).set(rgba=PANEL_BAR))
    for k in r.at("menu_header_deco").kids():
        quita(k)


# ------------------------------------------------------------------------------------------------ lista de canciones
def lista(d: Desc, w: Desc) -> None:
    r = d.root
    quita(r, "songlist_window", "songlist_hilight_bar_cont", "songlist_cont/songlist_scrollbar_cont")
    # En Band Hero songlist_cont esta en (0, 0) 1280x720 (no en (133, 72) como en GH5): coordenadas exactas sobre la caja morada
    pasa(r, w.root.at("songlist_smenu"), pos=(132, 200), dims=(488, 430), z_priority=25.0).at("songlist_vmenu").set(
        dims=(488, 430), spacing_between=6)
    pasa(r, w.root.at("generic_scrollbar_wgt"), pos=(114, 412), scale=(1, 0.78), z_priority=26.0)
    c = pasa(r.at("songlist_cont"), w.root.at("songlist_cont/songlist_sticky_header"), pos=(128, 160), z_priority=30.0)
    pon(c.p, qbkey("songlist_header_sprite_rgba"), QbArray("int", [52, 22, 92, 240]))
    for m in c.p.members:       # WoR pone el texto en GH6_gold (clave de su paleta): blanco, como el resto de Band Hero
        if m.name == qbkey("songlist_header_text_rgba"):
            m.kind, m.value = "array", QbArray("int", [255, 255, 255, 255])
    pasa(r, w.root.at("songlist_ff_dimmer"))


def lista_fila(d: Desc, w: Desc) -> None:
    b = pasa(d.root, w.root.at("songlist_item_highlight_bar"))
    barra(b, "songlist_item_firebar", LUZ_SUAVE)    # brillo suave para que el titulo siga legible
    b.set(dims=(488, 74))
    pasa(d.root, w.root.at("songlist_source_icon"))


def lista_cabecera(d: Desc, f: Fusion) -> None:
    r = d.root
    morado = f.paleta.get(qbkey("GH51_purple_dk"), [52, 22, 92, 255])
    r.at("songlist_header_sprite").set(texture="White", rgba=list(morado[:3]) + [235], dims=(488, 30), z_priority=30.0)
    r.at("songlist_header_text").set(rgba=[255, 255, 255, 255], z_priority=31.0)


def barra_wor(d: Desc, f: Fusion) -> None:
    """La barra de desplazamiento de WoR (sus scripts la necesitan) con las piezas de la de Band Hero: pista fina azul
    y su boton, sin los remates de bronce."""
    r = d.root
    azul = f.paleta.get(qbkey("gh51_blue_lt"), [153, 230, 255, 255])
    r.at("scroll_mask/scrollbar_track").set(texture=f.prefijo + "scrollbar", dims=(32, 512), rgba=list(azul))
    for n in ("scroll_ends_height/scrollbar_top", "scroll_ends_height/scrollbar_bottom"):
        r.at(n).set(alpha=0.0)
    r.at("scroll_ends_height/thumb_container/THUMB_OFFSET/Scroll_Thumb").set(texture=f.prefijo + "scrollbar_thumb")


def lista_opciones(d: Desc, f: Fusion) -> None:
    """Ventana de opciones de la cancion (solo existe en WoR): caja oscura opaca con la franja morada y el titulo en
    blanco de Band Hero, su barra a la derecha. Fuera el marco degradado escalado y la varilla de bronce de WoR."""
    o = d.root.at("songlist_options_main_cont")
    morado = f.paleta.get(qbkey("GH51_purple_dk"), [52, 22, 92, 255])
    o.at("songlist_options_bg").set(texture="White", rgba=[24, 8, 48, 255], dims=(490, 440), pos=(8, 40), z_priority=1.1)
    o.add(sprite("bh_opc_franja", "White", (490, 48), (8, -156), 1.2).set(rgba=list(morado[:3]) + [255], just=(0, 0),
                                                                          pos_anchor=(0, 0)))
    o.at("songlist_options_text").set(rgba=[255, 255, 255, 255], font=FONT_TITLE_BH, dims=(470, 40), pos=(8, 100),
                                      z_priority=2.0)
    o.at("songlist_options_smenu").set(pos=(46, 140), dims=(420, 360))
    b = o.at("songlist_options_scrollbar_cont").set(pos=(484, 296))
    b.at("generic_scrollbar_wgt").set(scale=(0.8, 0.7))
    for k in b.kids():
        if k.p.get(TEXTURE) is not None:
            quita(k)


# ------------------------------------------------------------------------------------------------ sala de banda
def sala(d: Desc, f: Fusion) -> None:
    g = f.de("band_lobby", "PAK/band_lobby.pak.xen").root
    r = d.root
    quita(r, "background", "paper_bg_fade")
    r.add(sprite("bh_negro", "White", (1280, 720), (0, 0), 0.05).set(rgba=[0, 0, 0, 255], just=(0, 0), pos_anchor=(0, 0)))
    # en Band Hero band_lobby_cont esta 3 puntos mas arriba; el orden de capas es el suyo, por debajo de los musicos
    pasa(r, g.at("visualizer"), z_priority=0.2)
    al_fondo(pasa(r, g.at("background"), z_priority=0.4), 0.4)
    quita(r.at("background", 1).at("generic_background"))
    b = pasa(r, g.at("bubblies"), z_priority=0.8)
    for x in anotadas(f.de("band_lobby", "PAK/band_lobby.pak.xen").s, ALIASES):
        n = nodo(g, x.get(PATH))
        if n is None or (m := next((k for k in recorre(b) if k.id == n.id), None)) is None:
            continue
        alias(d, f.nombre(x.get(NAME)), m)
    r.at("band_viewports_cont/band_viewport_vmenu").set(pos=(-118, -96))
    t = r.at("band_viewports_cont/ticker").set(pos=(-103, -24))
    # Cabecera de Band Hero: nombre de la banda arriba a la izquierda (blanco, letra de titulo) y el estado de la partida
    # a la derecha en azul claro. WoR solo pone el estado, en dorado, dentro del ticker.
    # la de WoR (vacia) se llama igual: otro nombre para que la ruta lleve a la de Band Hero. No se quita: alias y
    # propiedades van por indice de hijo y se desplazarian todas (la sala se quedaba vacia)
    r.at("page_head_container").set(local_id="wor_page_head_container")
    cab = pasa(r, g.at("page_head_container"), z_priority=5.0)
    cab.at("band_name").set(rgba=[255, 255, 255, 255], alpha=0.0)      # el nombre de la banda no: solo el modo de juego
    props = d.s.get(qbkey("props")).values
    props[:] = [x for x in props if x.get(qbkey("name")) not in (qbkey("game_state_text"), qbkey("band_name_text"))]
    d.prop("game_state_text", "page_head_container/game_state", "text", "string_wchar")
    d.prop("band_name_text", "page_head_container/band_name", "text", "string_wchar")
    for k in t.kids():
        if k.id != t.at("ticker_content").id:
            quita(k)


def columna(d: Desc, f: Fusion) -> None:
    v = d.root
    # La mascara darken de WoR cruzaba las caras (por encima de los musicos). En Band Hero la caja oscura solo tapa el hueco
    # vacio de "Unirte" (join_container/darken_box): detras del menu de un jugador no hay nada
    quita(v, "frame/darken")
    # Degradado negro de abajo arriba detras del menu, para leer las letras sobre el musico: 12 franjas de transparente a
    # casi opaco (sin borde duro que cruce la cara)
    fr = v.at("frame")
    for k in range(12):
        a = 0.82 * ((k + 1) / 12) ** 1.4
        fr.add(sprite(f"bh_degradado_{k}", "White", (236, 19), (10, 245 + 19 * k), 9.0, anchor=(-1, -1), just=(-1, -1))
               .set(rgba=[0, 0, 0, round(255 * a)]))
    v.at("frame/lobby_frame_sm").set(texture="lobby_frame_sm", rgba=[240, 225, 255, 240])
    v.at("frame_highlight/lobby_frame_hl").set(texture="lobby_frame_sm_glow", rgba=[255, 95, 200, 255], blend="add")
    quita(v, "frame/lobby_frame_Energy01", "frame/lobby_frame_Energy02", "Player_Window_Fog_Cont",
          "player_info_cont/icon_leader/leader_glow", "player_info_cont/gamertag/slot", "player_info_cont/gamertag/color",
          "player_info_cont/gamertag/highlight")
    # Banner morado oscuro para que el gamertag blanco se lea nitido (antes era blanco sobre blanco)
    v.at("frame").add(sprite("lobby_frame_sm_banner", "lobby_frame_sm_banner", (276, 86), (0, -198), 12.4).set(
        rgba=[95, 36, 155, 235], blend="blend"))
    v.at("frame_highlight").add(
        sprite("lobby_frame_sm_banner_hl", "lobby_frame_sm_banner_glow", (276, 86), (0, -198), 12.5).set(
            rgba=[255, 100, 205, 190], blend="add"))
    i = v.at("player_info_cont/icon_instrument_cont").set(pos=(-78, 38))
    for k in i.kids():
        if k.id != i.at("instrument_icon").id:
            quita(k)
    v.at("player_info_cont/icon_leader").set(dims=(64, 64), pos=(78, 38))
    # El brillo de diamante de la corona (en Band Hero, sparkles2 dentro de cada icon_leader de la sala)
    g = f.de("band_lobby", "PAK/band_lobby.pak.xen").root
    brillo = pasa(v.at("player_info_cont/icon_leader"), next(k for k in recorre(g) if k.id == qbkey("sparkles2")))
    alias(d, "alias_diamondbling", brillo.kids()[0])
    v.at("player_info_cont/gamertag").set(pos=(0, -36))
    v.at("player_info_cont/gamertag/gamertag").set(dims=(205, 34), rgba=[255, 255, 255, 255])
    m = v.at("menu_elements_cont")
    m.at("viewport_menu_cont/viewport_menu_window/viewport_vmenu").set(scale=(0.86, 0.95))
    sb = m.at("scrollbar").set(pos=(208, 45))
    sb.at("scrollbar").set(texture=f.prefijo + "scrollbar", rgba=list(f.paleta.get(qbkey("gh51_blue_lt"), [153, 230, 255, 255])))
    sb.at("Scroll_Thumb").set(texture=f.prefijo + "scrollbar_thumb")
    v.at("menu_elements_cont/subheading").set(font="bh_title_a1", rgba=[255, 255, 255, 255])


# ------------------------------------------------------------------------------------------------ otras pantallas
def mensaje(d: Desc, w: Desc) -> None:
    for n in ("Title", "text"):
        pasa(d.root, w.root.at(n)).set(rgba=ORO)


def calibrar(d: Desc, w: Desc) -> None:
    pasa(d.root, w.root.at("calibrate_menu_cont"), pos=(-100, 60), z_priority=3.0)


def rockeros(d: Desc, w: Desc) -> None:
    quita(d.root, "character_selection_control/generic_barrel_cont")
    pasa(d.root, w.root.at("character_selection_barrel_cont"), pos=(0, -90))


def rockero(d: Desc, w: Desc) -> None:
    c = d.root.at("character_selection_item_text")
    quita(c, "character_selection_item_bio")
    pasa(c, w.root.at("character_selection_item_text/character_selection_item_window"))


def tabla(d: Desc, w: Desc) -> None:
    """La tabla de WoR dentro del marco de Band Hero."""
    r = d.root
    quita(r, "leaderboard_scroll", "leaderboard_row_headings", "leaderboard_list/leaderboard_data",
          "leaderboard_list/leaderboard_leader", "leaderboard_list/leaderboard_row_highlight")
    pasa(r.at("leaderboard_list"), w.root.at("leaderboard_list/leader_menu"), z_priority=20.0)
    for k in pasa(r, w.root.at("leaderboard_row_headings"), z_priority=20.0).kids():
        k.set(rgba=LILA)


def renglon(d: Desc, w: Desc) -> None:
    pasa(d.root, w.root.at("icon_locked"))
    b = pasa(d.root, w.root.at("highlight")).at("light_bar")
    barra(b, "material")


def renglones(d: Desc, w: Desc) -> None:
    s = w.root.at("generic_list_menu_container/skull")
    n = d.root.at("generic_list_menu_container/frame")
    pasa(n, s.at("submenu_title"), rgba=LILA)
    pasa(n, s.at("generic_scrollbar_wgt"))


def practica_fila(d: Desc, w: Desc) -> None:
    d.root.at("highlight_btn").set(alpha=0.0)


# ------------------------------------------------------------------------------------------------ fin de la cancion
DETALLES, RESUMEN = "PAK/song_summary_details.pak.xen", "PAK/song_breakdown.pak.xen"


def rey(n: Node, f: Fusion) -> Node:
    """Inyecta el contenido de illo_kingwing en el mismo nodo para que las alas queden detras de los numeros."""
    n.p.members = [m for m in n.p.members if m.name != qbkey("desc")]
    n.set(Type="ContainerElement", alpha=0.55)
    pasa(n, f.de("illo_kingwing", RESUMEN).root.at("illo_kingwing_master"))
    return n


def fondo(n: Node, piedra: Node, f: Fusion, z: float) -> None:
    """Fondo de resultados de Band Hero en vez del pergamino de WoR."""
    piedra.set(texture="bkgd_stone", rgba=[255, 255, 255, 255])
    g = f.de("song_summary_single", RESUMEN).root
    pasa(n, g.at("background/song_summary_BG_overlay"), z_priority=z, pos_anchor=(0, 0), just=(0, 0))


def panel(n: Node, f: Fusion, dims: tuple, pos: tuple, z: float, hueco: tuple = (70, 60)) -> None:
    """Marco de las estadisticas, con fondo morado oscuro para que se lean bien las letras."""
    n.add(sprite("bh_panel_negro", "White", (dims[0] - hueco[0], dims[1] - hueco[1]), pos, z).set(rgba=PANEL))
    pasa(n, f.de("song_summary_details_gh5", DETALLES).root.at("detail_stats_bkgd"), dims=dims, pos=pos, z_priority=z + 0.1)


def claro(n: Node, *rutas: str, rgba: list = LILA) -> None:
    for r in rutas:
        n.at(r).set(rgba=rgba)


def raya(n: Node) -> None:
    n.set(texture="border_line", rgba=LILA_OSC)


def estrellas(d: Desc, f: Fusion) -> None:
    r = d.root
    b = r.at("background")
    quita(b, "title_frame", "darken", "song_summary_illo")
    fondo(b, b.at("song_summary_BG"), f, 0.0)
    pasa(b, rey(Desc(f.j.plantilla("song_summary_single", RESUMEN).data).root.at("background/illo_kingwing"), f),
         pos=(85, 340), scale=(0.7, 0.7), z_priority=0.2)
    c = r.at("stats_container")
    quita(c, "stats_bg", "stats_bg_anim")
    panel(c, f, (930, 620), (116, 12), 1.5)
    claro(r, "song_title", rgba=[255, 255, 255, 255])
    claro(r, "band_name", rgba=ORO)
    r.at("band_name").set(pos=(1090, 160))
    for k in c.at("challenge_stats_cont").kids() + c.at("power_challenge_stats_cont").kids():
        if k.id == qbkey("rule"):
            raya(k)
    claro(c, "challenge_stats_cont/stats_menu/song_stars_strip/song_stars_text",
          "power_challenge_stats_cont/stats_menu/power_score_strip/power_score_text",
          "power_challenge_stats_cont/stats_menu/previous_best_strip/previous_best_text")
    c.add(sprite("bh_nuevas", "song_summary_mainStats_BG", (820, 62), (116, 131), 1.8).set(rgba=PANEL_BAR))
    e = c.at("stars_earned_strip")
    claro(e, "stars_earned_text", "star_container/stars_earned_hmenu/stars_earned_text", rgba=ORO)
    h = c.at("total_stars_vmenu/total_stars_hmenu")
    h.at("total_stars_star").set(texture="song_summary_score_star2", rgba=[255, 220, 250, 255])
    claro(h, "total_stars_star/total_stars_text", rgba=[255, 255, 255, 255])
    quita(h, "large_star")


def prueba(d: Desc, f: Fusion) -> None:
    claro(d.root, "challenge_name")


def rango(d: Desc, f: Fusion) -> None:
    k = d.root.kids()
    d.root.set(texture="song_summary_score_BG", rgba=ROSA)
    k[0].set(rgba=[0, 0, 0, 0])
    k[0].at("gamerpic").set(dims=(58, 58), pos=(0, -27))
    k[0].at("black").set(dims=(58, 58), pos=(0, -27))
    k[0].at("rank").set(pos=(1, 17))
    claro(k[0], "rank", rgba=ORO)
    claro(d.root, "rank_meter_caption")


def premios(d: Desc, f: Fusion) -> None:
    r = d.root
    piedra = next(k for k in r.kids() if k.id == 0x6377FFEF)
    piedra.set(dims=(1290, 730), scale=(1.0, 1.0), pos=(-8, 0))
    fondo(r, piedra, f, 1.1)
    quita(r, "bG")
    panel(r, f, (1120, 660), (-8, -18), 1.2)
    for n, dims, pos in (("bh_col", (96, 384), (-428, 15)), ("bh_arr", (883, 122), (82, -139)), ("bh_tabla", (883, 280), (82, 110))):
        r.add(sprite(n, "White", dims, pos, 1.6).set(rgba=[18, 6, 34, 145]))
    r.add(sprite("bh_cab", "song_summary_mainStats_BG", (883, 36), (82, -53), 1.7).set(rgba=PANEL_BAR))
    t = r.at("title_cont")
    claro(t, "Title", rgba=[255, 255, 255, 255])
    w = t.at("awards_complete_widget")
    claro(w, "awards_complete_number_text", "best_number", "bestrun_text", "Challenges_text", rgba=ORO)
    claro(t, "challenge_title_text", "threshold_frames/gold_threshold_value", "threshold_frames/silver_threshold_value",
          "threshold_frames/diamond_threshold_value")
    for k in r.at("headers/default_headers").kids():
        k.set(rgba=ORO)
    for k in r.at("power_challenge_ill").kids()[0].kids():
        quita(k)
    p = r.at("play_challenge_prompt").set(rgba=[255, 255, 255, 255])
    for k in p.at("bg_message_container").kids():
        k.set(texture="White", rgba=[36, 14, 62, 240], scale=(0.8, 0.35))


def premios_fila(d: Desc, f: Fusion) -> None:
    m = d.root.at("stats_vmenu")
    raya(m.kids()[-1])
    r = m.at("stats_hmenu/rank")
    r.at("rank_container").set(rgba=[0, 0, 0, 0])
    claro(r, "rank_number", rgba=ORO)
    barra(d.root.at("reg_highglight"), "light_bar", LUZ_SUAVE)


def premios_cabecera(d: Desc, f: Fusion) -> None:
    for k in d.root.at("headers").kids()[:4]:
        k.set(rgba=ORO)


def premios_icono(d: Desc, f: Fusion) -> None:
    k = next(x for x in d.root.kids() if x.id == 0x9EF30749)
    k.set(texture="White", dims=(62, 62), rgba=[18, 6, 34, 110])
    quita(k.kids()[0])


def marcador(d: Desc, f: Fusion) -> None:
    r = d.root
    fondo(r, next(k for k in r.kids() if k.id == 0x6377FFEF), f, 0.0)
    m = r.at("dialog_frame")
    for k in m.kids():
        if k.id == 0xC2E5F254:
            quita(k)
        elif k.id == qbkey("rule"):
            raya(k)
    quita(m, "title_FX")
    panel(r, f, (1130, 660), (640, 355), 290.0)
    claro(r, "unlockable_tracker_title", rgba=[255, 255, 255, 255])


def marcador_fila(d: Desc, f: Fusion) -> None:
    raya(d.root.at("rule"))
    claro(d.root, "type", "steps")
    claro(d.root, "percentage", rgba=ORO)


def poderes(d: Desc, f: Fusion) -> None:
    r = d.root
    fondo(r, r.kids()[0], f, 1.1)
    r.kids()[0].set(z_priority=0.9)
    quita(r, "frame_big", "illo", "character_fx", "power_description_cont/box")
    panel(r, f, (1150, 670), (0, -4), 1.3)
    pasa(r, rey(Desc(f.j.plantilla("song_summary_single", RESUMEN).data).root.at("background/illo_kingwing"), f),
         pos=(180, 330), scale=(0.5, 0.5), z_priority=2.0)
    r.at("Title").set(rgba=[255, 255, 255, 255], alpha=1.0)
    for k in r.at("lines").kids():
        raya(k.set(dims=(680, 16)))
    claro(r, "power_description_cont/power_description")
    claro(r, "remaining", rgba=ORO)


def redes(d: Desc, f: Fusion) -> None:
    m = d.root.at("pause_menu_bg_cont/dialog_frame")
    for k in m.kids():
        quita(k)
    fr = al_fondo(pasa(d.root, f.de("dialog_box_standard", SHARED).root.at("dialog_frame_container/frame")), 1001.0)
    quita(fr.at("generic_rounded_box_desc"))
    d.root.add(sprite("bh_social_glass", "White", (860, 460), (0, 10), 1001.5).set(
        rgba=[24, 8, 48, 210], just=(0, 0), pos_anchor=(0, 0)))
    d.root.at("title_row").set(pos=(175, 140))
    claro(d.root, "title_row/Title", rgba=ORO)


def amigos(d: Desc, f: Fusion) -> None:
    for k in d.root.at("bkgd_cont").kids()[1:]:
        k.set(texture="White", rgba=PANEL, scale=(1.0, 1.0), dims=(540, 96))


def galeria(d: Desc, f: Fusion) -> None:
    fondo(d.root, d.root.kids()[0], f, 1.1)
    for k in d.root.at("gallery_piece_name_FRAME").kids():
        k.set(texture="White", rgba=PANEL, dims=(512, 54))


# ------------------------------------------------------------------------------------------------ Fusion especializada de Band Hero
class BandHeroFusion(Fusion):
    def __init__(self, t, retoques: dict, wor: dict, deja: set[str] = frozenset()):
        super().__init__(t, retoques, wor, deja)
        self.qs_map = self._construye_qs_map()
        self.paleta = self._paleta()

    def _construye_qs_map(self) -> dict[int, int]:
        wor_en: dict[int, str] = {}
        for e in read_pak(dechnk((self.t.wor / "pak/qs.pak.xen").read_bytes()))[0]:
            if e.data[:2] == b"\xff\xfe":
                for k, v in re.findall(r'^\s*([0-9a-fA-F]{8})\s+"(.*)"\s*$', e.data[2:].decode("utf-16-le", "ignore"), re.M):
                    wor_en[int(k, 16)] = v
        wor_by_txt: dict[str, int] = {}
        for k, v in wor_en.items():
            wor_by_txt.setdefault(v.strip().lower(), k)
        bh_en = carga.textos(self.j, "qs")
        out = dict(QS_FALLBACK)
        for k, v in bh_en.items():
            if k not in wor_en and k not in out:
                m = wor_by_txt.get(v.strip().lower())
                if m is not None:
                    out[k] = m
        return out

    def _paleta(self) -> dict[int, list[int]]:
        q = QbFile(originales.guiones(self.j, ["uicolorref_palette"], "x"))
        return {m.name: m.value.get(qbkey("rgba")).values for m in q.items[0].value.members if isinstance(m.value, QbStruct)}

    def imagen(self, k: int, *paks: str) -> bytes | None:
        return None if k in VIS_TEX else super().imagen(k, *paks)      # la de WoR: la que pinta su visualizador

    def limpia(self, data: bytes) -> bytes:
        d = Desc(data)
        FONT, TXT = qbkey("font"), qbkey("text")
        RGBA = qbkey("rgba")
        for n in recorre(d.root):
            tex = n.p.get(TEXTURE)
            if tex in VIS_TEX:
                pon(n.p, TEXTURE, qbkey("ui_visualizer"))
            for m in n.p.members:
                if m.kind == "qbkey" and m.name in COLORES and m.value in self.paleta:
                    m.kind, m.value = "array", QbArray("int", list(self.paleta[m.value]))
            if tex in DARK_TEX:
                rgba = n.p.get(RGBA)
                if isinstance(rgba, QbArray) and list(rgba.values[:3]) == [255, 255, 255]:
                    n.set(rgba=[22, 8, 44, 215])
            if n.p.get(FONT) == FONT_TITLE_WOR:
                pon(n.p, FONT, FONT_TITLE_BH)
            if n.p.get(POMO) is not None:      # cada instancia de la barra trae el pomo de bronce de WoR: el de Band Hero
                pon(n.p, POMO, qbkey(self.prefijo + "scrollbar_thumb"))
            tx = n.p.get(TXT)
            if isinstance(tx, int) and tx in self.qs_map:
                pon(n.p, TXT, self.qs_map[tx])
        return d.build()

    def plantilla(self, k: int, wd: bytes, *paks: str) -> bytes | None:
        out = super().plantilla(k, wd, *paks)
        return self.limpia(out) if out is not None else None


# ------------------------------------------------------------------------------------------------ subplantillas y rebose a qb/
SUB_DESCS = (
    ("generic_background", SHARED),
    ("generic_rounded_box_desc", SHARED),
    ("generic_rounded_box_desc_light", SHARED),
    ("generic_scrollbar", "PAK/band_lobby.pak.xen"),
    ("illo_kingwing", RESUMEN),
)
# Plantillas de ui_shared que crecen en Band Hero: van en qb/uidesc_*.qb.xen (como en WT/Smash Hits) para que
# ui_shared.pak.xen nunca supere su tamano original en WoR.
UI_SHARED_QB = (
    "dialog_box_standard",
    "pause_menu",
    "savegame_indicator",
    "song_outro_anim_stats",
    "menu_quickplay",
    "mic_binding",
    "edit_name",
    "hud_meter_challenge",
    "vocals_all_meters",
    "vocals_star_power_meter",
    "vocals_health_meter",
    "hud_highway",
    "instrument_spinner",
    "band_lobby_pu_players",
    "freeplay_highway_menu_element",
    "helper_pill",
)


def _reescribe_texturas_qb(t, f: BandHeroFusion, data: bytes, *paks: str) -> tuple[bytes, int]:
    """Recoge las texturas de Band Hero que pide un .qb y las mete en el pak comun con prefijo bh_."""
    data = f.limpia(data)
    q = QbFile(data)
    usa: set[int] = set()

    def junta(v) -> None:
        if isinstance(v, QbStruct):
            for m in v.members:
                if m.kind == "qbkey" and m.name == TEXTURE:
                    usa.add(m.value)
                else:
                    junta(m.value)
        elif isinstance(v, QbArray):
            for x in v.values:
                junta(x)

    for it in q.items:
        junta(it.value)
    tabla_tex: dict[int, int] = {}
    nuevas = 0
    for k in usa:
        g = f.imagen(k, *paks)
        if g is None:
            continue
        hay = f.comunes.get(k)
        if hay == g:
            continue
        if k in f.traidas:
            tabla_tex[k] = qbkey(f.traidas[k])
            continue
        n = f.prefijo + f.nombre(k).lower()
        f.traidas[k] = n
        t.recurso(PakEntry(IMG, 0, 0, 0, 0, 0, g, 4096), n)
        tabla_tex[k] = qbkey(n)
        nuevas += 1
    if tabla_tex:
        for it in q.items:
            descs.replace_keys(it.value, tabla_tex)
    return q.build(), nuevas


def _exporta_subplantillas(t) -> None:
    """Exporta la fuente punteada bh_title_a1, las subplantillas exclusivas de Band Hero y los overrides de ui_shared."""
    f = _fusion(t)
    if f.ensaya:
        return
    # Fuente de titulos original de Band Hero (995 KB > 733 KB de WoR: va en bh_frontend.pak como bh_title_a1)
    fnt = f.j.propio(FNT, "fontgrid_title_a1", SHARED)
    if fnt is not None:
        t.recurso(fnt, "bh_title_a1")
        t.log.append(f"  fuente bh_title_a1 ({len(fnt.data) // 1024} KB) en pak comun")
    for nm, hint in SUB_DESCS:
        e = f.j.propio(QB, "uidesc_" + nm, hint)
        if e is None:
            continue
        out_qb, nuevas = _reescribe_texturas_qb(t, f, e.data, hint)
        rel = f"qb/uidesc_{nm}.qb.xen"
        t.archivos[rel] = out_qb
        t.partes[rel] = "comun"
        t.log.append(f"  subplantilla {rel}: {nuevas} texturas nuevas en pak comun")
    wor_shared = {e.name: e.data for e in read_pak(dechnk((t.wor / "pak/ui_shared.pak.xen").read_bytes()))[0] if e.type == QB}
    for nm in UI_SHARED_QB:
        k = qbkey("uidesc_" + nm)
        wd = wor_shared.get(k)
        if wd is None:
            continue
        f.deja.discard(k)
        d = f.plantilla(k, wd, SHARED)
        f.deja.add(k)
        if d is None:
            continue
        out_qb, nuevas = _reescribe_texturas_qb(t, f, d, SHARED)
        rel = f"qb/uidesc_{nm}.qb.xen"
        t.archivos[rel] = out_qb
        t.partes[rel] = "hud" if nm.startswith(("hud_", "vocals_")) else "menus"
        t.log.append(f"  override {rel}: {nuevas} texturas nuevas en pak comun")


# ------------------------------------------------------------------------------------------------ piezas
RETOQUES = {
    "dialog_box_standard": (aviso, {"alias_dlog_heading_text_cont": "Type/heading_text_container",
                                    "alias_dlog_body_vmenu": "Type"}),
    "dialog_box_alternate": (fallo, {"alias_dlog_heading_text_cont": "heading_text_container"}),
    "mainmenu": menu,
    "pause_menu": (pausa, {"pause_menu_title_text": "info_container/title",
                           "pause_menu_song_name_text": "song_name_text"}),
    "songlist": (lista, {"alias_generic_scrollbar_wgt": "generic_scrollbar_wgt",
                         "alias_songlist_vmenu": "songlist_smenu/songlist_vmenu"}),
    "songlist_item": lista_fila,
    "drop_message_box": mensaje,
    "calibrate_lag": (calibrar, {}),
    "character_selection": (rockeros, {}),
    "character_selection_item": rockero,
    "leaderboard": (tabla, {"alias_default_leader_data": "leaderboard_list/leader_menu/leaderboard_leader"}),
    "generic_list_menu": renglones,
    "generic_list_menu_item": (renglon, {"light_bar_alpha": "highlight/light_bar", "light_bar_rgba": "highlight/light_bar"}),
    "select_song_section_item_desc": (None, {"light_bar_alpha": "highlight"}),
    "practice_menu_popup_item": (practica_fila, {"light_bar_alpha": "highlight_btn"}),
}
SOLO_WOR = {"menurow_txt_desc": fila, "dialog_box_bkgd": marco, "dialog_box_universal": ayuda,
            "songlist_header_desc": lista_cabecera, "songlist_options": lista_opciones, "band_lobby": sala,
            "band_lobby_viewport": columna, "qp_earned_stars": estrellas, "qp_earned_stars_challenge_strip": prueba,
            "rank_capsule": rango, "award_case_layout": premios, "award_case_stats_entry": premios_fila,
            "award_case_stats_entry_powerstar": premios_fila, "ac_headers_container": premios_cabecera,
            "award_case_challenge_entry": premios_icono, "unlockables_tracker": marcador,
            "unlockables_tracker_entry": marcador_fila, "power_selection": poderes, "options_social": redes,
            "friend_feed": amigos, "art_gallery": galeria, "generic_scrollbar_wgt": barra_wor}
# estas las manejan scripts de WoR que cuentan con la forma de las suyas (mas las que van como qb/ fuera de ui_shared)
DEJA = {"import_item", "music_store_item", "generic_barrel_menu", "menurow_ico_txt_desc", "menurow_txt_ico_desc",
        "mic_debugger", *UI_SHARED_QB}


def _fusion(t) -> BandHeroFusion:
    if not hasattr(t, "fusion"):
        resumen = lambda d, w: rey(d.root.at("background/illo_kingwing"), t.fusion)

        def solo(d: Desc, w: Desc) -> None:
            resumen(d, w)
            d.root.at("star").set(z_priority=40.0)      # que las alas no tapen el numero

        t.fusion = BandHeroFusion(t, RETOQUES | {"song_summary_single": solo, "song_summary_multi": resumen}, SOLO_WOR, DEJA)
        t.fusion.ensayo(lambda: [fn(t) for n, fn in PIEZAS.items() if fn is not submenus] and submenus(t))
    return t.fusion


def _paks(*rels: tuple[str, str], anade: bool = True):
    def fn(t) -> None:
        f = _fusion(t)
        for wor, de in rels:
            t.archivos["data/" + wor] = f.pak(wor, de, anade=anade)
    fn.paks = [wor for wor, _de in rels]
    return fn


def _fuentes_y_comunes(t) -> None:
    f = _fusion(t)
    t.archivos["data/pak/ui_shared.pak.xen"] = f.pak("pak/ui_shared.pak.xen", SHARED, anade=False)
    _exporta_subplantillas(t)


_fuentes_y_comunes.paks = ["pak/ui_shared.pak.xen"]


def nada(t) -> None:
    pass


# Scripts de Band Hero que WoR no tiene. Los que comparten (ui_frazzmatazz, ui_alphablast...) son iguales byte a byte
ANIMACIONES = [
    "ui_alphablast_lite", "ui_alphablink_03", "ui_blink", "ui_blink_more", "ui_scaleout", "ui_rotate_scale_04", "ui_failflicker",
    "ui_anim_glitter", "ui_anim_glitter_element", "ui_anim_gleam", "ui_anim_gleam_element", "ui_anim_carbonate",
    "ui_anim_carbonate_element", "anim_bling_box", "anim_bling_box_element", "anim_bling_horizontal",
    "anim_bling_horizontal_sm", "anim_bling_horizontal_crown", "anim_bling_horizontal_sm_crown", "anim_1280_loop_L",
    "create_ui_highlight_particles"]
VISUALES = ["TB_UI_Mainmenu", "TB_UI_Mainmenu_Pause_A", "TB_UI_Band_Lobby_4"]
ESTRELLAS = [r"tex\zones\Z_Visualizer\TB_Mainstar0%d.dds" % i for i in (1, 2)]


def animaciones(t) -> None:
    f = _fusion(t)
    if f.ensaya:
        return
    rel = "qb/bh_anim.qb.xen"
    t.archivos[rel] = originales.guiones(t.juego, ANIMACIONES + VISUALES, rel.removesuffix(".xen"))
    t.partes[rel] = "comun"
    TEX = qbkey(".tex")
    claves = [qbkey(x) for x in ESTRELLAS]
    grande = next(e.data for e in t.juego.pak("PAK/global_model_tex.pak.xen") if e.type == TEX)
    t.recurso(PakEntry(TEX, 0, 0, 0, 0, 0, originales.texturas(grande, claves), 4096), "bh_visual_tex")
    t.log.append(f"  {rel}: {len(ANIMACIONES)} animaciones y {len(VISUALES)} dibujos del visualizador")


APARTE = ("musicstudio", "jam", "gh_tunes", "ghtunes", "ghmix")        # el estudio de WoR es otro programa


def submenus(t) -> None:
    """Los demas paks de pantalla de WoR con plantillas que tambien tiene Band Hero: menu principal, opciones, practica..."""
    f = _fusion(t)
    hechos = {r.removeprefix("data/") for r in t.archivos} | {p for x in PIEZAS.values() for p in getattr(x, "paks", ())}
    for rel in paks_con(t, t.wor):
        if rel in hechos or any(x in rel for x in APARTE):
            continue
        if any(e.type == QB and f.plantilla(e.name, e.data) for e in read_pak(dechnk((t.wor / rel).read_bytes()))[0]):
            try:
                t.archivos["data/" + rel] = f.pak(rel)
            except Crece as ex:
                t.log.append(f"{ex}: se queda la de WoR")


PIEZAS = {
    "fuentes": _fuentes_y_comunes,
    "escenario": submenus, "entrada": animaciones, "dialogos": nada, "pausa": nada, "iconos": nada,
    "creador": _paks(("pak/cas_ui.pak.xen", "PAK/cas_ui.pak.xen")),
    "sala": _paks(("pak/band_lobby.pak.xen", "PAK/band_lobby.pak.xen")),
    "lista": _paks(("pak/songlist.pak.xen", "PAK/band_lobby.pak.xen")),
    "fallo": _paks(("pak/fail_song.pak.xen", "PAK/fail_song.pak.xen")),
    "resultados": _paks(("pak/song_breakdown.pak.xen", "PAK/song_breakdown.pak.xen")),
    "estadisticas": _paks(("pak/song_summary_details.pak.xen", "PAK/song_breakdown.pak.xen")),
    "hud": _paks(("zones/z_in_game.pak.xen", "ZONES/z_in_game.pak.xen"), anade=False),
}
# lo que la herramienta comun lee de un estilo
SCREENS, SHARED_DESCS, WT_DESCS, HALF, HUD_EXTRA = {}, {}, {}, set(), []
