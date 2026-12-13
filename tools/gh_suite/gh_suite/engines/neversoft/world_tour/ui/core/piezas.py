"""Las piezas de una interfaz de la familia de World Tour sobre WoR, cada una independiente.

Una pieza = las plantillas e imagenes que necesita del juego (juego.Juego) + el script wt_*.q que la maneja. Si al juego
(y a su base) le falta algo, la pieza entera se queda fuera: no se escribe nada suyo, su interruptor queda a 0 y esa
pantalla sigue siendo la de WoR. Las demas no se enteran.

Un juego con un aspecto muy distinto trae lo suyo en juegos/<id>/ (ver juegos/smash_hits): sus wt_*.q sustituyen a los de
aqui con el mismo nombre, sus frontend/*.txt a los comunes y su estilo.py cambia piezas y plantillas.

Para anadir una pantalla: una funcion que reciba el Taller y una linea en PIEZAS.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[8]
for _p in (ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor", ROOT / "re-wor" / "tools", Path(__file__).resolve().parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import carga as mod_carga  # noqa: E402
import descs  # noqa: E402
import zona  # noqa: E402
from juego import CACHE, Falta, FNT, IMG, LAST, QB, SHARED, Juego, propiedades  # noqa: E402
from qb_io import QbFile, QbStruct  # noqa: E402
from wor_pak import PakEntry, chnk, compact_pak, dechnk, read_pak, write_pak  # noqa: E402
from wt_chart import qbkey  # noqa: E402

AQUI = Path(__file__).resolve().parents[1]
CONTRATO = Path(__file__).with_name("contrato.json")       # plantilla -> propiedades que usan los wt_*.q
FRONTEND_PAK = "pak/wt_frontend.pak.xen"


def propios_de(ident: str, patron: str) -> list[Path]:
    return sorted((AQUI / "juegos" / ident).glob(patron))


def fuentes_q(ident: str) -> list[Path]:
    """Los wt_*.q de un juego: los comunes (o solo los que diga SCRIPTS de su estilo), los de su grupo (PLANTILLAS_DE) y los
    que trae el juego, cada uno por encima del anterior con el mismo nombre."""
    estilo = carga_estilo(ident)
    solo = getattr(estilo, "SCRIPTS", None)
    por = {p.name: p for p in (AQUI / "templates").glob("wt_*.q") if solo is None or p.stem in solo}
    # grupos de juegos que comparten guiones (templates/plano: menu plano), por encima de los comunes
    for grupo in getattr(estilo, "PLANTILLAS_DE", ()):
        por |= {p.name: p for p in (AQUI / "templates" / grupo).glob("wt_*.q")}
    por |= {p.name: p for p in propios_de(ident, "wt_*.q")}
    return [por[n] for n in sorted(por)]


def carga_estilo(ident: str):
    """Modulo con SCREENS, SHARED_DESCS, WT_DESCS, HALF, HUD_EXTRA, hud_desc y, si las cambia, PIEZAS, NO_USA y
    wt_desc (retoca una plantilla que va entera)."""
    f = AQUI / "juegos" / ident / "estilo.py"
    if not f.is_file():
        return descs
    sp = importlib.util.spec_from_file_location(f"estilo_{ident}", f)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


# ------------------------------------------------------------------------------------------------ taller
@dataclass
class Taller:
    """Lo que comparten las piezas mientras se hace un tema. Todo se apunta aqui y se escribe al final."""
    juego: Juego
    wor: Path
    keys: dict[int, str]
    zonas: bool = True                                          # False = no volver a convertir el escenario
    archivos: dict[str, bytes] = field(default_factory=dict)    # ruta dentro del tema -> contenido
    recursos: dict[str, PakEntry] = field(default_factory=dict) # lo que va en wt_frontend.pak
    log: list[str] = field(default_factory=list)
    propios: list[str] = field(default_factory=list)            # recursos que conservan su nombre del juego
    partes: dict[str, str] = field(default_factory=dict)        # archivo -> parte (menus, hud, setlist, comun)
    contrato: dict[str, list[str]] = field(default_factory=lambda: json.loads(CONTRATO.read_text(encoding="utf-8")))
    alias: dict[str, str] = field(default_factory=dict)         # recurso -> otro con el mismo contenido
    estilo: object = None                                       # juegos/<id>/estilo.py, o descs

    def __post_init__(self) -> None:
        self.estilo = carga_estilo(self.juego.id)
        for n, props in getattr(self.estilo, "NO_USA", {}).items():     # propiedades que sus scripts no tocan
            self.contrato[n] = [p for p in self.contrato[n] if p not in props]

    def recurso(self, e: PakEntry, nombre: str) -> None:
        self.recursos[nombre] = PakEntry(e.type, 0, qbkey(nombre), qbkey(nombre), 0, 0, e.data, 4096)

    def recurso_nuevo(self, e: PakEntry, nombre: str) -> str:
        """Como recurso, pero si ya va uno igual se usa ese. Devuelve el nombre que queda."""
        igual = next((n for n, x in self.recursos.items() if x.type == e.type and x.data == e.data), None)
        if igual:
            return igual
        self.recurso(e, nombre.lower())
        return nombre.lower()

    def con_prefijo(self, nombre: str) -> str:
        return con_prefijo(nombre, self.juego.prefijo)

    def plantilla(self, nombre: str, *paks: str) -> bytes:
        return self.juego.plantilla(nombre, *paks, props=tuple(self.contrato.get(nombre, ()))).data


# ------------------------------------------------------------------------------------------------ piezas
def mayusculas(data: bytes) -> bytes:
    """La lista de WT va en mayusculas (GetUpperCaseString, que en WoR no hace nada): aqui las minusculas de la fuente
    usan el dibujo de su mayuscula. Tabla de caracteres: u16 por codigo en 0x18."""
    out = bytearray(data)
    for c in range(0x61, 0x250):
        up = chr(c).upper()
        if len(up) == 1 and up != chr(c) and out[0x18 + 2 * ord(up):0x1A + 2 * ord(up)] != bytes(2):
            out[0x18 + 2 * c:0x1A + 2 * c] = out[0x18 + 2 * ord(up):0x1A + 2 * ord(up)]
    return bytes(out)


# a6 y a6_fire: opciones sin foco y con el (letras en llamas); A11_Large: titulos; a10 y a11: lista de canciones;
# numeral_a9 y a8: HUD. WoR no las tiene y el .fnt es el mismo formato. Van en un pak propio: agrandar ui_shared cierra
# el juego al arrancar.
FUENTES = ["fontgrid_text_a6", "fontgrid_text_a6_fire", "fontgrid_text_A11_Large", "fontgrid_text_a10",
           "fontgrid_text_a11", "fontgrid_numeral_a9", "fontgrid_text_a8"]


def fuentes(t: Taller) -> None:
    for f in FUENTES:
        e = t.juego.busca(FNT, f)
        # un juego puede usar la misma letra para varias (ver [nombres] de su ficha): se guarda una vez
        igual = next((n for n, x in t.recursos.items() if x.type == FNT and x.data == e.data), None)
        if igual:
            t.alias[f] = igual
        else:
            t.recurso(e, f)
    # la del titulo se llama igual en WoR: con nombre propio
    e = PakEntry(FNT, 0, 0, 0, 0, 0, mayusculas(t.juego.fuente_global("fontgrid_title_a1")), 4096)
    t.recurso(e, "wt_title_a1")


# propiedades que los scripts de WoR cambian en sus filas -> propiedad equivalente de la plantilla
ALIAS_PROPS = {"menu_item": {"menurow_txt_item_text": "item_text", "menurow_txt_item_rgba": "text_rgba"}}


def con_props(data: bytes, aliases: dict[str, str]) -> bytes:
    """Anade a una plantilla propiedades nuevas que apuntan al mismo sitio que otras que ya tiene."""
    import copy
    q = QbFile(data)
    root = next(i.value for i in q.items if isinstance(i.value, QbStruct) and i.value.get(qbkey("props")) is not None)
    props = root.get(qbkey("props"))
    for new, old in aliases.items():
        src = [p for p in props.values if p.get(qbkey("name")) == qbkey(old)]
        if not src:
            raise RuntimeError(f"la plantilla no tiene la propiedad {old}")
        for p in src:
            c = copy.deepcopy(p)
            for m in c.members:
                if m.name == qbkey("name"):
                    m.value = qbkey(new)
                elif m.name == qbkey("visiblename"):
                    m.value = new.encode() if isinstance(m.value, bytes) else new
            props.values.append(c)
    return q.build()


def zona_convertida(t: Taller, j: Juego, pak: bytes) -> None:
    """El escenario de la ficha, en el hueco de WoR. Se guarda en .cache; la clave incluye el conversor entero."""
    c = j.f["escenario"]
    h = hashlib.sha1(pak + Path(zona.__file__).read_bytes() + c["hueco"].encode())
    for f in ("formats/animation/venue_lights.py", "formats/graphics/gh_scene.py", "containers/neversoft/wor_pak.py"):
        h.update((Path(__file__).resolve().parents[5] / f).read_bytes())
    dst = CACHE / f"zona_{j.id}_{h.hexdigest()[:16]}.bin"
    if not dst.is_file():
        data = zona.convierte(pak, c["zona"], c["hueco"], t.log)
        dst.parent.mkdir(exist_ok=True)
        for old in CACHE.glob(f"zona_{j.id}_*.bin"):
            old.unlink()
        dst.write_bytes(data)
    t.archivos[f"data/zones/{c['hueco']}.pak.xen"] = dst.read_bytes()


def escenario(t: Taller) -> None:
    """Menu principal y opciones en 3D: la zona, sus particulas y las plantillas que se dibujan en ella."""
    j = t.juego
    while True:
        c = j.f["escenario"]
        need = {int(x, 16) for x in c["superficies"].values()}
        rel = f"ZONES/{c['zona']}.pak.xen"
        pak = dechnk((j.root / rel).read_bytes()) if j.existe(rel) else None
        if pak is not None and need <= zona.superficies(pak):
            break
        motivo = "no existe" if pak is None else "no tiene las pantallas donde se dibujan los menus"
        if j.base is None:
            raise Falta(f"escenario {c['zona']}: {motivo}")
        t.juego.prestado[f"escenario {c['zona']} ({motivo})"] = j.base.nombre
        j = j.base
    # los scripts usan las superficies y las camaras del escenario que se queda, sea de quien sea
    t.juego.f["escenario"], t.juego.f["camaras"] = c, j.f["camaras"]
    if t.zonas:
        zona_convertida(t, j, pak)
    for n in c["particulas"]:
        t.archivos[f"qb/{n}.qb.xen"] = j.qb_global(n)
    for n in c["plantillas"]:
        data = t.plantilla(n, "ZONES/z_frontend.pak.xen")
        t.archivos[f"qb/uidesc_{n}.qb.xen"] = con_props(data, ALIAS_PROPS[n]) if n in ALIAS_PROPS else data


def entrada(t: Taller) -> None:
    for n in ("boot_copyright_bg_1", "boot_copyright_bg_2"):
        t.recurso(t.juego.img(n, SHARED), n)


def _compartidas(t: Taller, imgs: dict[str, tuple[str, str]], plantillas: list[str]) -> None:
    for nuevo, (pak, nombre) in imgs.items():
        t.recurso(t.juego.img(nombre, pak), nuevo)
    for n, data in descs.shared_descs(t.wor, t.keys, plantillas, t.estilo.SHARED_DESCS).items():
        t.archivos[f"qb/uidesc_{n}.qb.xen"] = data


def dialogos(t: Taller) -> None:
    _compartidas(t, {"wt_dialog_bg": (SHARED, "dialog_bg"), "wt_dialog_bg_menu": (SHARED, "dialog_bg_menu")},
                 ["dialog_box_bkgd", "dialog_box_standard", "dialog_box_universal", "dialog_box_universal_item_sm",
                  "dialog_box_universal_item_lg", "menurow_txt_desc"])


def pausa(t: Taller) -> None:
    _compartidas(t, {"wt_pause_bg": (SHARED, "menu_pause_bg"), "wt_pause_glow": (SHARED, "menu_pause_bg_overlay"),
                     "wt_pause_banner": (SHARED, "menu_pause_frame_banner"),
                     "wt_pause_strip": (SHARED, "generic_title_bg")}, ["pause_menu"])


def _pantalla(*rels: str, recursos: dict[str, tuple[str, str]] | None = None) -> Callable[[Taller], None]:
    """Pantalla 2D de WoR con las plantillas cambiadas dentro de su propio pak (descs.SCREENS)."""
    def fn(t: Taller) -> None:
        for nuevo, (pak, nombre) in (recursos or {}).items():
            t.recurso(t.juego.img(nombre, pak), nuevo)
        for rel in rels:
            t.archivos["data/" + rel] = descs.build_pak(rel, t.wor, t, t.log)
    return fn


CUERO = {"wt_bio_bg": ("PAK/cas_ui.pak.xen", "new_bio_bg"), "wt_bio_textbg": ("PAK/cas_ui.pak.xen", "new_bio_textbg")}


def carga(t: Taller) -> None:
    t.archivos.update(mod_carga.construye(t.juego))


def hud(t: Taller) -> None:
    plantillas, imgs = descs.hud(t)
    for n, data in plantillas.items():
        t.archivos[f"qb/uidesc_{n}.qb.xen"] = data
    for n, e in imgs.items():
        t.recurso(e, n)


# ------------------------------------------------------------------ plantillas propias enteras (titulo y victoria)
# Van con otro nombre (<prefijo>_song_intro...): la de WoR sigue en ui_shared para los demas temas. Sus imagenes y
# letras van al pak del tema; las que WoR ya tiene en ui_shared se quedan como estan.
_WOR_IMGS: set[int] = set()


def _imgs_de_wor(wor: Path) -> set[int]:
    if not _WOR_IMGS:
        _WOR_IMGS.update(e.name for e in read_pak(dechnk((wor / "pak/ui_shared.pak.xen").read_bytes()))[0] if e.type == IMG)
    return _WOR_IMGS


def _letra(t: Taller, k: int) -> int:
    """Letra de una plantilla propia: la del tema si ya va (FUENTES, wt_title_a1), si no la del juego con nombre wt_."""
    nombre = t.keys.get(k, "").replace("\\", "/").split("/")[-1].split(".")[0]
    if not nombre:
        return k
    if nombre.lower() == "fontgrid_title_a1":
        return qbkey("wt_title_a1")
    if any(qbkey(n) == k for n in (*t.recursos, *t.alias)):
        return k
    e = t.juego.busca(FNT, nombre)
    igual = next((n for n, x in t.recursos.items() if x.type == FNT and x.data == e.data), None)
    if igual:
        return qbkey(igual)
    nuevo = "wt_" + nombre.lower()
    t.recurso(e, nuevo)
    return qbkey(nuevo)


def desc_propia(t: Taller, nombre: str, paks: tuple[str, ...], nuevo: str, props: tuple[str, ...] = ()) -> None:
    """uidesc_<nombre> del propio juego (no de su base) como qb/uidesc_<nuevo con prefijo>. Las plantillas que lleva
    dentro (descinterface) van igual, con nombre wt_<suyo>."""
    descs.KEYS.update(t.keys)
    e = t.juego.propio(QB, "uidesc_" + nombre, *paks)
    if e is None:
        raise Falta(f"plantilla {nombre}")
    tiene = propiedades(e.data)
    malas = [p for p in props if p not in tiene]
    if malas:
        raise Falta(f"plantilla {nombre} sin {', '.join(malas)}")
    d = descs.Desc(e.data)
    final = t.con_prefijo(nuevo)
    d.q.items = [i for i in d.q.items if i.name == qbkey("uidesc_" + nombre)]
    d.q.items[0].name = qbkey("uidesc_" + final)
    wor = _imgs_de_wor(t.wor)
    corto = nuevo.removeprefix("wt_")

    def scan(n: descs.Node) -> None:
        tex = n.p.get(qbkey("texture"))
        if isinstance(tex, int) and tex not in wor:
            img = next((x for pk in (*paks, SHARED) if (x := t.juego.por_clave(IMG, tex, pk)) is not None), None)
            if img is None:
                t.log.append(f"  {nombre}: imagen {t.keys.get(tex, f'{tex:08x}')} no esta en el juego")
            else:
                n.set(texture=t.recurso_nuevo(img, f"wt_{corto}_{descs.base(tex) or f'{tex:08x}'}"))
        f = n.p.get(qbkey("font"))
        if isinstance(f, int):
            n.set(font=_letra(t, f))
        if n.p.get(qbkey("Type")) == qbkey("descinterface"):
            m = next(m for m in n.p.members if m.name == qbkey("desc"))
            sub = m.value.decode() if isinstance(m.value, bytes) else t.keys.get(m.value, "")
            desc_propia(t, sub, paks, "wt_" + sub.lower())
            m.value = t.con_prefijo("wt_" + sub.lower()).encode() if isinstance(m.value, bytes) else qbkey(t.con_prefijo("wt_" + sub.lower()))
        for x in n.kids():
            scan(x)

    scan(d.root)
    t.archivos[f"qb/uidesc_{final}.qb.xen"] = d.build()


def _con_script(t: Taller, script: str) -> None:
    if script not in {p.stem for p in fuentes_q(t.juego.id)}:
        raise Falta(f"{script}.q (este juego no usa los scripts comunes)")


def titulo(t: Taller) -> None:
    """Artista y titulo al empezar la cancion (wt_intro.q)."""
    _con_script(t, "wt_intro")
    desc_propia(t, "song_intro", (SHARED,), "wt_song_intro",
                ("intro_title_text", "intro_artist_text", "intro_performed_text"))


# lo que mueve cada animacion de victoria (wt_victoria.q, re_wt_anim_<estilo>); [victoria] estilo de la ficha
VICTORIA = {"manos": ("hand_of_god_1_rot_angle", "hand_of_god_2_rot_angle", "hand_of_god_1_alpha", "hand_of_god_2_alpha"),
            "alas": ("Wings_YouRock_scale", "Wings_YouRock_alpha", "yourock_text", "BlastedWings_alpha"),
            "brazo": ("arm_pos", "arm_rot_angle", "orange_borders_scale", "text_text", "left_rope_pos", "right_rope_pos"),
            # Van Halen: la suya, en juegos/van_halen/wt_victoria_juego.q
            "pancartas": ("background_01_scale", "YR_bg_top_alpha", "you_rock_master_alpha", "text_text")}


def victoria(t: Taller) -> None:
    """Animacion al ganar la cancion (YOU ROCK)."""
    _con_script(t, "wt_victoria")
    estilo = t.juego.f.get("victoria", {}).get("estilo", "")
    if estilo not in VICTORIA:
        raise Falta(f"animacion de victoria ({estilo or 'sin estilo en la ficha'})")
    desc_propia(t, "you_rock", (descs.HUD_PAK,), "wt_you_rock", VICTORIA[estilo])


# imagen de ui_shared de WoR -> (pak, imagen del juego). Se cambian en su sitio: las usan todas las pantallas
ICONOS = {f"icon_difficulty_{d}": (SHARED, f"icon_difficulty_{d}") for d in ("beginner", "easy", "medium", "hard", "expert")} | {
    n: (SHARED, n) for n in ("mixer_icon_guitar", "mixer_icon_bass", "mixer_icon_drums", "mixer_icon_vox",
                             "options_controller_check", "options_controller_x", "load_record")} | {
    "icon_guitar_fill": ("PAK/online_lobby.pak.xen", "Logo_Guitar_GrayScale"),
    "icon_bass_fill": ("PAK/online_lobby.pak.xen", "Logo_Bass_GrayScale"),
    "icon_drum_fill": ("PAK/online_lobby.pak.xen", "Logo_Drum_GrayScale"),
    "icon_vocals_fill": ("PAK/online_lobby.pak.xen", "Logo_Vocal_GrayScale"),
    "icon_leader": ("PAK/band_mode.pak.xen", "leader_indicator"),
    "data_settings_checkmark": (SHARED, "options_controller_check"),
    "scroll_thumb_wgt": (SHARED, "scrollbar_thumb"),
    "mainmenu_wgt_barrel_arrow": (SHARED, "list_arrow"),
    "dropdown_arrow": (SHARED, "list_arrow")}


def dorado(img: bytes) -> bytes:
    """La misma imagen en oro. DXT5 de Xbox 360: en cada bloque de 16 bytes los dos colores (565) estan en 8 y 10; como
    solo se tocan ellos da igual el orden de los bloques."""
    out = bytearray(img)
    for o in range(0x1000, len(out) - 15, 16):
        for c in (o + 8, o + 10):
            v = struct.unpack_from(">H", out, c)[0]
            lum = min(1.0, ((v >> 11) / 31 * 0.3 + (v >> 5 & 63) / 63 * 0.6 + (v & 31) / 31 * 0.1) * 1.1)
            r, g, b = lum ** 0.6, lum ** 0.95 * 0.86, lum ** 1.8 * 0.5
            struct.pack_into(">H", out, c, round(r * 31) << 11 | round(g * 63) << 5 | round(b * 31))
    return bytes(out)


def iconos(t: Taller) -> None:
    """ui_shared no puede crecer (cierra el juego al arrancar): solo entran imagenes que no ocupen mas que la de WoR."""
    raw = (t.wor / "pak/ui_shared.pak.xen").read_bytes()
    orig = dechnk(raw)
    por = {e.name: e for e in read_pak(orig)[0] if e.type == IMG}
    nuevas = {n: t.juego.img(de, pak).data for n, (pak, de) in ICONOS.items()}
    plus = t.juego.propio(IMG, "icon_difficulty_expert_plus", SHARED)       # World Tour no tiene Experto+
    nuevas["icon_difficulty_expert_plus"] = plus.data if plus else dorado(nuevas["icon_difficulty_expert"])
    cambia = {}
    for n, data in nuevas.items():
        e = por[qbkey(n)]
        if len(data) > len(e.data):
            t.log.append(f"  icono {n}: ocupa mas que el de WoR, se queda el de WoR")
            continue
        cambia[e.fullname] = data
    pak = compact_pak(orig, cambia)
    if len(pak) > len(orig):
        raise RuntimeError(f"ui_shared no cabe en su tamano ({len(pak)} > {len(orig)})")
    t.archivos["data/pak/ui_shared.pak.xen"] = chnk(pak) if raw[:4] == b"CHNK" else pak


@dataclass
class Pieza:
    titulo: str
    haz: Callable[[Taller], None]
    scripts: tuple[str, ...] = ()           # wt_*.q que solo tienen sentido con ella
    apaga: tuple[str, ...] = ()             # interruptores (int) que quedan a 0 sin ella
    necesita: tuple[str, ...] = ()
    parte: str = "menus"                    # con que opcion de Options > Visual se elige


PARTES = ("menus", "hud", "setlist")        # las opciones de Options > Visual; "comun" se carga con cualquiera
SCRIPTS_COMUNES = ("wt_comun",)


PIEZAS: dict[str, Pieza] = {
    "fuentes": Pieza("Letras", fuentes, apaga=("re_wt_use_wt_fonts",)),
    "escenario": Pieza("Menu principal y opciones", escenario, apaga=("re_wt_menu_enable", "re_wt_shell"),
                       necesita=("fuentes",)),
    "entrada": Pieza("Pantalla de entrada", entrada, ("wt_boot",), necesita=("fuentes",)),
    "dialogos": Pieza("Avisos y ayudas", dialogos, apaga=("re_wt_dialog",), necesita=("fuentes",)),
    "pausa": Pieza("Pausa", pausa, necesita=("fuentes", "dialogos")),
    "iconos": Pieza("Iconos de dificultad, instrumentos y menus", iconos),
    "carga": Pieza("Pantalla de carga", carga, ("wt_loading",)),
    "creador": Pieza("Eleccion y creador de rockero", _pantalla("pak/cas_ui.pak.xen", recursos=CUERO), ("wt_creator",),
                     necesita=("fuentes", "dialogos")),
    "sala": Pieza("Sala de banda", _pantalla("pak/band_lobby.pak.xen", recursos=CUERO), ("wt_lobby", "wt_sala_columna"),
                  necesita=("fuentes", "escenario", "dialogos")),
    "lista": Pieza("Lista de canciones", _pantalla("pak/songlist.pak.xen", recursos=CUERO), ("wt_setlist", "wt_lista_iconos"),
                   necesita=("fuentes",),
                   parte="setlist"),
    "fallo": Pieza("Cancion no superada",
                   _pantalla("pak/fail_song.pak.xen",
                             recursos={"wt_dialog_fail_bg": ("PAK/fail_song.pak.xen", "dialog_fail_BG")}),
                   necesita=("fuentes", "dialogos")),
    "resultados": Pieza("Resultados", _pantalla("pak/song_breakdown.pak.xen", recursos=CUERO), ("wt_results",),
                        necesita=("fuentes",)),
    "estadisticas": Pieza("Estadisticas y marcadores", _pantalla("pak/song_summary_details.pak.xen", recursos=CUERO),
                          necesita=("fuentes",)),
    "hud": Pieza("Medidores durante la cancion", hud, ("wt_hud", "wt_hud_caja"), necesita=("fuentes",), parte="hud"),
    "titulo": Pieza("Titulo al empezar la cancion", titulo, ("wt_intro",), necesita=("fuentes",), parte="hud"),
    "victoria": Pieza("Animacion al ganar la cancion", victoria, ("wt_victoria", "wt_victoria_juego"), necesita=("fuentes",), parte="hud"),
}


# ------------------------------------------------------------------------------------------------ scripts
MARCA = re.compile(r"@([\w.]+)@")
GLOBAL = re.compile(r"^(int|float|name)\s+(\w+)\s*=\s*([^\s/]+)", re.M)


def rellena(src: str, f: dict, donde: str) -> str:
    """Cambia @seccion.clave@ por el valor de la ficha del juego."""
    def val(m: re.Match) -> str:
        v = f
        for k in m[1].split("."):
            if not isinstance(v, dict) or k not in v:
                raise RuntimeError(f"{donde}: la ficha no tiene {m[1]}")
            v = v[k]
        return "(" + ", ".join(repr(float(x)) for x in v) + ")" \
            if isinstance(v, list) else str(v)
    return MARCA.sub(val, src)


def idiomas(j: Juego) -> None:
    """[idiomas] de la ficha: clave de un texto del disco -> lista con ese texto en los cinco idiomas de WoR."""
    for n, clave in j.f.get("idiomas", {}).items():
        if clave and not clave.startswith("["):
            de = j
            while True:
                try:
                    out = mod_carga.en_idiomas(de, clave)
                    break
                except Falta:
                    if de.base is None:
                        raise
                    de = de.base
            j.f["idiomas"][n] = "[ " + " ".join(f'w"{x}"' for x in out) + " ]"


def scripts(t: Taller, hechas: set[str]) -> None:
    """wt_*.q -> qb/. Los de una pieza que falta no se compilan; sus globales quedan definidas y apagadas."""
    import qbc
    idiomas(t.juego)
    fuera = {s for n, p in PIEZAS.items() if n not in hechas for s in p.scripts}
    apagados = {x for n, p in PIEZAS.items() if n not in hechas for x in p.apaga}
    restos = []
    parte = {s: p.parte for p in PIEZAS.values() for s in p.scripts} | {s: "comun" for s in SCRIPTS_COMUNES}
    for src in fuentes_q(t.juego.id):
        txt = src.read_text(encoding="utf-8")
        if src.stem not in fuera:
            txt = rellena(txt, t.juego.f, src.name)
        else:
            restos += [f"{k} {n} = {'none' if k == 'name' else '0.0' if k == 'float' else '0'}"
                       for k, n, _v in GLOBAL.findall(txt)]
            continue
        for x in apagados:
            txt = re.sub(rf"^(int\s+{x}\s*=\s*)\d+", r"\g<1>0", txt, flags=re.M)
        nombre = con_prefijo(src.stem, t.juego.prefijo)
        rel = f"qb/{nombre}.qb.xen"
        t.archivos[rel] = qbc.compile_source(prefija_texto(txt, t), nombre + ".q")[0]
        t.partes[rel] = parte.get(src.stem, "menus")
    if restos:
        nombre = con_prefijo("wt_apagado", t.juego.prefijo)
        t.archivos[f"qb/{nombre}.qb.xen"] = qbc.compile_source(prefija_texto("\n".join(restos) + "\n", t), nombre + ".q")[0]
        t.partes[f"qb/{nombre}.qb.xen"] = "comun"


# ------------------------------------------------------------------------------------------------ prefijo
# Dos temas pueden estar cargados a la vez (los menus de uno y el HUD de otro). Aqui todo se llama wt_* / re_wt_*; al
# escribir el tema de otro juego esos nombres, y los de las imagenes y fuentes que aporta, pasan a llevar su prefijo.
PROPIO = re.compile(r"\b(re_)?wt_(?=\w)")


def con_prefijo(s: str, prefijo: str) -> str:
    return s if prefijo == "wt" else PROPIO.sub(lambda m: f"{m[1] or ''}{prefijo}_", s)


def ajenos(t: Taller) -> list[str]:
    """Recursos de wt_frontend que conservan su nombre del juego (fontgrid_text_a6...)."""
    return sorted((n for n in (*t.recursos, *t.alias) if not n.startswith(("wt_", t.juego.prefijo + "_"))), key=len, reverse=True)


def prefija_texto(txt: str, t: Taller) -> str:
    if t.juego.prefijo == "wt":
        return txt
    for n in ajenos(t):
        txt = re.sub(rf"\b{re.escape(n)}\b", f"{t.juego.prefijo}_{t.alias.get(n, n)}", txt, flags=re.I)
    return con_prefijo(txt, t.juego.prefijo)


def prefija_datos(t: Taller) -> None:
    """Los mismos nombres dentro de las plantillas ya hechas (claves de 4 bytes alineadas)."""
    p = t.juego.prefijo
    if p == "wt":
        return
    palabras = {m for f in (*fuentes_q(t.juego.id), Path(__file__).with_name("descs.py"), Path(__file__),
                            *propios_de(t.juego.id, "estilo.py"))
                for m in re.findall(r"\b(?:re_)?wt_\w+", f.read_text(encoding="utf-8"))} | set(t.recursos) | set(t.alias)
    nuevo = {n: n if n.startswith(p + "_") else con_prefijo(n, p) if PROPIO.match(n) else f"{p}_{t.alias.get(n, n)}"
             for n in palabras}
    # las plantillas que van enteras piden las letras del juego por su nombre de alli
    for f in FUENTES:
        if f in nuevo:
            nuevo |= {n: nuevo[f] for n in t.juego.nombres(f) if n not in nuevo}
    claves = {struct.pack(">I", qbkey(a)): struct.pack(">I", qbkey(b)) for a, b in nuevo.items()}

    def cambia(d: bytes) -> bytes:
        out = bytearray(d)
        for i in range(0, len(out) - 3, 4):
            if (b := claves.get(bytes(out[i:i + 4]))) is not None:
                out[i:i + 4] = b
        return bytes(out)

    for rel, data in t.archivos.items():
        if rel.startswith("qb/uidesc_"):
            t.archivos[rel] = cambia(data)
        elif rel.startswith("data/pak/") and "ui_shared" not in rel:
            orig = dechnk(data)
            pak = compact_pak(orig, {e.fullname: cambia(e.data) for e in read_pak(orig)[0] if e.type == qbkey(".qb")})
            t.archivos[rel] = chnk(pak) if data[:4] == b"CHNK" else pak
    t.recursos = {nuevo[n]: PakEntry(e.type, 0, qbkey(nuevo[n]), qbkey(nuevo[n]), 0, 0, e.data, 4096)
                  for n, e in t.recursos.items()}


def actualiza_contrato(j: Juego) -> None:
    """Con World Tour como origen: que propiedades de sus plantillas usan los wt_*.q."""
    # la ficha tambien lleva trozos de script ([lista], [aviso]...)
    palabras = {w.lower() for p in (*(AQUI / "templates").glob("wt_*.q"), AQUI / "juegos" / f"{j.id}.toml") for w in re.findall(r"\w+", p.read_text(encoding="utf-8"))
                if "_" in w} - {"title_text"}       # etiqueta de songlist_options (WoR), no propiedad
    sitios = {descs.HUD_PAK: descs.HUD_DESCS, "ZONES/z_frontend.pak.xen": j.f["escenario"]["plantillas"],
              **{descs.SCREENS[r][0]: v for r, v in descs.WT_DESCS.items()}}
    new = {}
    for pak, nombres in sitios.items():
        for n in nombres:
            tiene = propiedades(j.plantilla(n, pak).data)
            new[n] = sorted(w for w in palabras if w in tiene)
    if not CONTRATO.is_file() or json.loads(CONTRATO.read_text(encoding="utf-8")) != new:
        CONTRATO.write_text(json.dumps(new, indent=1) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------------------------------ tema
def construye(t: Taller, elegidas: list[str] | None = None) -> dict[str, str]:
    """Hace las piezas. Devuelve pieza -> '' (hecha) o el motivo por el que no."""
    estado: dict[str, str] = {}
    for n, p in PIEZAS.items():
        if elegidas and n not in elegidas:
            estado[n] = "no elegida"
            continue
        malas = [PIEZAS[x].titulo for x in p.necesita if estado.get(x)]
        if malas:
            estado[n] = "necesita: " + ", ".join(malas)
            continue
        copia = dict(t.archivos), dict(t.recursos), dict(t.alias)
        try:
            getattr(t.estilo, "PIEZAS", {}).get(n, p.haz)(t)
            estado[n] = ""
            t.partes |= {r: p.parte for r in t.archivos if r not in copia[0] and r not in t.partes}
        except Falta as ex:
            t.archivos, t.recursos, t.alias = copia
            estado[n] = f"falta {ex}"
    scripts(t, {n for n, e in estado.items() if not e})
    t.propios = ajenos(t)
    prefija_datos(t)
    # sin comprimir y con las claves .last de WoR: lo carga wt_comun.q con LoadPak
    pak = "data/" + con_prefijo(FRONTEND_PAK, t.juego.prefijo)
    t.partes[pak] = "comun"
    t.archivos[pak] = write_pak(list(t.recursos.values()),
                                                   last=PakEntry(LAST, 0, 0x897ABB4A, 0x6AF98ED1, 0, 0, b""))
    return estado


def escribe(t: Taller, out: Path) -> None:
    """Vuelca el tema. Lo que ya no se genera se borra, menos frontend/ (esas pantallas las edita el usuario)."""
    for rel, data in t.archivos.items():
        dst = out / rel
        if not dst.is_file() or dst.read_bytes() != data:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
    nuevos = {(out / r).resolve() for r in t.archivos}
    for d in ("qb", "data", "carga"):
        for f in (out / d).rglob("*"):
            if f.is_file() and f.resolve() not in nuevos and not (d == "data" and "zones" in f.parts and not t.zonas):
                f.unlink()
    for src in propios_de(t.juego.id, "frontend/*.txt") or sorted((AQUI / "templates" / "frontend").glob("*.txt")):
        dst = out / "frontend" / src.name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    # Compilar frontend/*.txt al exportar para que el tema sea autocontenido en re-wor/mods/ui/ sin depender de otra copia
    fe_dir = out / "frontend"
    if fe_dir.is_dir() and any(fe_dir.glob("*.txt")):
        from gh_suite.engines.neversoft.world_tour.ui.compiler.frontend import build_dir
        gen = build_dir(fe_dir, t.juego.prefijo, tuple(t.propios))
        for rel, data in gen.items():
            dst = out / rel
            if not dst.is_file() or dst.read_bytes() != data:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
        gen_abs = {(out / rel).resolve() for rel in gen}
        for old in (out / "qb").glob("frontend_*.qb.xen"):
            if old.resolve() not in gen_abs:
                old.unlink()
    f = t.juego.f

    def lista(nombres) -> str:
        return "[" + ", ".join(f'"{n}"' for n in sorted(nombres)) + "]"

    partes = {p: [r for r, x in t.partes.items() if x == p and r in t.archivos] for p in ("comun", *PARTES)}
    tiene = [p for p in PARTES if partes[p]]
    (out / "mod.toml").write_text(
        f'name = "{f["nombre"]} - interfaz"\nauthor = "tools/port_gh_ui.py"\nversion = "1.0"\ntype = "ui"\n'
        f'description = "Menus, sala, lista de canciones, pausa, resultados y medidores de {f["nombre"]}."\n\n'
        '# Se elige por partes en el juego (Options > Visual). Lo que no este en ninguna lista va con "menus".\n'
        f'[interfaz]\nnombre = "{f["nombre"]}"\nprefijo = "{t.juego.prefijo}"\npartes = {lista(tiene)}\n'
        f'propios = {lista(t.propios)}\n'
        + "".join(f"{p} = {lista(partes[p])}\n" for p in ("comun", "hud", "setlist")),
        encoding="utf-8")


# formato de una imagen, para el inventario
def medidas(e: PakEntry) -> str:
    return "%dx%d" % struct.unpack_from(">2H", e.data, 8) if e.type == IMG else f"{len(e.data)} bytes"
