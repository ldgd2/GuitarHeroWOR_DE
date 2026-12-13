"""Pantallas 2D de World Tour sobre los scripts de WoR: plantillas (uidesc_*) editadas dentro de su propio pak.

Los scripts de WoR manejan cada pantalla por alias y propiedades de su plantilla, y esos apuntan a los nodos por indice
y nombre. Por eso aqui no se borra ni se reordena nada: los nodos de WoR que WT no tiene se ocultan (hiddenlocal), los
demas se mueven y cambian de imagen, y los de WT se anaden al final. Asi la logica de WoR no cambia.

Cada pantalla es una funcion sala()/lista() que edita sus plantillas; build_pak() las mete en el pak de WoR con las
imagenes de WT que usan, y quita las de WoR que ya no usa nadie para que el pak no crezca.
"""
from __future__ import annotations

import copy
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "wtde2wor"))
from qb_io import QbArray, QbFile, QbMember, QbStruct  # noqa: E402
from wor_pak import PakEntry, chnk, dechnk, read_pak, write_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

QB, IMG = qbkey(".qb"), qbkey(".img")
KEYS: dict[int, str] = {}      # clave -> nombre (build_pak); hay nodos que se llaman como la ruta de su imagen


def base(k: int) -> str:
    """Nombre corto de una clave: sin carpeta ni extension."""
    return KEYS.get(k, "").replace("\\", "/").split("/")[-1].split(".")[0].lower()


def _f(x: float) -> int:
    return struct.unpack(">I", struct.pack(">f", float(x)))[0]


class Node:
    """Un nodo de la plantilla: props + children."""

    def __init__(self, st: QbStruct):
        self.st = st
        self.p: QbStruct = st.get(qbkey("props"))

    @property
    def id(self) -> int:
        return self.p.get(qbkey("local_id"))

    def kids(self) -> list["Node"]:
        c = self.st.get(qbkey("children"))
        return [Node(x) for x in c.values if isinstance(x, QbStruct)] if isinstance(c, QbArray) else []

    def at(self, path: str, n: int = 0) -> "Node":
        """Nodo por ruta de local_id ('frame/lobby_frame_sm'); n = cual, si el ultimo nombre se repite."""
        cur = self
        parts = path.split("/")
        for i, name in enumerate(parts):
            hit = [k for k in cur.kids() if k.id == qbkey(name) or base(k.id) == name.lower()]
            if not hit:
                raise RuntimeError(f"la plantilla no tiene {path} (falta {name})")
            cur = hit[n if i == len(parts) - 1 else 0]
        return cur

    def set(self, **kw) -> "Node":
        for k, v in kw.items():
            key = qbkey(k)
            if k in ("dims", "pos", "scale", "internal_scale", "shadow_offs",
                     "scroll_height_dims"):
                kind, val = "pair", tuple(float(x) for x in v)
            elif k in ("just", "pos_anchor", "internal_just"):
                kind, val = "array", QbArray("float", [_f(x) for x in v])
            elif k in ("rgba", "shadow_rgba"):
                kind, val = "array", QbArray("int", list(v))
            elif k in ("alpha", "z_priority", "rot_angle", "scrollbar_track_alpha"):
                kind, val = "float", _f(v)
            elif k in ("spacing_between",):
                kind, val = "int", v & 0xFFFFFFFF
            elif k in ("texture", "font", "blend", "local_id", "Type", "fit_width", "fit_height", "text_case",
                       "Scroll_Thumb_texture"):
                kind, val = "qbkey", (qbkey(v) if isinstance(v, str) else v)
            elif k in ("hiddenlocal", "flip_h", "flip_v", "use_shadow", "center_selection"):
                kind, val = "qbkey", qbkey("true" if v else "false")
            else:
                raise KeyError(k)
            for m in self.p.members:
                if m.name == key:
                    m.kind, m.value = kind, val
                    break
            else:
                self.p.members.append(QbMember(kind, key, val))
        return self

    def hide(self, *paths: str) -> "Node":
        for p in paths:
            self.at(p).gone()
        return self

    def gone(self) -> "Node":
        """Fuera de la vista. hiddenlocal no basta (sprites con material, barras y ventanas 3D se veian igual): tambien
        a escala 0 y fuera de la pantalla."""
        return self.set(hiddenlocal=True, scale=(0, 0), pos=(0, -3000))

    def add(self, node: "Node") -> "Node":
        for m in self.st.members:
            if m.name == qbkey("children"):
                if not isinstance(m.value, QbArray) or m.value.elem != "struct":
                    m.kind, m.value = "array", QbArray("struct", [])
                m.value.values.append(node.st)
                return node
        self.st.members.append(QbMember("array", qbkey("children"), QbArray("struct", [node.st])))
        return node


class Desc:
    def __init__(self, data: bytes):
        self.q = QbFile(data)
        self.s = next(i.value for i in self.q.items if isinstance(i.value, QbStruct)
                      and i.value.get(qbkey("elements")) is not None)
        self.root = Node(self.s.get(qbkey("elements")))

    def mute(self, *props: str) -> None:
        """Los scripts de WoR dejan de tocar esa propiedad (con un nombre que no conoce, el motor no hace nada)."""
        for p in self.s.get(qbkey("props")).values:
            for m in p.members:
                if m.name == qbkey("name") and m.value in {qbkey(x) for x in props}:
                    m.value = qbkey("re_wt_muted")

    def prop(self, name: str, path: str, target: str, kind: str) -> None:
        """Propiedad nueva de la plantilla: la pone un script con se_setprops nombre = valor."""
        cur, steps = self.root, [QbStruct([QbMember("qbkey", qbkey("validatelocalid"), self.root.id)])]
        for part in path.split("/"):
            kids = cur.kids()
            i = next(i for i, k in enumerate(kids) if k.id == qbkey(part) or base(k.id) == part.lower())
            cur = kids[i]
            steps.append(QbStruct([QbMember("int", qbkey("index"), i),
                                   QbMember("qbkey", qbkey("validatelocalid"), cur.id),
                                   QbMember("qbkey", qbkey("includeparentowned"), qbkey("false"))]))
        m0 = self.s.get(qbkey("props")).values[0]
        new = copy.deepcopy(m0)
        val = {"path": QbArray("struct", steps), "name": qbkey(name), "target": qbkey(target), "Type": qbkey(kind)}
        for m in new.members:
            for k, v in val.items():
                if m.name == qbkey(k):
                    m.value = v
            if m.name in (qbkey("visiblename"), qbkey("help")):
                m.value = name.encode() if isinstance(m.value, bytes) else name
        self.s.get(qbkey("props")).values.append(new)

    def build(self) -> bytes:
        out = self.q.build()
        QbFile(out)
        return out


