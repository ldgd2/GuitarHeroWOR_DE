"""Capa de conversión polimórfica hacia Warriors of Rock DE."""
from __future__ import annotations

from pathlib import Path

from gh_suite.engines import EngineRegistry


def convert_songs_for_source(
    src_root: str | Path,
    out_dir: str | Path,
    assets_dir: str | Path,
    *,
    engine_id: str | None = None,
    keys_path: str | Path | None = None,
    songs: list[str] | None = None,
    force: bool = False,
    limit: int = 0,
) -> dict:
    engine = EngineRegistry.get(engine_id)(src_root) if engine_id else EngineRegistry.detect(src_root)
    return engine.convert_songs(
        out_dir,
        assets_dir,
        keys_path=keys_path,
        songs=songs,
        force=force,
        limit=limit,
    )


def convert_ui_for_source(
    src_root: str | Path,
    out_dir: str | Path | None = None,
    *,
    engine_id: str | None = None,
    base_root: str | Path | None = None,
    pieces: list[str] | None = None,
    inventory_only: bool = False,
) -> dict:
    engine = EngineRegistry.get(engine_id)(src_root) if engine_id else EngineRegistry.detect(src_root)
    return engine.convert_ui(
        out_dir,
        base_root=base_root,
        pieces=pieces,
        inventory_only=inventory_only,
    )


def list_supported_ui_themes() -> list[str]:
    from gh_suite.engines.neversoft.world_tour.ui.compiler import juego

    return [p.stem for p in sorted(Path(juego.FICHAS).glob("*.toml"))]
