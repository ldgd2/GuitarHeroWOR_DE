"""Pruebas de contrato estructural para los temas de interfaz UI en re-wor/mods/ui/."""
from __future__ import annotations

import pathlib

import pytest

from gh_suite.tools import ui_diff

ROOT = pathlib.Path(__file__).resolve().parents[3]
UI_ROOT = ROOT / "re-wor" / "mods" / "ui"
WOR_DATA = ROOT / "re-wor" / "assets" / "data"


@pytest.mark.skipif(not UI_ROOT.is_dir(), reason="No esta re-wor/mods/ui")
def test_all_ui_themes_valid():
    """Todos los temas UI activos cumplen mod.toml, compilacion de frontend/ y recursos pak."""
    results = ui_diff.audit_all(UI_ROOT, WOR_DATA if WOR_DATA.is_dir() else None)
    assert len(results) >= 6
    failures = {r["theme"]: r["anomalies"] for r in results if r["anomalies"]}
    assert failures == {}
