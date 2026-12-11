"""Aspecto de Guitar Hero 5. Es del mismo motor que Warriors of Rock: se usan sus plantillas enteras, completadas con lo
que tocan los scripts de WoR (fusion.py). Aqui solo esta lo que cambia de sitio o de forma entre los dos juegos.

Paks de WoR -> paks del juego donde estan sus plantillas e imagenes: PAKS.
"""
from descs import Desc, Node, sprite
from fusion import QB, Crece, Fusion, pasa, paks_con, pon, quita
from juego import SHARED
from qb_io import QbArray
from wor_pak import dechnk, read_pak
from wt_chart import qbkey

SCRIPTS = ("wt_loading",)       # de los wt_*.q comunes, solo este: los demas son para las plantillas de World Tour
ORO, AZUL, TINTA = [255, 193, 50, 255], [190, 225, 230, 255], [11, 12, 12, 255]
AZUL_OSC = [65, 105, 110, 255]
NEGRO = [0, 0, 0, 255]


def barra(n: Node, fuego: str, luz: list = [216, 232, 255, 255]) -> None:
    """La barra de la fila elegida: la luz azul del juego en vez del fuego de WoR."""
    n.set(texture="light_bar", rgba=luz)
    quita(n.at(fuego))


def al_fondo(n: Node, z: float) -> Node:
    """Los dibujos de los avisos van a z 497: aqui, por debajo de las letras de la pantalla."""
    n.set(z_priority=z)
    for k in n.kids():
        al_fondo(k, z)
    return n


# ------------------------------------------------------------------------------------------------ comunes
def fila(d: Desc, f: Fusion) -> None:
    barra(d.root.at("menurow_txt_desc_hmenu/menurow_txt_item/menurow_highlight_bar"), "menurow_firebar")


def marco(d: Desc, f: Fusion) -> None:
    """dialog_box_bkgd: el marco dorado con la estrella."""
    c = d.root.at("body_cont")
    for k in c.kids():
        quita(k)
    pasa(c, f.de("dialog_box_standard", SHARED).root.at("dialog_bkgd_image"), z_priority=1.0)


def aviso(d: Desc, w: Desc) -> None:
    quita(d.root.at("type/highlight_btn"))          # en WoR la luz va en cada fila
    for n in ("error_indicator", "instrument_spinner"):
        pasa(d.root, w.root.at(n))


def titulo_aviso(n: Node) -> None:
    n.set(rgba=[200, 200, 200, 255])


def ayuda(d: Desc, f: Fusion) -> None:
    titulo_aviso(d.root.at("layout_container/dlog_body_cont/dlog_heading_text_cont/dlog_heading"))


def fallo(d: Desc, w: Desc) -> None:
    quita(d.root.at("highlight_btn"))
    d.root.at("dlog_vmenu_container").set(pos=(0, 138), scale=(0.9, 0.9))   # WoR tiene una opcion mas
    c = d.root.at("dlog_fail_song_info_container")
    s = pasa(c, w.root.at("dlog_body_cont/dlog_fail_song_info_container/dlog_fail_song_info_stars_cont"))
    quita(s.kids()[-1])                             # el dibujo de WoR
    pasa(d.root, w.root.at("dlog_body_cont/net_host_wait_text"))


# ------------------------------------------------------------------------------------------------ menu principal
def menu(d: Desc, w: Desc) -> None:
    pass