def sprite(local_id: str, texture: str, dims, pos, z: float, anchor=(0, 0), just=(0, 0), **kw) -> Node:
    n = Node(QbStruct([QbMember("struct", qbkey("props"), QbStruct())]))
    return n.set(texture=texture, local_id=local_id, Type="SpriteElement", hiddenlocal=False, blend="blend", alpha=1.0,
                 dims=dims, just=just, pos_anchor=anchor, pos=pos, z_priority=z, scale=(1, 1), rot_angle=0.0,
                 rgba=[255, 255, 255, 255], **kw)


# ------------------------------------------------------------------------------------------- sala de banda
# WT: ui_band_mode (band_play + band_play_menu x4). Posiciones de WT en pantalla, pasadas al recuadro de WoR
# (256x490, su esquina en (115, 49) de la pantalla para el primero).
def sala(d: dict[str, Desc]) -> None:
    marcadores(d["player_records"].root, d["player_records_row"].root)
    personaje(d)
    d["band_lobby_viewport"].mute("instrument_icon_rgba")
    v = d["band_lobby_viewport"].root
    # el recuadro de cuero de WT; el personaje ya no va en una ventana: esta en el escenario, detras
    v.at("frame/lobby_frame_sm").set(texture="Menu_Player_bg", dims=(345, 645), just=(0, 0), pos_anchor=(0, 0),
                                     pos=(-2.7, 403), alpha=0.85, z_priority=6.0)
    v.hide("frame/viewport_cont", "frame/darken", "frame/lobby_frame_Energy01", "frame/lobby_frame_Energy02",
           "frame/block_viewport", "frame_highlight/lobby_frame_hl", "Player_Window_Fog_Cont",
           "menu_elements_cont/scrollbar", "player_info_cont/icon_leader/leader_glow",
           "player_info_cont/icon_instrument_cont/instrument_color",
           "player_info_cont/icon_instrument_cont/instrument_color_flame01",
           "player_info_cont/gamertag/slot", "player_info_cont/gamertag/color", "player_info_cont/gamertag/highlight")
    inst = v.at("player_info_cont/icon_instrument_cont").set(pos=(75, 218))
    for k in inst.kids():
        if k.id != qbkey("instrument_icon"):
            k.gone()
    inst.at("instrument_icon").set(dims=(70, 70), rgba=[255, 255, 255, 255])
    v.at("player_info_cont/icon_leader").set(texture="leader_indicator", dims=(64, 64), pos=(-7, 207))
    v.at("player_info_cont/gamertag").set(pos=(0, 292))
    v.at("player_info_cont/gamertag/gamertag").set(dims=(205, 32), rgba=[220, 220, 220, 255])
    v.at("menu_elements_cont/subheading").set(pos=(-3, -42), dims=(205, 26), rgba=[200, 200, 200, 255])
    v.at("menu_elements_cont/viewport_menu_cont/viewport_menu_window").set(pos=(13, 31), dims=(223, 190))
    fr = v.at("frame")
    fr.add(sprite("wt_banner", "Menu_Player_banner", (270, 141), (1.3, 89), 7.0))
    fr.add(sprite("wt_arrow_up", "name_arrow_up", (25, 25), (0, 152), 12.0))
    fr.add(sprite("wt_arrow_dn", "name_arrow_dn", (25, 25), (0, 362), 12.0))

    r = d["band_lobby"].root
    r.hide("background", "paper_bg_fade")
    t = r.at("band_viewports_cont/ticker").set(pos=(222, 146))
    t.hide("friendsfeed_bord", "demigod_ampzilla")
    t.at("ticker_content").set(pos=(38, 55))
    t.add(sprite("wt_ticker", "scrolling_bar_bg", (1483, 80), (0, 8), 1.5).set(alpha=0.6))


# ------------------------------------------------------------------------------------------- lista de canciones
# WT: Setlist_B. El pergamino y las cenefas, la corona con "Setlist", la lista centrada y la barra a la derecha. La fila
# con el foco cambia a la plantilla Setlist_B_info_desc (franja roja y blanca): lo hace wt_setlist.q, como en WT.
F_ROW, F_HEAD, F_SCORE = "wt_title_a1", "fontgrid_text_a10", "fontgrid_text_a11"


