"""Saca los textos de los menus de Warriors of Rock a archivos .txt de referencia.

Sirve para armar las pantallas de World Tour con las opciones y textos de WoR (WT no tiene los mismos menus).
Lee los textos del propio juego (data/pak/qs_s.pak.xen en espanol, qs.pak.xen en ingles) por su clave qs,
la misma que usan los scripts de WoR (qs(0x...)). Los scripts de la interfaz deben usar esa clave, no el texto
escrito a mano: asi sale en el idioma que tenga el juego.

Salida (no va a git, es texto del juego): re-wor/assets/data/pak/mods/ui/_textos_wor/<pantalla>.txt
El '_' hace que el conversor no lo instale como tema.

    python tools/wt_ui/extraer_textos_wor.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[8]
sys.path.insert(0, str(ROOT / "tools" / "gh_suite" / "gh_suite" / "converting" / "wtde2wor"))
from wor_pak import dechnk, read_pak  # noqa: E402

PAK = ROOT / "re-wor" / "assets" / "data" / "pak"
OUT = PAK / "mods" / "ui" / "_textos_wor"


def load_qs(name: str) -> dict[int, str]:
    d = (PAK / name).read_bytes()
    if d[:4] == b"CHNK":
        d = dechnk(d)
    entries, _, _ = read_pak(d)
    out = {}
    for e in entries:
        if e.data[:2] != b"\xff\xfe":
            continue
        for ln in e.data[2:].decode("utf-16-le", "ignore").split("\n"):
            m = re.match(r'\s*([0-9a-fA-F]{8})\s+"(.*)"\s*$', ln)
            if m:
                out[int(m.group(1), 16)] = m.group(2)
    return out


def clean(s: str | None) -> str:
    if s is None:
        return "(no existe)"
    s = s[2:] if s.startswith("\\L") else s  # \L = texto sin traducir (igual en todos los idiomas)
    return s or "(vacio)"


# Pantallas: (titulo, descripcion, [(id, clave texto, clave ayuda o None, script al elegir, nota)])
# Sacado de los scripts de WoR: guitar_main_menu (mainmenu_populate_menu_options_global, create_main_menu_elements),
# ui_mainmenu_play, ui_mainmenu_create, ui_mainmenu.
SCREENS = {
    "menuPrincipal": (
        "Menu principal de Warriors of Rock",
        "WoR tiene 5 opciones arriba (TOCAR y CREAR abren submenus). World Tour las tiene todas en una sola lista.",
        [
            ("[raiz] play", 0xFFB0C002, 0xFC63818F, "main_menu_select_play", "abre el submenu TOCAR"),
            ("[raiz] create", 0x122E3C10, 0x910BB813, "main_menu_select_create", "abre el submenu CREAR"),
            ("[raiz] music_store", 0xDBB3498D, 0x5BABA664, "main_menu_select_music_store", ""),
            ("[raiz] hall_of_records", 0x624C597D, 0x9EE0729D, "main_menu_select_hall_of_records", ""),
            ("[raiz] options", 0x976CF9E7, 0xC3DADF37, "main_menu_select_options", ""),
            ("[raiz] debugmenu", 0xAFDFAD24, None, "main_menu_select_debug", "solo con enable_button_cheats"),
            ("[TOCAR] career", 0x0F9F249E, 0x90FFF7FE, "main_menu_select_career lobby_mode = career",
             "el texto cambia con el progreso: 84e59cef / 30cf5c1f / 8eb60e8f (abajo)"),
            ("[TOCAR] career (sin empezar)", 0x84E59CEF, None, "", "texto real del boton al empezar"),
            ("[TOCAR] career (en curso)", 0x30CF5C1F, None, "", "has_completed_forced_career_flow"),
            ("[TOCAR] career (dominar)", 0x8EB60E8F, None, "", "quest_progression_check_domination_unlocked"),
            ("[TOCAR] quickplay", 0x7CDC150A, 0x756C8C77, "main_menu_select_quickplay", ""),
            ("[TOCAR] party_play", 0x8A778398, None, "main_menu_select_freeplay", "tambien boton amarillo en el menu"),
            ("[TOCAR] competitive", 0x6E63FE63, 0x00DB8035, "main_menu_select_band_lobby lobby_mode = vs",
             "online va dentro del lobby"),
            ("[TOCAR] training", 0xD093953B, 0xDFA46AB2, "main_menu_select_training", ""),
            ("[CREAR] creator", 0x432D47E2, 0x82621434, "main_menu_select_cas", ""),
            ("[CREAR] music_central", 0x79DFDD25, None, "music_central_select_music_studio",
             "texto = global guitar_main_menu_ghstudio_string"),
            ("[otros] award_case", 0xA1AE7E56, 0x6C133480, "main_menu_select_leaderboards", "no sale en el menu"),
            ("[otros] motd", 0x3E13521A, 0x034236E7, "main_menu_select_motd", "noticias (aviso de descargas)"),
            ("[ayuda] boton verde", 0xC18D5E76, None, "", "add_user_control_helper button = green"),
            ("[ayuda] boton rojo", 0xAF4D5DD2, None, "", "submenus: button = red"),
            ("[ayuda] boton amarillo", 0x8A778398, None, "main_menu_select_freeplay", "solo en el menu raiz"),
            ("[ayuda] feed", 0x226893E8, None, "", "pildora del feed de amigos"),
        ],
    ),
}


def main() -> None:
    es, en = load_qs("qs_s.pak.xen"), load_qs("qs.pak.xen")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (title, desc, rows) in SCREENS.items():
        lines = [f"# {title}", f"# {desc}",
                 "# Textos del juego (qs_s.pak.xen = ES, qs.pak.xen = EN). En el script: text = qs(0xCLAVE)", ""]
        for oid, key, helper, script, note in rows:
            lines.append(oid)
            lines.append(f"  clave   = qs(0x{key:08x})")
            lines.append(f"  es      = {clean(es.get(key))}")
            lines.append(f"  en      = {clean(en.get(key))}")
            if helper is not None:
                lines.append(f"  ayuda   = qs(0x{helper:08x})  {clean(es.get(helper))}")
            if script:
                lines.append(f"  elegir  = {script}")
            if note:
                lines.append(f"  nota    = {note}")
            lines.append("")
        p = OUT / f"{name}.txt"
        p.write_text("\n".join(lines), encoding="utf-8")
        print(f"{p.relative_to(ROOT)}: {len(rows)} entradas")


if __name__ == "__main__":
    main()