# ------------------------------------------------------------------------------------------------ pausa
def pausa(d: Desc, w: Desc) -> None:
    r = d.root
    quita(r.at("clowny_container/lil_skull2_container/visualizer"))     # el dibujo en vivo que WoR no pinta
    b = pasa(r, w.root.at("pause_menu_bg_cont"), z_priority=600.0)
    quita(b, "pause_menu_title", "pause_menu_song_name", "pause_menu_playlist_cont", "menu_arrows")
    b.at("pause_menu_barrel_cont").set(just=(0, -1), pos_anchor=(0, 0), pos=(101, -150), z_priority=616.0)
    b.at("artist_info").set(pos=(-3000, 0))
    for n in ("pause_menu_challenges_cont", "power_bg", "career_single_power_menu", "career_boss_battle_powers_menu", "challenge_bg_2",
              "excessive_pause", "competitive_text_cont", "menu_header_deco", "power_challenge_bg"):
        pasa(r, w.root.at(n))
    for c in (b.at("challenge_bg_1"), r.at("power_bg"), r.at("challenge_bg_2"), r.at("power_challenge_bg")):
        p = c.at("bg_box_pieces")
        for k in p.kids():
            quita(k)
        p.add(sprite("wt_panel", "White", (500, 310), (196, 150), 602.0).set(rgba=[8, 30, 36, 215]))
        p.add(sprite("wt_panel_top", "light_bar", (560, 60), (196, 0), 603.0).set(rgba=[60, 80, 100, 255]))
    for k in r.at("menu_header_deco").kids():
        quita(k)


# ------------------------------------------------------------------------------------------------ lista de canciones
def lista(d: Desc, w: Desc) -> None:
    r = d.root
    quita(r, "songlist_window", "songlist_hilight_bar_cont", "songlist_cont/songlist_slider_cont")
    pasa(r, w.root.at("songlist_smenu"), pos=(126, 198), dims=(500, 428), z_priority=25.0).at("songlist_vmenu").set(
        dims=(500, 428), spacing_between=6)
    pasa(r, w.root.at("generic_scrollbar_wgt"), pos=(104, 405), scale=(1, 0.78), z_priority=26.0)
    c = pasa(r.at("songlist_cont"), w.root.at("songlist_cont/songlist_sticky_header"), pos=(-6, 88), z_priority=30.0)
    pon(c.p, qbkey("songlist_header_sprite_rgba"), QbArray("int", [18, 52, 60, 235]))
    pasa(r, w.root.at("songlist_ff_dimmer"))


def lista_fila(d: Desc, w: Desc) -> None:
    b = pasa(d.root, w.root.at("songlist_item_highlight_bar"))
    barra(b, "songlist_item_firebar", [120, 140, 165, 255])      # con toda la luz no se lee el titulo
    b.set(dims=(500, 74))
    pasa(d.root, w.root.at("songlist_source_icon"))


def lista_cabecera(d: Desc, f: Fusion) -> None:
    r = d.root
    r.at("songlist_header_sprite").set(texture="White", rgba=[18, 52, 60, 235], dims=(494, 30))
    r.at("songlist_header_text").set(rgba=ORO)


def lista_opciones(d: Desc, f: Fusion) -> None:
    o = d.root.at("songlist_options_main_cont")
    o.at("songlist_options_bg").set(texture="White", rgba=[8, 30, 36, 245], dims=(535, 430), pos=(8, 52))
    al_fondo(pasa(o, f.de("dialog_box_standard", SHARED).root.at("dialog_bkgd_image"), pos=(-24, -2), scale=(0.52, 0.88)), 1.2)
    o.at("songlist_options_text").set(rgba=ORO, pos=(7, 125))
    o.at("songlist_options_smenu").set(pos=(62, 156), dims=(410, 345))
    o.at("songlist_options_scrollbar_cont").set(pos=(4, 290))


# ------------------------------------------------------------------------------------------------ sala de banda
def sala(d: Desc, f: Fusion) -> None:
    g = f.de("band_lobby", "PAK/band_lobby.pak.xen").root
    r = d.root
    quita(r, "background", "paper_bg_fade")
    pasa(r, g.at("bkgd_image"), z_priority=0.5)
    r.at("band_viewports_cont/band_viewport_vmenu").set(pos=(-118, -96))
    t = r.at("band_viewports_cont/ticker").set(pos=(-103, -24))       # a la izquierda de la estrella
    for k in t.kids():
        if k.id != t.at("ticker_content").id:
            quita(k)