def lista(d: dict[str, Desc]) -> None:
    marcadores(d["player_records"].root, d["player_records_row"].root)
    x = d["songlist"]
    r = x.root
    title = copy.deepcopy(r.at("songlist_tabs_cont/songlist_tab_in_focus/songlist_title_text"))
    r.hide("songlist_tabs_cont", "songlist_cont/songlist_bg_illo", "songlist_cont/songlist_tab_subheader",
           "songlist_cont/rank_capsule", "songlist_cont/playlist_duration_cont")
    c = r.at("songlist_cont")
    tl = dict(anchor=(-1, -1), just=(-1, -1))
    c.add(sprite("wt_bg_black", "White", (768, 720), (0, 0), -2.0).set(rgba=[0, 0, 0, 255]))
    c.add(sprite("wt_bg_l", "setlist_B_BG_runnerL", (256, 1100), (-640, -360), -1.0, just=(-1, -1)))
    c.add(sprite("wt_bg_r", "setlist_B_BG_runnerR", (256, 1100), (640, -360), -1.0, just=(1, -1)))
    c.add(sprite("wt_bg", "setlist_B_BG", (940, 1100), (0, -360), 0.0, just=(0, -1)).set(
        blend="add", rgba=[255, 255, 255, 180]))
    c.add(sprite("wt_shade", "gradient_256", (1280, 256), (0, 360), 0.6, just=(0, 1)).set(
        blend="subtract", flip_h=True, alpha=0.6))
    c.add(sprite("wt_head", "setlist_B_head", (400, 100), (0, -298), 2.0).set(rgba=[224, 224, 224, 255]))
    c.add(sprite("wt_scrollbar", "setlist_B_scrollbar", (32, 560), (400, 10), 8.0))
    title.set(local_id="wt_title", hiddenlocal=False, alpha=1.0, dims=(420, 74), just=(0, 0), pos_anchor=(0, 0),
              internal_just=(0, 0), pos=(0, -226), z_priority=2.0, font=F_HEAD, rgba=[200, 192, 192, 255])
    c.add(title)
    x.prop("wt_title_text", "songlist_cont/wt_title", "text", "string_wchar")
    for n in ("wt_bg", "wt_bg_l", "wt_bg_r"):
        x.prop(n + "_pos", "songlist_cont/" + n, "pos", "pair")
    c.at("songlist_sticky_header").set(dims=(1000, 50), just=(0, 0), pos_anchor=(0, 0), pos=(0, -162))
    r.at("songlist_smenu").set(dims=(1000, 408), pos=(140, 232))
    r.at("songlist_smenu/songlist_vmenu").set(dims=(1000, 408), spacing_between=0)
    r.at("generic_scrollbar_wgt").set(pos=(1040, 370), scale=(1.7, 1.7), scroll_height_dims=(64, 250),
                                      Scroll_Thumb_texture="setlist_B_scrollthumb", scrollbar_track_alpha=0.0,
                                      z_priority=12.0)
    r.at("songlist_detail_cont").set(pos=(0, -3000))
    # la tienda comparte el fondo
    m = r.at("music_store_cont/songlist_bg_illo")
    m.set(texture="setlist_B_BG", rgba=[120, 120, 120, 255])
    m.at("songlist_list_bg").set(texture="White", rgba=[0, 0, 0, 255])

    d["songlist_header_desc"].mute("songlist_header_text_rgba")
    h = d["songlist_header_desc"].root
    h.set(dims=(1000, 50))
    h.hide("songlist_header_sprite")
    h.at("songlist_header_text").set(dims=(480, 36), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font=F_ROW,
                                     rgba=[128, 0, 0, 255], text_case="upper", internal_just=(0, 0))
    h.add(sprite("wt_div_l", "setlist_B_list_divider_R", (110, 10), (-310, 0), 3.0).set(
        rgba=[128, 0, 0, 255], flip_v=True))
    h.add(sprite("wt_div_r", "setlist_B_list_divider_R", (110, 10), (310, 0), 3.0).set(rgba=[128, 0, 0, 255]))

    it = d["songlist_item"]
    it.mute("songlist_item_text_rgba", "songlist_item_sub_text_rgba", "songlist_item_highlight_bar_alpha",
            "songlist_source_icon_alpha")
    i = it.root
    i.set(dims=(1000, 46))
    i.hide("songlist_source_icon", "songlist_item_sub_text", "songlist_item_highlight_bar")
    i.at("songlist_item_text").set(dims=(660, 34), just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), font=F_ROW,
                                   rgba=[120, 0, 0, 255], text_case="upper", internal_just=(0, 0), use_shadow=True,
                                   shadow_rgba=[192, 192, 192, 100], shadow_offs=(2, 2))
    i.at("in_playlist_pos").set(just=(0, 0), pos_anchor=(0, 0), pos=(-360, 0), font=F_ROW, rgba=[128, 0, 0, 255])


    # menu de una cancion (tocar, anadir al repertorio, ordenar): el marco bordado de la dificultad de WT
    o = d["songlist_options"].root.at("songlist_options_main_cont")
    o.at("songlist_options_bg").set(texture="setlist_popup_sm_frame", dims=(690, 600), pos=(-13, 31), z_priority=1.5)
    o.add(sprite("wt_cloth", "setlist_popup_white_bkgd", (440, 400), (-13, 52), 1.0).set(rgba=[224, 224, 224, 255]))
    o.add(sprite("wt_cloth_title", "setlist_popup_white_bkgd", (470, 48), (-13, -188), 1.6).set(rgba=[224, 224, 224, 255]))
    o.at("songlist_options_text").set(dims=(440, 34), pos=(-14, 68), font=F_ROW, rgba=[93, 30, 28, 255])
    o.at("songlist_options_scrollbar_cont").gone()
    o.at("songlist_options_smenu").set(dims=(360, 350), pos=(64, 150))


# ------------------------------------------------------------------------------------------- dialogos
# La tela vaquera con el escudo bordado de WT (dialog_bg). Las plantillas estan en ui_shared, que no puede crecer: se
# registran otra vez desde qb/ del tema, con el mismo nombre. Las imagenes van en wt_frontend.pak con otro nombre
# porque WoR tambien tiene una que se llama dialog_bg.
F_DLG, F_TITLE = "fontgrid_text_a6", "fontgrid_text_A11_Large"
RED, GREY = [225, 45, 35, 255], [170, 170, 170, 255]


def dlg_fondo(d: Desc) -> None:
    """Fondo comun (dialog_box_bkgd): ayudas, avisos de mando, redes."""
    c = d.root.at("body_cont")
    for k in c.kids():
        k.gone()
    c.add(sprite("wt_dialog", "wt_dialog_bg", (1180, 700), (0, -14), 1.0))


def dlg_titulo(n: Node) -> None:
    n.set(font=F_TITLE, rgba=RED, use_shadow=True, shadow_rgba=[0, 0, 0, 255], shadow_offs=(-3, -3))


def dlg_aviso(d: Desc) -> None:
    """dialog_box_standard con las medidas de dialog_box de WT (tela de 720x670, menu en su parche)."""
    r = d.root
    r.at("dlog_body_cont/dialog_box_bkgd").gone()
    r.add(sprite("wt_dialog", "wt_dialog_bg", (720, 670), (0, -23), 495.0))
    r.add(sprite("wt_dialog_menu", "wt_dialog_bg_menu", (640, 240), (1, 160), 496.0))
    d.prop("wt_menu_alpha", "wt_dialog_menu", "alpha", "float")
    r.at("dlog_heading_text_cont").set(pos=(643, 160))
    dlg_titulo(r.at("dlog_heading_text_cont/dlog_heading").set(dims=(380, 74)))
    r.at("dlog_body_cont/dlog_body_vmenu").set(pos=(3, 196))
    r.at("dlog_body_cont/dlog_body_vmenu/dlog_body").set(dims=(620, 160), font=F_DLG, rgba=GREY)
    r.at("dlog_body_cont/dlog_vmenu_container").set(pos=(642, 516))


