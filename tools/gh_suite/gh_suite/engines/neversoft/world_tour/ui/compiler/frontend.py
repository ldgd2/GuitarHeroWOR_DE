"""Pantallas de interfaz definidas en archivos de texto -> script QB del tema.

Cada tema de interfaz (pak/mods/ui/<tema>/) puede llevar una carpeta frontend/ con un .txt por pantalla.
universal_mod_converter.install_ui_themes los compila al instalar el tema en re-wor/mods/ui/<tema>/qb/,
asi que basta con editar el .txt y volver a abrir el juego con run_game.bat.

Formato (lineas 'clave = valor', '#' comenta, secciones [pantalla] y una [opcion] por boton):

    [pantalla]
    nombre      = tocar                   # nombre de la pantalla (mainmenu = la que abre el menu principal)
    padre       = mainmenu                # a donde vuelve el boton rojo (sin padre: no hay 'atras')
    titulo      = qs 0xffb0c002           # titulo arriba de la pantalla 3D (opcional)
    titulo_pos  = 640 60
    inicio      = 640 160                 # posicion de la primera opcion que no lleve pos
    paso        = 0 90                    # distancia entre opciones sin pos
    fuente      = fontgrid_title_a1
    escala      = 1.0                     # escala del texto
    color       = 200 200 200 250
    color_foco  = 255 186 40 255
    fuente_foco = fontgrid_text_a6_fire   # fuente con el foco (WT: letras en llamas)
    escala_opcion = 0.9 1.6               # escala del contenedor de cada opcion: <s> o <x> <y>
    superficie  = guitarrista             # donde se dibuja (como WT): principal (pantalla grande del escenario),
                                          # guitarrista, bateria o bajista (la espalda de ese rockero)
    camara      = opciones                # camara de WT: principal, opciones, mano_a_mano o descargas

    [opcion]
    texto       = qs 0x0f9f249e           # texto del juego por su clave (sale en el idioma del juego)
    #texto      = "CARRERA"               # o texto fijo
    #texto      = "BACKSTAGE" | "CAMERINO" | "COULISSES" | "BACKSTAGE" | "BACKSTAGE"     # o en, es, fr, de, it
    ayuda       = "..."                   # opcional, como texto: la frase de la opcion elegida (si el juego la ensena)
    pos         = 480 100                 # opcional: posicion en la pantalla (1280x720)
    elegir      = main_menu_select_career lobby_mode = career   # pantalla de WoR: script y parametros
    #abrir      = crear                   # o submenu: otra pantalla de frontend/ en la misma pantalla 3D
    zona_wor    = si                      # devolver la zona de WoR antes (pantallas con escenario propio)
    solo_debug  = si                      # solo con los menus de depuracion activos

Cada pantalla genera qb/frontend_<nombre>.qb.xen y todas juntas qb/frontend__indice.qb.xen
(re_fe_build_screen / re_fe_parent, que usa re_wt_show_screen de wt_ui.q).

Los textos de WoR y sus claves estan en pak/mods/ui/_textos_wor/*.txt (tools/wt_ui/extraer_textos_wor.py).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[8]
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# deben coincidir con re_wt_surface_texture y re_wt_cam_params de wt_ui.q
SURFACES = ("principal", "guitarrista", "bateria", "bajista")
CAMERAS = ("principal", "opciones", "mano_a_mano", "descargas")


class FrontendError(ValueError):
    pass


def _rgba(v: str, where: str) -> str:
    p = v.split()
    if len(p) != 4 or not all(x.isdigit() and int(x) <= 255 for x in p):
        raise FrontendError(f"{where}: color '{v}' (hacen falta 4 numeros de 0 a 255)")
    return "[ " + " ".join(p) + " ]"


def _yes(v: str) -> bool:
    return v.strip().lower() in ("si", "sí", "1", "true", "yes")


def _text(v: str, where: str) -> str:
    m = re.fullmatch(r"qs\s*[:(]?\s*(?:0x)?([0-9a-fA-F]{1,8})\s*\)?", v.strip())
    if m:
        return f"qs(0x{int(m.group(1), 16):08x})"
    m = re.fullmatch(r'"(.*)"', v.strip())
    if not m:
        raise FrontendError(f"{where}: texto '{v}' (usa qs 0xCLAVE o \"TEXTO\")")
    out = []
    for ch in m.group(1):
        o = ord(ch)
        if ch in '"\\':
            out.append("\\" + ch)
        elif 32 <= o < 127:
            out.append(ch)
        elif o < 256:
            out.append(f"\\x{o:02x}")
        else:
            raise FrontendError(f"{where}: caracter '{ch}' no soportado en texto fijo")
    return 'w"' + "".join(out) + '"'


def _texts(v: str, where: str) -> tuple[list[str], str]:
    """(lineas que lo preparan, valor). Cinco textos separados por '|' = uno por idioma del juego (re_lang_boot)."""
    partes = re.findall(r'"[^"]*"', v)
    if len(partes) < 2:
        return [], _text(v, where)
    if len(partes) != 5:
        raise FrontendError(f"{where}: hacen falta cinco textos (en | es | fr | de | it)")
    return ["    idiomas = [ " + " ".join(_text(p, where) for p in partes) + " ]",
            "    idioma = (<idiomas> [ ($re_lang_boot) ])"], "<idioma>"


def _strip_comment(s: str) -> str:
    """Quita lo que va desde '#' (fuera de comillas)."""
    quoted = False
    for i, ch in enumerate(s):
        if ch == '"':
            quoted = not quoted
        elif ch == "#" and not quoted:
            return s[:i]
    return s


def parse(src: str, name: str) -> tuple[dict, list[dict]]:
    screen: dict = {}
    items: list[dict] = []
    cur = None
    for n, raw in enumerate(src.splitlines(), 1):
        line = _strip_comment(raw).strip()
        if not line:
            continue
        where = f"{name}:{n}"
        if line.lower() == "[pantalla]":
            cur = screen
            continue
        if line.lower() == "[opcion]":
            cur = {"_line": where}
            items.append(cur)
            continue
        if "=" not in line or cur is None:
            raise FrontendError(f"{where}: linea no valida '{raw.strip()}'")
        k, v = (x.strip() for x in line.split("=", 1))
        cur[k.lower()] = (v, where)
    return screen, items


def _num2(v: str, where: str) -> tuple[str, str]:
    p = v.replace(",", " ").split()
    if len(p) != 2 or not all(re.fullmatch(r"-?\d+(\.\d+)?", x) for x in p):
        raise FrontendError(f"{where}: '{v}' (dos numeros: x y)")
    return p[0], p[1]


def generate(src: str, name: str) -> tuple[str, str, str]:
    """Texto de la pantalla -> (nombre, pantalla padre o '', codigo .q).

    Genera re_fe_<nombre>_build (crea las opciones en current_menu), _choose (lo llama el boton: lanza _do aparte,
    porque elegir puede destruir el menu y con el el script del boton), _do, _focus y _unfocus."""
    screen, items = parse(src, name)
    if "nombre" not in screen:
        raise FrontendError(f"{name}: falta [pantalla] nombre = ...")
    sname, where = screen["nombre"]
    if not IDENT.match(sname):
        raise FrontendError(f"{where}: nombre '{sname}' no valido")
    if not items:
        raise FrontendError(f"{name}: no hay ninguna [opcion]")
    parent = screen.get("padre", ("", ""))[0]
    if parent and not IDENT.match(parent):
        raise FrontendError(f"{screen['padre'][1]}: padre '{parent}' no valido")
    font = screen.get("fuente", ("fontgrid_title_a1", ""))[0]
    if not IDENT.match(font):
        raise FrontendError(f"{name}: fuente '{font}' no valida")
    scale = float(screen.get("escala", ("1.0", ""))[0])
    color = _rgba(*screen.get("color", ("200 200 200 250", name)))
    focus = _rgba(*screen.get("color_foco", ("255 186 40 255", name)))
    font_focus = screen.get("fuente_foco", (font, ""))[0]
    mat_focus = screen.get("material_foco", ("", ""))[0]
    for v in (font_focus, mat_focus):
        if v and not IDENT.match(v):
            raise FrontendError(f"{name}: '{v}' no valido")
    # "s" o "x y": la pantalla de WT tiene otra proporcion que la textura del menu en WoR; con escala uniforme las
    # letras salian aplastadas en vertical frente al menu original (fuente alta y estrecha)
    sc = [float(v) for v in screen.get("escala_opcion", ("1.0", ""))[0].split()]
    if len(sc) not in (1, 2):
        raise FrontendError(f"{name}: escala_opcion = <s> o <x> <y>")
    item_scale = f"({sc[0]}, {sc[-1]})"
    # por defecto: el menu principal en la pantalla grande y los submenus en la espalda del guitarrista, con la
    # camara de las opciones de WT (ui_options: Screen = guitarist)
    surface = screen.get("superficie", ("principal" if not parent else "guitarrista", ""))[0]
    cam = screen.get("camara", ("principal" if not parent else "opciones", ""))[0]
    if surface not in SURFACES:
        raise FrontendError(f"{name}: superficie '{surface}' (valen: {', '.join(SURFACES)})")
    if cam not in CAMERAS:
        raise FrontendError(f"{name}: camara '{cam}' (valen: {', '.join(CAMERAS)})")
    pre_title, title = _texts(*screen["titulo"]) if "titulo" in screen else ([], 'w""')
    tpos = _num2(*screen.get("titulo_pos", ("640 60", name)))
    start = _num2(*screen.get("inicio", ("640 160", name)))
    step = _num2(*screen.get("paso", ("0 90", name)))
    pre = f"re_fe_{sname}"

    build = pre_title + [f"    re_wt_set_title text = {title} pos = ({tpos[0]}, {tpos[1]}) font = {font}"]
    do = []
    for i, it in enumerate(items, 1):
        w = it["_line"]
        if "texto" not in it:
            raise FrontendError(f"{w}: a la [opcion] le falta 'texto'")
        if ("elegir" in it) == ("abrir" in it):
            raise FrontendError(f"{w}: la [opcion] lleva 'elegir' (pantalla de WoR) o 'abrir' (submenu), una de las dos")
        pre_text, text = _texts(*it["texto"])
        build += pre_text
        ayuda = ""
        if "ayuda" in it:
            pre_ayuda, ayuda = _texts(*it["ayuda"])
            build += [x.replace("idiomas", "ayudas").replace("idioma =", "ayuda =") for x in pre_ayuda]
            ayuda = " ayuda = " + ayuda.replace("<idioma>", "<ayuda>")
        if "pos" in it:
            x, y = _num2(*it["pos"])
        else:
            x = f"{float(start[0]) + float(step[0]) * (i - 1):g}"
            y = f"{float(start[1]) + float(step[1]) * (i - 1):g}"
        line = (f"re_wt_add_item pos = ({x}, {y}) text = {text} index = {i} "
                f"choose = {pre}_choose focus = {pre}_focus unfocus = {pre}_unfocus "
                f"font = {font} text_scale = {scale} item_scale = {item_scale} rgba = {color}{ayuda}")
        if _yes(it.get("solo_debug", ("no", ""))[0]):
            build += ["    if ($enable_button_cheats = 1)", "        if NOT ($enable_debug_menus = 0)",
                      f"            {line}", "        endif", "    endif"]
        else:
            build.append(f"    {line}")
        do.append(f"        case {i}")
        if "abrir" in it:
            sub = it["abrir"][0]
            if not IDENT.match(sub):
                raise FrontendError(f"{it['abrir'][1]}: pantalla '{sub}' no valida")
            do.append(f"            re_wt_show_screen screen = {sub}")
            continue
        call = it["elegir"][0].split(None, 1)
        if not IDENT.match(call[0]):
            raise FrontendError(f"{it['elegir'][1]}: script '{call[0]}' no valido")
        args = call[1] if len(call) > 1 else ""
        # al volver de la pantalla de WoR, el menu se reabre en este submenu (no en el principal)
        do.append(f"            Change re_wt_return_screen = {sname}")
        if _yes(it.get("zona_wor", ("no", ""))[0]):
            do.append("            re_wt_restore_zone")
        do.append(f"            {call[0]} device_num = <device_num> {args}".rstrip())

    q = [f"// GENERADO por tools/wt_ui/frontend.py desde frontend/{name}. No editar: edita el .txt.",
         f"script {pre}_build", *build, "endscript", "",
         f"script {pre}_view", f"    return surface = {surface} cam = {cam}", "endscript", "",
         f"script {pre}_choose index = 0 device_num = 0",
         "    Change re_dbg_mark = 940",
         "    LaunchEvent type = unfocus target = current_menu",
         f"    SpawnScriptNow {pre}_do params = {{ index = <index> device_num = <device_num> }}", "endscript", "",
         f"script {pre}_do index = 0 device_num = 0", "    Change re_dbg_mark = 941", "    switch <index>", *do,
         "    endswitch", "endscript", "",
         f"script {pre}_focus", "    Obj_GetID",
         f"    re_wt_item_style id = <ObjID> rgba = {focus} font = {font_focus} material = {mat_focus or 'null'}",
         "endscript", "",
         f"script {pre}_unfocus", "    Obj_GetID",
         f"    re_wt_item_style id = <ObjID> rgba = {color} font = {font} material = null", "endscript", ""]
    return sname, parent, "\n".join(q)


def generate_index(screens: list[tuple[str, str]]) -> str:
    """re_fe_build_screen (crea las opciones de una pantalla) y re_fe_parent (pantalla a la que vuelve 'atras')."""
    q = ["// GENERADO por tools/wt_ui/frontend.py: indice de las pantallas de frontend/. No editar.",
         "script re_fe_build_screen screen = none"]
    for i, (s, _p) in enumerate(screens):
        q += [f"    {'if' if i == 0 else 'elseif'} (<screen> = {s})", f"        re_fe_{s}_build"]
    q += ["    else", "        return found = 0", "    endif", "    return found = 1", "endscript", "",
          "script re_fe_parent screen = none"]
    for s, p in screens:
        if p:
            q += [f"    if (<screen> = {s})", f"        return parent = {p}", "    endif"]
    q += ["    return parent = none", "endscript", "", "script re_fe_view screen = none"]
    for i, (s, _p) in enumerate(screens):
        q += [f"    {'if' if i == 0 else 'elseif'} (<screen> = {s})", f"        re_fe_{s}_view"]
    q += ["    else", "        return found = 0 surface = principal cam = principal", "    endif",
          "    return found = 1 surface = <surface> cam = <cam>", "endscript", ""]
    return "\n".join(q)


def build_dir(frontend: Path, prefijo: str = "wt", propios: tuple[str, ...] = ()) -> dict[str, bytes]:
    """frontend/*.txt -> qb/frontend_<pantalla>.qb.xen por pantalla + qb/frontend__indice.qb.xen.
    Lanza FrontendError si un archivo esta mal o un submenu apunta a una pantalla que no existe."""
    if not frontend.is_dir():
        return {}
    sys.path.insert(0, str(ROOT / "re-wor" / "tools"))
    import qbc
    out, screens, opens = {}, [], []
    sources = {}
    for p in sorted(frontend.glob("*.txt")):
        src = p.read_text(encoding="utf-8")
        sname, parent, q = generate(src, p.name)
        if any(s == sname for s, _ in screens):
            raise FrontendError(f"{p.name}: la pantalla '{sname}' ya esta definida en otro archivo")
        screens.append((sname, parent))
        opens += [(p.name, m) for m in re.findall(r"re_wt_show_screen screen = (\w+)", q)]
        sources[f"qb/frontend_{sname}.qb.xen"] = (p.name, q)
    if not screens:
        return {}
    names = {s for s, _ in screens}
    for fname, target in opens:
        if target not in names:
            raise FrontendError(f"{fname}: abrir = {target}, pero no hay ninguna pantalla con ese nombre")
    for s, parent in screens:
        if parent and parent not in names:
            raise FrontendError(f"pantalla {s}: padre = {parent}, pero no hay ninguna pantalla con ese nombre")
    sources["qb/frontend__indice.qb.xen"] = ("indice", generate_index(screens))
    for rel, (fname, q) in sources.items():
        if prefijo != "wt":             # nombres del tema (ver piezas.prefija_texto)
            for n in sorted(propios, key=len, reverse=True):
                q = re.sub(rf"\b{re.escape(n)}\b", f"{prefijo}_{n}", q, flags=re.I)
            q = re.sub(r"\b(re_)?wt_(?=\w)", lambda m: f"{m[1] or ''}{prefijo}_", q)
        try:
            data, _ = qbc.compile_source(q, Path(rel).name.replace(".qb.xen", ".q"))
        except qbc.QbcError as ex:
            raise FrontendError(f"{fname}: {ex}") from ex
        out[rel] = data
    return out


if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(generate(Path(a).read_text(encoding="utf-8"), Path(a).name)[2])