def columna(d: Desc, f: Fusion) -> None:
    g = f.de("band_lobby_viewport", "PAK/band_lobby.pak.xen").root
    v = d.root
    v.at("frame/lobby_frame_sm").set(texture="lobby_frame_sm")
    v.at("frame_highlight/lobby_frame_hl").set(texture="lobby_frame_sm_hl")
    quita(v, "frame/lobby_frame_Energy01", "frame/lobby_frame_Energy02", "Player_Window_Fog_Cont",
           "player_info_cont/icon_leader/leader_glow", "player_info_cont/gamertag/slot", "player_info_cont/gamertag/color",
           "player_info_cont/gamertag/highlight")
    for donde, n in (("frame", "lobby_frame_sm_banner"), ("frame_highlight", "lobby_frame_sm_banner_hl")):
        v.at(donde).add(sprite(n, "lobby_frame_sm_banner", (276, 90), (0, -198), 12.4).set(
            blend="add" if n.endswith("hl") else "blend"))
    i = v.at("player_info_cont/icon_instrument_cont").set(pos=(-78, 38))
    for k in i.kids():
        if k.id != i.at("instrument_icon").id:
            quita(k)
    v.at("player_info_cont/icon_leader").set(dims=(64, 64), pos=(78, 38))
    v.at("player_info_cont/gamertag").set(pos=(0, -36))
    v.at("player_info_cont/gamertag/gamertag").set(dims=(205, 34))
    m = v.at("menu_elements_cont")
    m.at("viewport_menu_cont/viewport_menu_window/viewport_vmenu").set(scale=(0.86, 0.95))
    m.at("scrollbar").set(pos=(208, 45))
    v.at("menu_elements_cont/subheading").set(font="fontgrid_title_a1", rgba=[255, 255, 255, 255])


# ------------------------------------------------------------------------------------------------ otras pantallas
def mensaje(d: Desc, w: Desc) -> None:
    for n in ("Title", "text"):
        pasa(d.root, w.root.at(n)).set(rgba=ORO)


def calibrar(d: Desc, w: Desc) -> None:
    pasa(d.root, w.root.at("calibrate_menu_cont"), pos=(-100, 60), z_priority=3.0)


def rockeros(d: Desc, w: Desc) -> None:
    quita(d.root, "character_selection_control/character_selection_window/character_selection_smenu")
    pasa(d.root, w.root.at("character_selection_barrel_cont"), pos=(0, -90))


def rockero(d: Desc, w: Desc) -> None:
    c = d.root.at("character_selection_item_text")
    quita(c, "character_selection_item_bio")
    pasa(c, w.root.at("character_selection_item_text/character_selection_item_window"))


def tabla(d: Desc, w: Desc) -> None:
    """La tabla de WoR (otras columnas) dentro del marco del juego."""
    r = d.root
    quita(r, "leaderboard_scroll", "leaderboard_row_headings", "leaderboard_list/leaderboard_data",
          "leaderboard_list/leaderboard_leader", "leaderboard_list/leaderboard_row_highlight")
    pasa(r.at("leaderboard_list"), w.root.at("leaderboard_list/leader_menu"), z_priority=20.0)
    for k in pasa(r, w.root.at("leaderboard_row_headings"), z_priority=20.0).kids():
        k.set(rgba=AZUL)


def renglon(d: Desc, w: Desc) -> None:
    pasa(d.root, w.root.at("icon_locked"))
    b = pasa(d.root, w.root.at("highlight")).at("light_bar")
    barra(b, "material")


def renglones(d: Desc, w: Desc) -> None:
    s = w.root.at("generic_list_menu_container/skull")
    n = d.root.at("generic_list_menu_container/skull")
    pasa(n, s.at("submenu_title"), rgba=AZUL)
    pasa(n, s.at("generic_scrollbar_wgt"))


def practica_fila(d: Desc, w: Desc) -> None:
    d.root.at("highlight_btn").set(alpha=0.0)


# ------------------------------------------------------------------------------------------------ fin de la cancion
DETALLES, RESUMEN = "PAK/song_summary_details.pak.xen", "PAK/song_breakdown.pak.xen"
PANEL = [8, 30, 36, 200]


