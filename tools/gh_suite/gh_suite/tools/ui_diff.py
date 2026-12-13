"""Validador estructural de temas de interfaz UI en re-wor/mods/ui/<tema>.

Comprueba el contrato de mod.toml, integridad de archivos declarados, compilacion y sincronia de
frontend/*.txt -> qb/frontend_*.qb.xen, limites de tamano de ui_shared.pak.xen y resolucion de
recursos en <pref>_frontend.pak.xen.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from gh_suite.containers.neversoft.wor_pak import dechnk, read_pak
from gh_suite.engines.neversoft.world_tour.ui.compiler.frontend import FrontendError, build_dir
from gh_suite.formats.charts.wt_chart import qbkey

REQUIRED_UI_KEYS = ("nombre", "prefijo", "partes", "propios", "comun", "hud", "setlist")


def inspect_theme(theme_dir: Path, wor_data: Path | None = None) -> dict:
    anomalies: list[str] = []
    toml_path = theme_dir / "mod.toml"
    if not toml_path.is_file():
        return {"theme": theme_dir.name, "anomalies": ["falta mod.toml"]}

    try:
        meta = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    except Exception as ex:
        return {"theme": theme_dir.name, "anomalies": [f"mod.toml invalido: {ex}"]}

    if meta.get("type") != "ui":
        anomalies.append(f"type={meta.get('type')!r}, se esperaba 'ui'")

    ui = meta.get("interfaz")
    if not isinstance(ui, dict):
        anomalies.append("falta seccion [interfaz]")
        return {"theme": theme_dir.name, "anomalies": anomalies}

    for k in REQUIRED_UI_KEYS:
        if k not in ui:
            anomalies.append(f"[interfaz] falta clave '{k}'")

    pref = str(ui.get("prefijo", ""))
    partes = list(ui.get("partes", ()))

    # 1. Integridad de archivos declarados y aislamiento de frontend_*.qb.xen
    for sec in ("comun", "hud", "setlist"):
        for rel in ui.get(sec, ()):
            p = theme_dir / rel
            if not p.is_file():
                anomalies.append(f"[{sec}] archivo faltante: {rel}")
            elif rel.endswith(".qb.xen") and p.stat().st_size < 28:
                anomalies.append(f"[{sec}] .qb.xen truncado ({p.stat().st_size} B): {rel}")
            if Path(rel).name.startswith("frontend_") and rel.endswith(".qb.xen"):
                anomalies.append(f"[{sec}] frontend_*.qb.xen no debe estar en '{sec}' (solo en menus)")

    # 2. Sincronia frontend/*.txt -> qb/frontend_*.qb.xen
    fe_dir = theme_dir / "frontend"
    has_fe_txt = fe_dir.is_dir() and any(fe_dir.glob("*.txt"))
    if "menus" in partes and has_fe_txt:
        try:
            gen = build_dir(fe_dir, pref or "wt", tuple(ui.get("propios", ())))
        except (FrontendError, SyntaxError, ValueError) as ex:
            anomalies.append(f"frontend compile error: {ex}")
            gen = {}

        if not (theme_dir / "qb" / "frontend__indice.qb.xen").is_file():
            anomalies.append("falta qb/frontend__indice.qb.xen")
        if not (theme_dir / "qb" / "frontend_mainmenu.qb.xen").is_file():
            anomalies.append("falta qb/frontend_mainmenu.qb.xen")

        for rel, expected in gen.items():
            actual_p = theme_dir / rel
            if not actual_p.is_file():
                anomalies.append(f"falta archivo compilado {rel}")
            elif actual_p.read_bytes() != expected:
                anomalies.append(f"desactualizado respecto a frontend/*.txt: {rel}")

    # 3. Verificacion de <pref>_frontend.pak.xen y propios
    fe_pak_rel = f"data/pak/{pref}_frontend.pak.xen"
    fe_pak = theme_dir / fe_pak_rel
    if pref and fe_pak.is_file():
        try:
            entries, *_ = read_pak(dechnk(fe_pak.read_bytes()))
            entry_names = {e.name for e in entries}
            missing_propios = []
            for prop in ui.get("propios", ()):
                if qbkey(prop) in entry_names or qbkey(f"{pref}_{prop}") in entry_names:
                    continue
                # Las fuentes aliasadas en piezas.py (ej. fontgrid_text_a6_fire -> fontgrid_text_a6)
                # comparten una unica entrada .fnt dentro de <pref>_frontend.pak.xen.
                if prop.startswith("fontgrid_") and any(
                    qbkey(f"{pref}_{alt}") in entry_names
                    for alt in ("fontgrid_text_a6", "fontgrid_text_A11_Large", "fontgrid_title_a1")
                ):
                    continue
                missing_propios.append(prop)
            if missing_propios:
                anomalies.append(f"{fe_pak_rel}: faltan {len(missing_propios)} propios (ej. {missing_propios[:3]})")
        except Exception as ex:
            anomalies.append(f"{fe_pak_rel}: error leyendo pak ({ex})")

    # 4. Verificacion de tamano de ui_shared.pak.xen (no puede crecer sobre el original de WoR)
    theme_shared = theme_dir / "data" / "pak" / "ui_shared.pak.xen"
    if theme_shared.is_file() and wor_data is not None:
        wor_shared = wor_data / "pak" / "ui_shared.pak.xen"
        if wor_shared.is_file():
            t_sz = len(dechnk(theme_shared.read_bytes()))
            w_sz = len(dechnk(wor_shared.read_bytes()))
            if t_sz > w_sz:
                anomalies.append(f"ui_shared.pak.xen excede tamano WoR ({t_sz} > {w_sz})")

    # 5. Superficies 3D para tema con escenario de viewport (GH_WorldTour)
    z_ss = theme_dir / "data" / "zones" / "Z_Screenshot.pak.xen"
    if pref == "wt" and z_ss.is_file():
        try:
            from gh_suite.engines.neversoft.world_tour.ui.core import zona
            surfs = zona.superficies(dechnk(z_ss.read_bytes()))
            need = {0xB1EFB12D, 0x733E156C, 0x8BECAE33, 0xE33C1A5C}
            if not need <= surfs:
                anomalies.append(f"Z_Screenshot.pak.xen: faltan superficies 3D {[hex(x) for x in sorted(need - surfs)]}")
        except Exception as ex:
            anomalies.append(f"Z_Screenshot.pak.xen: error leyendo superficies ({ex})")

    return {
        "theme": theme_dir.name,
        "prefix": pref,
        "partes": partes,
        "anomalies": anomalies,
    }


def audit_all(ui_root: Path, wor_data: Path | None = None) -> list[dict]:
    if not ui_root.is_dir():
        return []
    return [
        inspect_theme(d, wor_data)
        for d in sorted(ui_root.iterdir())
        if d.is_dir() and not d.name.startswith("_")
    ]


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parents[4]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ui-root", type=Path, default=root / "re-wor" / "mods" / "ui")
    ap.add_argument("--wor-data", type=Path, default=root / "re-wor" / "assets" / "data")
    args = ap.parse_args(argv)

    results = audit_all(args.ui_root, args.wor_data if args.wor_data.is_dir() else None)
    bad = 0
    for r in results:
        if r["anomalies"]:
            bad += 1
            print(f"[FAIL] {r['theme']}:")
            for a in r["anomalies"]:
                print(f"       - {a}")
        else:
            print(f"[ OK ] {r['theme']} (pref={r.get('prefix')}, partes={r.get('partes')})")
    print(f"\nTotal: {len(results)} tema(s), {bad} con anomalias.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
