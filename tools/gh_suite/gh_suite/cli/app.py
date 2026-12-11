"""CLI unificado por capacidades y motores para `gh_suite`."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from gh_suite.converting import convert_songs_for_source, convert_ui_for_source, list_supported_ui_themes
from gh_suite.engines import EngineRegistry
from gh_suite.exporting import export_domain_pngs
from gh_suite.importing import import_catalog, inspect_source

REPO_ROOT = Path(__file__).resolve().parents[4]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gh_suite",
        description="Suite modular polimorfica para motores Guitar Hero / DJ Hero.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_eng = sub.add_parser("engines", help="Lista la jerarquia de motores registrados")
    p_eng.set_defaults(handler=cmd_engines)

    p_ins = sub.add_parser("inspect", help="Detecta automaticamente el motor e inspecciona la ruta")
    p_ins.add_argument("root")
    p_ins.add_argument("--engine", default=None)
    p_ins.set_defaults(handler=cmd_inspect)

    p_imp = sub.add_parser("import", help="Lista elementos de un dominio (songs, venues, skins, ui)")
    p_imp.add_argument("domain", choices=["songs", "venues", "skins", "ui"])
    p_imp.add_argument("root")
    p_imp.add_argument("--engine", default=None)
    p_imp.set_defaults(handler=cmd_import)

    p_exp = sub.add_parser("export", help="Exporta texturas PNG de un dominio/paquete")
    p_exp.add_argument("domain", choices=["ui", "skins", "venues"])
    p_exp.add_argument("root")
    p_exp.add_argument("package")
    p_exp.add_argument("--out", default="gh_suite_out")
    p_exp.add_argument("--engine", default=None)
    p_exp.set_defaults(handler=cmd_export)

    p_conv = sub.add_parser("convert", help="Convierte canciones, interfaces, modelos o personajes hacia Warriors of Rock DE")
    p_conv.add_argument("target", choices=["songs", "ui", "models", "characters", "shaders"])
    p_conv.add_argument("root", help="Carpeta del juego origen")
    p_conv.add_argument("--out", default=None, help="Directorio de salida")
    p_conv.add_argument("--assets", default=str(REPO_ROOT / "re-wor" / "assets"))
    p_conv.add_argument("--base", default=None, help="Carpeta de World Tour como respaldo para UI")
    p_conv.add_argument("--engine", default=None)
    p_conv.add_argument("--filter", default=None, help="Filtro opcional de paquete/FAR (ej. daftpunk)")
    p_conv.add_argument("--limit", type=int, default=0)
    p_conv.add_argument("--force", action="store_true")
    p_conv.add_argument("--inventory", action="store_true")
    p_conv.set_defaults(handler=cmd_convert)

    p_themes = sub.add_parser("themes", help="Lista fichas de interfaz disponibles")
    p_themes.set_defaults(handler=cmd_themes)

    p_wui = sub.add_parser("ui", help="Compila o inspecciona scripts de interfaz WUI (.py -> .wuib)")
    wui_sub = p_wui.add_subparsers(dest="ui_cmd", required=True)
    p_wc = wui_sub.add_parser("compile", help="Compila un script WUI a .wuib")
    p_wc.add_argument("src", help="Archivo .py de interfaz WUI")
    p_wc.add_argument("--out", default=None, help="Archivo .wuib de salida")
    p_wc.set_defaults(handler=cmd_wui_compile)
    p_wd = wui_sub.add_parser("disassemble", help="Desensambla un .wuib")
    p_wd.add_argument("wuib", help="Archivo .wuib")
    p_wd.set_defaults(handler=cmd_wui_disassemble)
    p_wa = wui_sub.add_parser("api", help="Muestra la documentacion de la API WUI")
    p_wa.set_defaults(handler=cmd_wui_api)

    p_asset = sub.add_parser("inspect-asset", help="Inspecciona cabeceras .gr2, .msb, .cent, .wld, .psl, .vsl, .img")
    p_asset.add_argument("file", help="Ruta al archivo de recurso")
    p_asset.set_defaults(handler=cmd_inspect_asset)

    return p


def cmd_engines(_args: argparse.Namespace) -> int:
    data = [
        {
            "engine_id": cls.engine_id,
            "display_name": cls.display_name,
            "family": cls.family,
            "parent": cls.parent_engine_id,
        }
        for cls in EngineRegistry.list_engines()
    ]
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    print(json.dumps(inspect_source(args.root, args.engine), indent=2, ensure_ascii=False))
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    print(json.dumps(import_catalog(args.root, args.domain, args.engine), indent=2, ensure_ascii=False))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    files = export_domain_pngs(args.root, args.domain, args.package, args.out, args.engine)
    print(f"Exportadas {len(files)} texturas PNG en {args.out}")
    return 0


def cmd_convert(args: argparse.Namespace) -> int:
    if args.target == "songs":
        out = args.out or str(REPO_ROOT / "re-wor" / "mods" / "songs")
        res = convert_songs_for_source(
            args.root,
            out,
            args.assets,
            engine_id=args.engine,
            force=args.force,
            limit=args.limit,
        )
    elif args.target == "characters":
        from gh_suite.engines.base import EngineRegistry

        resolved = EngineRegistry.get(args.engine) if args.engine else EngineRegistry.detect(args.root)
        engine = resolved(Path(args.root)) if isinstance(resolved, type) else resolved
        if not hasattr(engine, "port_characters"):
            raise ValueError(f"El motor {engine.engine_id} no soporta porteo de personajes")
        out = args.out or str(REPO_ROOT / "re-wor" / "mods" / "characters")
        res = engine.port_characters(out, assets_dir=args.assets, limit=args.limit)
    elif args.target == "shaders":
        from gh_suite.formats.graphics.visual_style import build_style

        from gh_suite.formats.graphics.screen_looks import build_looks, keys_file_for

        out = args.out or str(REPO_ROOT / "re-wor" / "mods" / "shaders")
        # primero sus looks de post-proceso (mods/postfx), que el estilo usa como base
        keys = keys_file_for(args.root, REPO_ROOT / "tools" / "ghsdk" / "SDKCode" / "Checksums")
        looks = build_looks(args.root, Path(out).parent / "postfx", keys) if keys else None
        res = build_style(args.root, out)
        res["looks"] = len(looks["looks"]) if looks else 0
    elif args.target == "models":
        from gh_suite.engines.base import EngineRegistry

        resolved = EngineRegistry.get(args.engine) if args.engine else EngineRegistry.detect(args.root)
        engine = resolved(Path(args.root)) if isinstance(resolved, type) else resolved
        if not hasattr(engine, "convert_models"):
            raise ValueError(f"El motor {engine.engine_id} no soporta conversion de modelos")
        out = args.out or str(REPO_ROOT / "re-wor" / "mods" / (args.filter or "dj_hero_models"))
        res = engine.convert_models(out, package_filter=args.filter, limit=args.limit)
    else:
        res = convert_ui_for_source(
            args.root,
            args.out,
            engine_id=args.engine,
            base_root=args.base,
            inventory_only=args.inventory,
        )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def cmd_themes(_args: argparse.Namespace) -> int:
    print(json.dumps(list_supported_ui_themes(), indent=2, ensure_ascii=False))
    return 0


def cmd_wui_compile(args: argparse.Namespace) -> int:
    from gh_suite.formats import ui_script as wui

    src_path = Path(args.src)
    res = wui.compile_source(src_path.read_text(encoding="utf-8"), filename=src_path.name)
    if not res.ok:
        for d in res.diagnostics:
            print(d)
        return 1
    out_path = Path(args.out) if args.out else src_path.with_suffix(".wuib")
    out_path.write_bytes(res.program.to_bytes())
    print(f"Compilado {out_path} ({len(res.program.functions)} funciones)")
    return 0


def cmd_wui_disassemble(args: argparse.Namespace) -> int:
    from gh_suite.formats import ui_script as wui

    prog = wui.load_program(Path(args.wuib).read_bytes())
    print(wui.disassemble(prog))
    return 0


def cmd_wui_api(_args: argparse.Namespace) -> int:
    from gh_suite.formats import ui_script as wui

    print(json.dumps(wui.describe_api(), indent=2, ensure_ascii=False))
    return 0


def cmd_inspect_asset(args: argparse.Namespace) -> int:
    p = Path(args.file)
    raw = p.read_bytes()
    ext = p.suffix.lower()
    if ext == ".gr2":
        from gh_suite.formats.graphics.gr2 import parse_gr2_header

        info = parse_gr2_header(raw).__dict__
    elif ext == ".msb":
        from gh_suite.formats.freestyle_ui import parse_msb_header

        info = parse_msb_header(raw).__dict__
    elif ext == ".cent":
        from gh_suite.formats.freestyle_ui import parse_cent

        info = parse_cent(raw).__dict__
    elif ext == ".wld":
        from gh_suite.formats.freestyle_ui import parse_wld_xml

        info = parse_wld_xml(raw)
    elif ext in {".psl", ".vsl"}:
        from gh_suite.formats.shaders import parse_fsg_shader_table

        info = parse_fsg_shader_table(raw).__dict__
    elif ext == ".img":
        from gh_suite.formats.textures import ImgDecoder

        info = ImgDecoder.parse_header(raw).__dict__
    else:
        info = {"file": p.name, "size": len(raw), "magic": raw[:8].hex(" ")}
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.handler(args))