def rey(n: Node, f: Fusion) -> Node:
    """La calavera con alas es una plantilla que WoR no tiene: se pone su contenido en el mismo nodo."""
    n.p.members = [m for m in n.p.members if m.name != qbkey("desc")]
    n.set(Type="ContainerElement", alpha=0.55)
    pasa(n, f.de("illo_kingwing", RESUMEN).root.at("illo_kingwing_master"))
    return n


def fondo(n: Node, piedra: Node, f: Fusion, z: float) -> None:
    """El muro de ladrillo del juego en vez del pergamino de WoR."""
    piedra.set(texture="bkgd_stone", rgba=[255, 255, 255, 255])
    g = f.de("song_summary_single", RESUMEN).root
    pasa(n, g.at("background/song_summary_BG_overlay"), z_priority=z, pos_anchor=(0, 0), just=(0, 0))


def panel(n: Node, f: Fusion, dims: tuple, pos: tuple, z: float, hueco: tuple = (70, 60)) -> None:
    """Marco de las estadisticas, con un fondo oscuro para que se lean las letras. pos = centro."""
    n.add(sprite("gh5_panel_negro", "White", (dims[0] - hueco[0], dims[1] - hueco[1]), pos, z).set(rgba=PANEL))
    pasa(n, f.de("song_summary_details_gh5", DETALLES).root.at("detail_stats_bkgd"), dims=dims, pos=pos, z_priority=z + 0.1)


def claro(n: Node, *rutas: str, rgba: list = AZUL) -> None:
    for r in rutas:
        n.at(r).set(rgba=rgba)


def raya(n: Node) -> None:
    n.set(texture="border_line", rgba=AZUL_OSC)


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
    c.add(sprite("gh5_nuevas", "song_summary_mainStats_BG", (820, 62), (116, 131), 1.8).set(rgba=[163, 88, 0, 200]))
    e = c.at("stars_earned_strip")
    claro(e, "stars_earned_text", "star_container/stars_earned_hmenu/stars_earned_text", rgba=ORO)
    h = c.at("total_stars_vmenu/total_stars_hmenu")
    h.at("total_stars_star").set(texture="song_summary_score_star2", rgba=ORO)
    claro(h, "total_stars_star/total_stars_text", rgba=[20, 14, 0, 255])
    quita(h, "large_star")


def prueba(d: Desc, f: Fusion) -> None:
    claro(d.root, "challenge_name")


def rango(d: Desc, f: Fusion) -> None:
    k = d.root.kids()
    d.root.set(texture="song_summary_score_BG", rgba=ORO)
    k[0].set(rgba=[0, 0, 0, 0])
    k[0].at("gamerpic").set(dims=(58, 58), pos=(0, -27))
    k[0].at("black").set(dims=(58, 58), pos=(0, -27))
    k[0].at("rank").set(pos=(1, 17))
    claro(k[0], "rank", rgba=ORO)
    claro(d.root, "rank_meter_caption")


def premios(d: Desc, f: Fusion) -> None:
    """Premios de una cancion: el panel de estadisticas con sus cajas."""
    r = d.root
    piedra = next(k for k in r.kids() if k.id == 0x6377FFEF)
    piedra.set(dims=(1290, 730), scale=(1.0, 1.0), pos=(-8, 0))
    fondo(r, piedra, f, 1.1)
    quita(r, "bG")
    panel(r, f, (1120, 660), (-8, -18), 1.2)
    for n, dims, pos in (("gh5_col", (96, 384), (-428, 15)), ("gh5_arr", (883, 122), (82, -139)), ("gh5_tabla", (883, 280), (82, 110))):
        r.add(sprite(n, "White", dims, pos, 1.6).set(rgba=[0, 0, 0, 120]))
    r.add(sprite("gh5_cab", "song_summary_mainStats_BG", (883, 36), (82, -53), 1.7).set(rgba=[163, 88, 0, 160]))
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
        k.set(texture="White", rgba=[8, 30, 36, 240], scale=(0.8, 0.35))