def dlg_ayuda(d: Desc) -> None:
    c = d.root.at("layout_container/dlog_body_cont/dlog_heading_text_cont").set(pos=(644, 150))
    dlg_titulo(c.at("dlog_heading").set(dims=(440, 70)))


def dlg_ayuda_fila(d: Desc) -> None:
    d.root.at("menu/text").set(rgba=GREY)


def menu_fila(d: Desc) -> None:
    """Fila de los menus de WoR (menurow_txt_desc): la letra de WT; el foco lo pone wt_dialog.q."""
    d.root.at("menurow_txt_desc_hmenu/menurow_txt_item").set(font=F_DLG)


def dlg_fallo(d: dict[str, Desc]) -> None:
    """Cancion no superada: dialog_box_fail de WT."""
    r = d["dialog_box_alternate"].root
    r.at("dialog_box_bkgd").gone()
    r.add(sprite("wt_dialog", "wt_dialog_fail_bg", (800, 690), (0, 0), 495.0))
    c = r.at("dlog_body_cont")
    c.at("dlog_heading_text_cont").set(pos=(0, -238))
    dlg_titulo(c.at("dlog_heading_text_cont/dlog_heading").set(dims=(430, 84)))
    i = c.at("dlog_fail_song_info_container").set(pos=(0, -48))
    i.at("dlog_fail_song_title").set(dims=(600, 50), font=F_ROW, rgba=[200, 200, 200, 255])
    for path in ("dlog_fail_song_info", "dlog_fail_song_info_prac", "dlog_fail_song_info_stars_cont/dlog_fail_song_info_stars",
                 "dlog_fail_song_info_stars_cont/difficulty"):
        for k in i.at(path).kids():
            if k.p.get(qbkey("font")) is not None:
                k.set(font=F_ROW, rgba=[195, 70, 75, 255])
    i.at("dlog_fail_song_info_stars_cont/dialog_fail_illo").gone()
    c.at("dlog_vmenu_container").set(pos=(0, 166))


# --- creador y eleccion de personaje: el cuero colgado de cadenas de WT (new_bio_bg), con la misma letra.
# En pantalla: banda del titulo en y 163, ventana del texto x 144..474, y 214..610.
def cuero(root: Node) -> None:
    m = root.at("menu")
    for k in m.kids():
        k.gone()
    m.add(sprite("wt_bio_text", "wt_bio_textbg", (820, 830), (-503, -133), 1.0))
    m.add(sprite("wt_bio", "wt_bio_bg", (820, 830), (-503, -133), 2.0))


def cuero_titulo(t: Node, text: str, pos) -> None:
    for k in t.kids():
        if k.id != qbkey(text):
            k.gone()
    t.at(text).set(dims=(300, 44), pos=pos, font=F_TITLE, rgba=[200, 190, 170, 255])


def personaje(d: dict[str, Desc]) -> None:
    r = d["character_selection"].root
    cuero(r)
    cuero_titulo(r.at("generic_menu_title"), "character_selection_item_title", (66, 59))
    r.hide("fx/Dragon_Flame_CONT", "fx/Smoke_Container")
    r.at("character_selection_barrel_cont").set(pos=(18, -58))
    i = d["character_selection_item"].root
    i.at("character_selection_item_text").set(pos=(68, 172))
    i.at("character_selection_item_text/character_selection_item_window/character_selection_item_bio").set(
        dims=(318, 100), rgba=[170, 160, 140, 255])


def creador(d: dict[str, Desc]) -> None:
    personaje(d)
    lista_emergente(d)
    r = d["generic_menu"].root
    cuero(r)
    cuero_titulo(r.at("generic_menu_title"), "generic_menu_title_text", (66, 59))
    r.hide("Smoke_Container", "Dragon_Flame_CONT")
    r.at("generic_menu_anchor/generic_menu_smenu").set(pos=(310, 234), dims=(345, 390))
    for n in ("generic_car_menu_text_item", "generic_car_hub_text_item"):
        d[n].root.at("generic_menu_smenu_textitem_text").set(font=F_DLG)
        d[n].root.hide("highlight_btn")
    d["generic_car_hub_text_item"].root.at("generic_menu_smenu_textitem_text/Value").set(pos=(506, 18.5),
                                                                                        rgba=[190, 180, 160, 255])
    d["generic_car_menu_icon_item"].root.hide("highlight_btn")


def lista_emergente(d: dict[str, Desc]) -> None:
    """Listas del creador (cara, pelo, ropa...): la tela del dialogo de WT, con el titulo en el escudo."""
    c = d["generic_list_menu"].root.at("generic_list_menu_container")
    c.add(sprite("wt_dialog", "wt_dialog_bg", (560, 450), (-54, 4), 1.5))
    c.at("Skull/proj_skull01").gone()
    dlg_titulo(c.at("Skull/Submenu_Title").set(pos=(-616, -381), dims=(210, 38)))
    i = d["generic_list_menu_item"].root
    i.at("generic_list_menu_item_text").set(font=F_DLG)
    i.hide("highlight", "rule")


# --- resultados: song_complete de WT. La banda de cuero colgada de cadenas con la cancion, el retal con los datos y el
# escenario detras. Las estrellas las pinta wt_results.q (en WT son una fila; en WoR un numero).
STAT_GREY, ORANGE = [224, 224, 224, 255], [220, 122, 5, 255]
CLEAR = [255, 255, 255, 0]


def suelto(n: Node) -> Node:
    """Columna de WoR que pasa a contenedor del tamano de la pantalla: sus hijos se colocan con posiciones propias."""
    return n.set(Type="ContainerElement", dims=(1280, 720), just=(-1, -1), pos_anchor=(-1, -1), pos=(0, 0))


def fondo_resultados(b: Node, *rest: str) -> None:
    b.at("song_summary_bg").set(texture="White", rgba=[0, 0, 0, 110])
    b.hide("song_summary_illo", "darken", *rest)


