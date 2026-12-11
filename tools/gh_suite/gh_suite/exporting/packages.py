"""Capa de exportación polimórfica (texturas PNG y paquetes por dominio)."""
from __future__ import annotations

from pathlib import Path

from gh_suite.engines import EngineRegistry


def export_domain_pngs(
    root: str | Path,
    domain: str,
    package_name: str,
    out_dir: str | Path,
    engine_id: str | None = None,
) -> list[Path]:
    engine = EngineRegistry.get(engine_id)(root) if engine_id else EngineRegistry.detect(root)
    handlers = {
        "ui": engine.export_ui_pngs,
        "interfaces": engine.export_ui_pngs,
        "skins": engine.export_skin_pngs,
        "venues": engine.export_venue_pngs,
    }
    fn = handlers.get(domain.lower())
    if fn is None:
        raise ValueError(f"Dominio de exportación no soportado: {domain!r}")
    return fn(package_name, out_dir)