def premios_fila(d: Desc, f: Fusion) -> None:
    m = d.root.at("stats_vmenu")
    raya(m.kids()[-1])
    r = m.at("stats_hmenu/rank")
    r.at("rank_container").set(rgba=[0, 0, 0, 0])
    claro(r, "rank_number", rgba=ORO)
    barra(d.root.at("reg_highglight"), "light_bar", [120, 140, 165, 255])


def premios_cabecera(d: Desc, f: Fusion) -> None:
    for k in d.root.at("headers").kids()[:4]:
        k.set(rgba=ORO)


def premios_icono(d: Desc, f: Fusion) -> None:
    k = next(x for x in d.root.kids() if x.id == 0x9EF30749)
    k.set(texture="White", dims=(62, 62), rgba=[0, 0, 0, 90])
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
    al_fondo(pasa(d.root, f.de("dialog_box_standard", SHARED).root.at("dialog_bkgd_image")), 1001.0)
    d.root.at("title_row").set(pos=(175, 140))
    claro(d.root, "title_row/Title", rgba=ORO)


def amigos(d: Desc, f: Fusion) -> None:
    for k in d.root.at("bkgd_cont").kids()[1:]:
        k.set(texture="White", rgba=PANEL, scale=(1.0, 1.0), dims=(540, 96))


def galeria(d: Desc, f: Fusion) -> None:
    fondo(d.root, d.root.kids()[0], f, 1.1)
    for k in d.root.at("gallery_piece_name_FRAME").kids():
        k.set(texture="White", rgba=PANEL, dims=(512, 54))


# ------------------------------------------------------------------------------------------------ piezas
RETOQUES = {
    "dialog_box_standard": (aviso, {"alias_dlog_heading_text_cont": "type/heading_text_container",
                                    "alias_dlog_body_vmenu": "type"}),
    "dialog_box_alternate": (fallo, {"alias_dlog_heading_text_cont": "heading_text_container"}),
    "mainmenu": menu,
    "pause_menu": (pausa, {"pause_menu_title_text": "Title", "pause_menu_song_name_text": "song_name_text",
                           "pause_menu_darken_alpha": "pause_bg"}),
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
            "friend_feed": amigos, "art_gallery": galeria}
# estas las manejan scripts de WoR que cuentan con la forma de las suyas
DEJA = {"import_item", "music_store_item", "generic_barrel_menu", "menurow_ico_txt_desc", "menurow_txt_ico_desc"}


def _fusion(t) -> Fusion:
    if not hasattr(t, "fusion"):
        resumen = lambda d, w: rey(d.root.at("background/illo_kingwing"), t.fusion)

        def solo(d: Desc, w: Desc) -> None:
            resumen(d, w)
            d.root.at("star").set(z_priority=40.0)      # que las alas no tapen el numero
        t.fusion = Fusion(t, RETOQUES | {"song_summary_single": solo, "song_summary_multi": resumen}, SOLO_WOR, DEJA)
        t.fusion.ensayo(lambda: [fn(t) for n, fn in PIEZAS.items() if fn is not submenus] and submenus(t))
    return t.fusion


def _paks(*rels: tuple[str, str], anade: bool = True):
    def fn(t) -> None:
        f = _fusion(t)
        for wor, de in rels:
            t.archivos["data/" + wor] = f.pak(wor, de, anade=anade)
    fn.paks = [wor for wor, _de in rels]
    return fn


def nada(t) -> None:
    pass


APARTE = ("musicstudio", "jam", "gh_tunes", "ghtunes", "ghmix")        # el estudio de WoR es otro programa


def submenus(t) -> None:
    """Los demas paks de pantalla de WoR con plantillas que tambien tiene el juego: menu principal, opciones, practica..."""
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
    "fuentes": _paks(("pak/ui_shared.pak.xen", SHARED), anade=False),
    "escenario": submenus, "entrada": nada, "dialogos": nada, "pausa": nada, "iconos": nada,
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