def dato(n: Node, frame: str, menu: str, value: str, caption: str, pos, w: int) -> None:
    """Un dato (numero y leyenda) centrado en pos."""
    n.set(just=(0, 0), pos_anchor=(-1, -1), pos=pos)
    f = n.at(frame).set(just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), rgba=CLEAR)
    m = f.at(menu).set(just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), internal_just=(0, 0))
    # WoR recorta la linea que no cabe (clip bottom lines) y la letra de WT es mas alta: sin cambiarlo no sale el texto
    m.at(value).set(just=(0, 0), internal_just=(0, 0), font=F_DLG, rgba=STAT_GREY, dims=(w, 54), internal_scale=(0.6, 0.6),
                    fit_height="scale down if larger")
    m.at(caption).set(just=(0, 0), internal_just=(0, 0), font=F_DLG, rgba=ORANGE, dims=(w, 32), internal_scale=(0.35, 0.35),
                      fit_height="scale down if larger")


def puntos(n: Node, pos) -> Node:
    n.set(just=(0, 0), pos_anchor=(-1, -1), pos=pos)
    b = n.at("song_summary_score_bg").set(just=(0, 0), pos_anchor=(0, 0), pos=(0, 0), rgba=CLEAR)
    b.at("score_main").set(just=(0, 0), pos_anchor=(0, 0), internal_just=(0, 0), pos=(0, 0), dims=(360, 58), font=F_DLG,
                           rgba=[247, 147, 30, 255])
    return b


def siguiente(r: Node) -> None:
    n = r.at("next_song_cont")
    n.at("next_song_text_1").set(font=F_DLG, rgba=STAT_GREY)
    n.at("next_song_text_2").set(font=F_DLG, rgba=ORANGE)


def resultados(d: dict[str, Desc]) -> None:
    estadisticas(d, "wt_res")
    r = d["song_summary_single"].root
    fondo_resultados(r.at("background"), "title_frame")
    r.hide("star")
    r.add(sprite("wt_title", "wt_res_title", (1024, 160), (0, -268), 2.0))
    r.add(sprite("wt_leather", "wt_res_leather", (800, 330), (0, -20), 1.0))
    c = suelto(r.at("stat column"))
    c.at("song_title").set(just=(0, 0), pos=(640, 104), dims=(620, 52), internal_just=(0, 0), font=F_TITLE, rgba=STAT_GREY)
    c.at("band_name").set(just=(0, 0), pos=(640, 234), dims=(560, 28), internal_just=(0, 0), font=F_DLG, rgba=ORANGE)
    puntos(c.at("points_frame"), (640, 330)).at("inst_icon_cont").set(pos=(-250, 93))
    dato(c.at("notes_hit"), "streak_frame", "streak_text", "accuracy_main", "accuracy_caption", (490, 412), 260)
    dato(c.at("note_streak"), "streak_frame", "streak_text", "streak_main", "streak_caption", (790, 412), 260)
    f = r.at("frames_l")
    f.at("career_meter/frame_anim/streak_frame").set(texture="wt_res_leather")
    f.at("career_meter/frame_anim/career_star_amount").set(font=F_DLG, rgba=STAT_GREY)
    f.at("career_meter/frame_anim/career_character_name").set(font=F_DLG, rgba=ORANGE)
    f.at("challenges").set(pos=(100, 130))
    q = f.at("challenges/challenge_frame/frame_texture_qp").set(texture="wt_res_leather", dims=(560, 164))
    q.at("gamertag_label").set(font=F_DLG, rgba=ORANGE, pos=(280, 34))
    q.at("you_rock_label").set(font=F_DLG, rgba=STAT_GREY)
    q.at("challenge_title").set(font=F_DLG, rgba=ORANGE, pos=(280, 34))
    for n, y in (("top", 14), ("mid", 14), ("bot", 24)):
        f.at(f"challenges/challenge_frame/quickplay_bonus_badge_menu_{n}").set(scale=(1.5, 1.5), pos=(0, y))
    f.at("challenges/challenge_frame/you_rock_power_challenge").set(font=F_DLG, rgba=STAT_GREY)
    f.at("GHTracks/GHTracks_frame").set(texture="wt_res_leather")
    f.at("GHTracks/GHTracks_description").set(font=F_DLG, rgba=STAT_GREY)
    siguiente(r)

    d["song_summary_multi"].mute("center_column_pos", "right_column_pos")
    r = d["song_summary_multi"].root
    fondo_resultados(r.at("background"))
    t = r.at("background/title_frame").set(texture="wt_res_title", flip_v=False, dims=(1024, 160), scale=(1, 1),
                                           pos=(0, -268))
    t.hide("title_coin", "titlebar_r")
    t.at("song_title").set(just=(0, 0), pos=(512, 92), scale=(1, 1), dims=(620, 52), internal_just=(0, 0), font=F_TITLE,
                           rgba=STAT_GREY)
    t.at("band_name").set(just=(0, 0), pos=(252, 210), dims=(520, 28), internal_just=(0, 0), font=F_DLG, rgba=ORANGE)
    r.hide("star")
    r.add(sprite("wt_leather", "wt_res_leather", (680, 320), (-260, -30), 0.5))
    c = suelto(r.at("center column"))
    puntos(c.at("points_frame"), (380, 312))
    for n, f in (("band_streak", "SCORE_STREAK"), ("band_multiplier", "notes_hit")):
        x = c.at(n)
        b = "song_summary_mainstats_bg"
        x.at(b).hide("HIGHEST_caption")
        v = "streak" if n == "band_streak" else "accuracy"
        dato(x, b, f, v + "_main", v + "_caption", (262 if v == "streak" else 498, 392), 212)
    k = r.at("right column").set(pos=(1010, 150), scale=(0.8, 0.8))
    k.at("song_summary_heading_bg").set(texture="wt_res_strip", dims=(460, 62))
    k.at("song_summary_heading_bg/stat title").set(font=F_DLG, rgba=STAT_GREY, pos=(0, 4))
    for i in (1, 2, 3, 4):
        x = k.at(f"player_stat_list/p{i}")
        x.at("song_summary_playerheading_bg/player_title_bar").at(f"p{i}_name").set(font=F_DLG)
        x.at(f"song_summary_playerStats_BG_{i}").set(texture="wt_res_leather", dims=(440, 130))
    q = r.at("qp_band_award_menu")
    q.at("frame_bot").set(texture="wt_res_leather", dims=(620, 190))
    for n in ("gamertag_label", "challenge_title"):
        q.at(n).set(font=F_DLG, rgba=ORANGE)
    q.at("you_rock_label").set(font=F_DLG, rgba=STAT_GREY)
    q.set(pos=(860, 364))
    m = r.at("award_and_career_frame/career_meter/transform_meter")
    m.at("song_summary_mainstats_bg").set(texture="wt_res_leather")
    m.at("character_name").set(font=F_DLG, rgba=ORANGE)
    m.at("career_star_amount").set(font=F_DLG, rgba=STAT_GREY)
    r.at("GHTracks/GHTracks_frame").set(texture="wt_res_leather")
    r.at("GHTracks/GHTracks_description").set(font=F_DLG, rgba=STAT_GREY)
    siguiente(r)


