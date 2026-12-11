"""Capa de importación y lectura polimórfica de activos desde cualquier motor."""
from __future__ import annotations

from pathlib import Path

from gh_suite.engines import EngineAdapter, EngineRegistry


def inspect_source(root: str | Path, engine_id: str | None = None) -> dict:
    engine: EngineAdapter = (
        EngineRegistry.get(engine_id)(root) if engine_id else EngineRegistry.detect(root)
    )
    return engine.inspect_summary()


def import_catalog(root: str | Path, domain: str, engine_id: str | None = None) -> list[dict]:
    engine = EngineRegistry.get(engine_id)(root) if engine_id else EngineRegistry.detect(root)
    handlers = {
        "songs": engine.list_songs,
        "venues": engine.list_venues,
        "skins": engine.list_skins,
        "ui": engine.list_interfaces,
        "interfaces": engine.list_interfaces,
    }
    fn = handlers.get(domain.lower())
    if fn is None:
        raise ValueError(f"Dominio no soportado: {domain!r}. Usa songs, venues, skins o ui.")
    return fn()