# --- estadisticas de la cancion: la tabla de WoR sobre el cuero de los resultados
def textos(n: Node, rgba, font: str = F_DLG, skip: tuple[str, ...] = ()) -> None:
    """Letra y color a todos los textos de una rama."""
    for k in n.kids():
        if base(k.id) not in skip:
            if k.p.get(qbkey("Type")) == qbkey("TextBlockElement"):
                k.set(font=font, rgba=rgba)
            textos(k, rgba, font, skip)


def marcadores(r: Node, row: Node) -> None:
    """player_records: igual en la sala y en las estadisticas."""
    r.at("background").set(texture="White", rgba=[0, 0, 0, 160], z_priority=0.1)
    r.at("backgrounds").gone()
    r.hide("scroll/dialog_bord_scroll")
    r.add(sprite("wt_leather", "wt_bio_bg", (1060, 560), (0, 20), 0.5))
    r.at("scroll").set(z_priority=5.0)
    r.at("data_container").set(z_priority=5.0)
    r.at("data_container/headline").set(font=F_DLG, rgba=STAT_GREY)
    r.at("data_container/gamertag").set(font=F_DLG, rgba=ORANGE)
    row.at("column_L").set(font=F_DLG, rgba=ORANGE)
    row.at("column_R").set(font=F_DLG, rgba=STAT_GREY)


DETALLES = ["song_summary_details_gh5", "song_summary_details_list_entry_gh5", "song_summary_details_song_header_gh5"]
MARCADORES = ["player_records", "player_records_row"]


def estadisticas(d: dict[str, Desc], im: str = "wt_det") -> None:
    """im: prefijo de las imagenes del pak donde va (el juego trae estas plantillas repetidas en varios)."""
    r = d["song_summary_details_gh5"].root
    r.at("paper_bg").set(texture="White", rgba=[0, 0, 0, 160])
    r.hide("frame_big", "final_scroll_bkgd_wgt", "stats_darken")
    r.add(sprite("wt_leather", im + "_leather", (1440, 620), (12, 44), 0.5))
    r.add(sprite("wt_title", im + "_title", (1024, 160), (0, -268), 0.6))
    h = r.at("band_header_container")
    h.at("title/title").set(font=F_TITLE, rgba=STAT_GREY, pos=(-104, -379), dims=(552, 52))
    r.at("song_title").set(font=F_DLG, rgba=ORANGE)
    for k in r.at("rows_and_columns").kids():
        k.set(rgba=[120, 120, 120, 150])
    textos(r.at("yellow_sub_title"), ORANGE)
    for k in r.at("gamer_tag_window/gamer_tag_container").kids():
        for x in k.kids():
            if base(x.id).startswith("gamer_tag_frame"):
                x.set(rgba=[150, 150, 150, 255])
    textos(d["song_summary_details_list_entry_gh5"].root, STAT_GREY)
    e = d["song_summary_details_song_header_gh5"].root
    textos(e.at("stuff"), ORANGE)
    for k in e.at("stuff").kids():
        k.set(fit_width="scale each line if larger")
    textos(e.at("header_stats_window"), STAT_GREY)
    marcadores(d["player_records"].root, d["player_records_row"].root)


# --- pausa: el puno de WT (pause_menu), corrido a la derecha para que la palma quede detras de las opciones de WoR
def pausa(d: Desc) -> None:
    r = d.root
    r.at("pause_menu_darken").set(rgba=[0, 0, 0, 165])      # WT deja ver el escenario
    b = r.at("pause_menu_bg_cont")
    b.add(sprite("wt_fist", "wt_pause_bg", (770, 770), (365, 0), 600.0, anchor=(0, 1), just=(0, 1)))
    b.add(sprite("wt_fist_glow", "wt_pause_glow", (770, 770), (365, 0), 601.0, anchor=(0, 1), just=(0, 1)))
    b.add(sprite("wt_fist_banner", "wt_pause_banner", (512, 256), (429, 219), 605.0))
    b.at("pause_menu_title").set(internal_just=(0, 0), pos=(418, -163), pos_anchor=(0, 1), dims=(250, 62), rot_angle=-12.0, font=F_TITLE,
                                 rgba=[64, 0, 0, 255], use_shadow=False)
    b.at("pause_menu_barrel_cont").set(just=(0, -1), pos_anchor=(0, 0), pos=(323, -155), rot_angle=-12.0)
    # lo que entra de golpe con el puno (re_wt_pause_anim en wt_dialog.q)
    for n, sitio in (("fist", "wt_fist"), ("glow", "wt_fist_glow"), ("banner", "wt_fist_banner"),
                     ("title", "pause_menu_title"), ("barrel", "pause_menu_barrel_cont")):
        d.prop(f"wt_{n}_pos", "pause_menu_bg_cont/" + sitio, "pos", "pair")
    d.prop("wt_glow_alpha", "pause_menu_bg_cont/wt_fist_glow", "alpha", "float")
    b.add(sprite("wt_song_strip", "wt_pause_strip", (580, 185), (-262, -270), 600.0))
    b.at("pause_menu_song_name").set(font=F_TITLE, rgba=[240, 226, 190, 255], pos=(-432, -272), dims=(410, 52))
    for k in r.at("menu_header_deco").kids():       # los adornos dorados de WoR asoman por detras del parche
        k.gone()
    b.at("artist_info/intro_performed").set(font=F_DLG, rgba=GREY)
    b.at("artist_info/artist_name").set(font=F_DLG, rgba=GREY)
    for box in (b.at("challenge_bg_1"), r.at("power_bg"), r.at("challenge_bg_2"), r.at("power_challenge_bg")):
        c = box.at("bg_box_pieces")
        for k in c.kids():
            k.gone()
        c.add(sprite("wt_patch", "wt_dialog_bg", (530, 430), (196, 141), 602.0))
        if box.id != qbkey("power_bg") and box.id != qbkey("power_challenge_bg"):
            t = box.at("challenge_progress")
            for k in t.kids():
                k.gone()
            x, y = t.p.get(qbkey("pos"))
            dlg_titulo(t.set(pos=(x - 25, y + 9), dims=(270, 46)))


# plantillas de ui_shared de WoR que se registran desde qb/ del tema
SHARED_DESCS = {"dialog_box_bkgd": dlg_fondo, "dialog_box_standard": dlg_aviso, "dialog_box_universal": dlg_ayuda,
                "dialog_box_universal_item_sm": dlg_ayuda_fila, "dialog_box_universal_item_lg": dlg_ayuda_fila,
                "menurow_txt_desc": menu_fila, "pause_menu": pausa}


def shared_descs(wor_data: Path, keys: dict[int, str], names: list[str], tabla: dict) -> dict[str, bytes]:
    KEYS.update(keys)
    by = {e.name: e for e in read_pak(dechnk((wor_data / "pak/ui_shared.pak.xen").read_bytes()))[0] if e.type == QB}
    out = {}
    for n in names:
        fn = tabla[n]
        d = Desc(by[qbkey("uidesc_" + n)].data)
        fn(d)
        out[n] = d.build()
    return out


# ------------------------------------------------------------------------------------------- HUD de WT
# Plantillas de z_in_game de WT (medidor de rock solo y de banda, multiplicador). Se registran desde qb/ y wt_hud.q las
# crea y las engancha a los datos de WoR. Sus imagenes van en wt_frontend.pak con el prefijo wth_: WoR ya tiene una
# "streak" distinta.
HUD_PAK = "ZONES/z_in_game.pak.xen"
HUD_DESCS = ["solo_play_rock_meter", "band_meter", "player_mult_1g"]
# las que no salen en las plantillas: las ponen los scripts
HUD_EXTRA = [f"hud_score_light_{i}{c}" for i in (0, 1, 2) for c in ("", "_blue", "_green", "_purple")] + [
    "band_hud_score_1a", "band_hud_score_2a", "band_hud_score_3a", "band_hud_score_4a", "band_hud_score_6b",
    "band_hud_score_8b", "hud_rock_tube_glow_full", "hud_rock_tube_glow_full_b", "band_HUD_bass", "band_HUD_guitar",
    "band_HUD_microphone", "band_HUD_drums", "band_HUD_bass_glow", "band_HUD_guitar_glow", "band_HUD_mic_glow",
    "band_HUD_drums_glow"]


def hud_desc(name: str, d: Desc, todas: dict[str, Desc]) -> None:
    """Lo que wt_hud.q necesita y la plantilla no trae. todas: las ya hechas."""
    if name.startswith("player_mult"):
        # el texto de racha (oculto en WT) queda para los multiplicadores sin dibujo: x5, x10, x12...
        d.root.at("note_streak").set(hiddenlocal=False, dims=(90, 44), pos=(98, 12), scale=(0.8, 0.8),
                                     font="fontgrid_text_a6", rgba=[235, 235, 235, 255])
    else:
        d.prop("wt_streak_alpha", "streak", "alpha", "float")


def hud(t) -> tuple[dict[str, bytes], dict[str, PakEntry]]:
    """(plantillas, imagenes con su nombre nuevo). t = piezas.Taller"""
    KEYS.update(t.keys)
    j = t.juego
    ren: dict[int, str] = {}
    imgs: dict[str, PakEntry] = {}
    for n in t.estilo.HUD_EXTRA:
        ren[qbkey(n)] = "wth_" + n.lower()
        imgs["wth_" + n.lower()] = j.img(n, HUD_PAK)

    def scan(n: Node) -> None:
        k = n.p.get(qbkey("texture"))
        if isinstance(k, int) and k not in ren:
            e = j.por_clave(IMG, k, HUD_PAK)
            if e is not None:               # si no esta en el HUD del juego es una de las de WoR (white, circle...)
                ren[k] = "wth_" + (base(k).lower() or f"{k:08x}")
                imgs[ren[k]] = e
        for x in n.kids():
            scan(x)

    out = {}
    for name in HUD_DESCS:
        d = Desc(t.plantilla(name, HUD_PAK))
        scan(d.root)
        t.estilo.hud_desc(name, d, out)
        out[name] = d
    res = {}
    for name, d in out.items():
        for i in d.q.items:
            replace_keys(i.value, {k: qbkey(v) for k, v in ren.items()})
        res[name] = d.build()
    return res, imgs


# pak de WoR -> (pak de WT, plantillas, funcion, imagenes de WT, imagenes de WoR que sobran)
SCREENS = {
    "pak/cas_ui.pak.xen": ("PAK/cas_ui.pak.xen", ["character_selection", "character_selection_item", "generic_menu",
                                                  "generic_car_menu_text_item", "generic_car_hub_text_item",
                                                  "generic_car_menu_icon_item", "generic_list_menu",
                                                  "generic_list_menu_item"],
                           creador, [], ["mainmenu_bg_frames"]),
    "pak/band_lobby.pak.xen": ("PAK/band_mode.pak.xen", ["band_lobby", "band_lobby_viewport",
                                                             "character_selection", "character_selection_item"] + MARCADORES, sala,
                               ["Menu_Player_bg", "Menu_Player_banner", "leader_indicator", "name_arrow_up",
                                "name_arrow_dn", "scrolling_bar_bg"],
                               ["bandlobby_bg", "paper_bg_sm", "bandlobby_bord_career"]),
    "pak/songlist.pak.xen": ("PAK/setlist.pak.xen", ["songlist", "songlist_header_desc", "songlist_item",
                                                        "songlist_options"] + MARCADORES, lista,
                             ["setlist_B_BG", "setlist_B_BG_runnerL", "setlist_B_BG_runnerR", "setlist_B_info_BG2",
                              "setlist_B_head", "setlist_B_scrollbar", "setlist_B_scrollthumb",
                              "setlist_B_list_divider_R", "song_complete_star", "song_complete_star_perfect",
                              "setlist_griffin", "setlist_popup_sm_frame", "setlist_popup_white_bkgd"],
                             ["songlist_bg_illo", "songlist_list_bg", "songlist_frame_t", "songlist_frame_l",
                              "songlist_frame_r", "songlist_frame_info", "songlist_frame_rb2",
                              "songlist_frame_tally_body", "songlist_frame_tally_cap", "songlist_heading", "songlist_menu_bg",
                              "songlist_meter_difficulty_full"]),
    "pak/fail_song.pak.xen": ("PAK/fail_song.pak.xen", ["dialog_box_alternate"], dlg_fallo, [],
                              ["dialog_fail_illo"]),
    "pak/song_breakdown.pak.xen": ("PAK/song_breakdown.pak.xen", ["song_summary_single", "song_summary_multi"] + DETALLES + MARCADORES,
                                   resultados, {"wt_res_title": "song_complete_title",
                                                "wt_res_leather": "song_complete_leather_shape",
                                                "wt_res_star": "song_complete_star",
                                                "wt_res_strip": "leather_strips_title"},
                                   ["songsummary_illo", "songsummary_bord_titlebar", "songsummary_bord_titlebar2"]),
    "pak/song_summary_details.pak.xen": ("PAK/song_breakdown.pak.xen",
                                         DETALLES + MARCADORES,
                                         estadisticas, {"wt_det_title": "song_complete_title",
                                                        "wt_det_leather": "song_complete_leather_shape"},
                                         ["bigframe_bord", "bandlobby_bg"]),
}
# plantillas de WT que van enteras en el pak
WT_DESCS = {"pak/songlist.pak.xen": ["Setlist_B_info_desc", "Setlist_B_stars"]}
# imagenes altas de las que basta la mitad de arriba (en WT pasan al bajar por la lista; aqui se mueven menos)
HALF = {"setlist_B_BG", "setlist_B_BG_runnerL", "setlist_B_BG_runnerR"}


def half_height(d: bytes) -> bytes:
    """Mitad superior de una imagen sin mipmaps: las baldosas de la 360 van por filas, asi que basta con cortar."""
    w, h = struct.unpack_from(">2H", d, 8)
    out = bytearray(d[:0x1000 + (len(d) - 0x1000) // 2])
    struct.pack_into(">H", out, 10, h // 2)
    struct.pack_into(">H", out, 16, h // 2)             # el alto va dos veces
    size = struct.unpack_from(">I", out, 0x20)[0]
    struct.pack_into(">I", out, 0x20, size // 2)
    i = out.index(bytes.fromhex("00200003"), 0x24, 0x50) + 36      # fetch constant, palabra 2: ancho-1 | (alto-1) << 13
    if struct.unpack_from(">I", out, i)[0] != (w - 1) | (h - 1) << 13:
        raise RuntimeError("cabecera de imagen inesperada")
    struct.pack_into(">I", out, i, (w - 1) | (h // 2 - 1) << 13)
    return bytes(out)


def replace_keys(v, table: dict[int, int]) -> None:
    """Cambia valores qbkey (texturas, fuentes) en toda una plantilla."""
    if isinstance(v, QbStruct):
        for m in v.members:
            if m.kind == "qbkey" and m.name in (qbkey("texture"), qbkey("font")) and m.value in table:
                m.value = table[m.value]
            else:
                replace_keys(m.value, table)
    elif isinstance(v, QbArray):
        for x in v.values:
            replace_keys(x, table)


def build_pak(rel: str, wor_data: Path, t, log: list[str]) -> bytes:
    """t = piezas.Taller: de que juego salen las imagenes."""
    wt_rel, names, fn, imgs, drop = t.estilo.SCREENS[rel]
    KEYS.update(t.keys)
    raw = (wor_data / rel).read_bytes()
    orig = dechnk(raw)
    ents, last, first = read_pak(orig)
    by = {e.name: e for e in ents if e.type == QB}
    descs = {n: Desc(by[qbkey("uidesc_" + n)].data) for n in names}
    fn(descs)
    for n, d in descs.items():
        by[qbkey("uidesc_" + n)].data = d.build()

    def short(e: PakEntry) -> str:
        return base(e.name) or base(e.fullname)

    gone = {x.lower() for x in drop}
    lost = {e.name: qbkey("White") for e in ents if e.type == IMG and short(e) in gone}
    lost |= {e.fullname: qbkey("White") for e in ents if e.type == IMG and short(e) in gone}
    ents = [e for e in ents if not (e.type == IMG and short(e) in gone)]
    if lost:      # lo que siga usando una imagen quitada (nodos ocultos, otras pantallas del pak) pasa a blanco
        for e in ents:
            if e.type == QB:
                q = QbFile(e.data)
                before = q.build()
                for i in q.items:
                    replace_keys(i.value, lost)
                after = q.build()
                if after != before:
                    e.data = after
    have = {e.name for e in ents if e.type == IMG}

    def take(kind: int, name: str) -> PakEntry:
        e = t.juego.busca(kind, name, wt_rel)
        m = next(x for x in ents if x.type == kind)
        e.ctx, e.parent, e.flags = m.ctx, m.parent, m.flags
        return e

    # Con nombre propio si otra pantalla trae la misma imagen: al descargar un pak el juego puede quedarse con la copia
    # muerta y cerrarse al pintarla (Access Violation en sub_822D8500).
    for n, old in (imgs.items() if isinstance(imgs, dict) else ((x, x) for x in imgs)):
        if qbkey(n) not in have:
            e = take(IMG, old)
            e.name = e.fullname = qbkey(t.con_prefijo(n))       # sus plantillas cambian de nombre al final (prefija_datos)
            if n in t.estilo.HALF:
                e.data = half_height(e.data)
            ents.append(e)
    for n in t.estilo.WT_DESCS.get(rel, []):
        e = take(QB, "uidesc_" + n)
        e.data = t.plantilla(n, wt_rel)
        q = QbFile(e.data)
        for i in q.items:
            replace_keys(i.value, {qbkey("fontgrid_title_a1"): qbkey(F_ROW)})
        e.data = q.build()
        if hasattr(t.estilo, "wt_desc"):
            e.data = t.estilo.wt_desc(n, e.data)
        ents.append(e)
    out = write_pak(ents, header_area=first, last=last)
    if len(read_pak(out)[0]) != len(ents):
        raise RuntimeError(f"{rel}: el pak no se lee igual")
    if len(out) > len(orig):
        raise RuntimeError(f"{rel}: crece ({len(out)} > {len(orig)})")
    log.append(f"{rel}: {', '.join(names)} con el aspecto de {t.juego.nombre}, {len(out)} bytes (original {len(orig)})")
    return chnk(out) if raw[:4] == b"CHNK" else out
