"""Pruebas de la jerarquia polimorfica de motores y capacidades reales en gh_suite."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for p in (ROOT / "tools" / "gh_suite",):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from gh_suite.converting import list_supported_ui_themes  # noqa: E402
from gh_suite.engines import (  # noqa: E402
    BandHeroEngine,
    DJHero2Engine,
    DJHeroEngine,
    EngineAdapter,
    EngineRegistry,
    GH3Engine,
    GH5Engine,
    GHAerosmithEngine,
    MetallicaEngine,
    SmashHitsEngine,
    VanHalenEngine,
    WarriorsOfRockEngine,
    WorldTourEngine,
)


class EngineHierarchyTests(unittest.TestCase):
    def test_inheritance_tree(self) -> None:
        self.assertTrue(issubclass(GHAerosmithEngine, GH3Engine))
        self.assertTrue(issubclass(SmashHitsEngine, WorldTourEngine))
        self.assertTrue(issubclass(VanHalenEngine, WorldTourEngine))
        self.assertTrue(issubclass(MetallicaEngine, WorldTourEngine))
        self.assertTrue(issubclass(GH5Engine, WorldTourEngine))
        self.assertTrue(issubclass(BandHeroEngine, GH5Engine))
        self.assertTrue(issubclass(WarriorsOfRockEngine, GH5Engine))
        self.assertTrue(issubclass(DJHero2Engine, DJHeroEngine))
        for cls in EngineRegistry.list_engines():
            self.assertTrue(issubclass(cls, EngineAdapter))

    def test_polymorphic_method_inheritance(self) -> None:
        # SmashHits/VanHalen/Metallica heredan convert_songs y convert_ui directamente de WorldTourEngine
        self.assertIs(SmashHitsEngine.convert_songs, WorldTourEngine.convert_songs)
        self.assertIs(VanHalenEngine.convert_ui, WorldTourEngine.convert_ui)
        self.assertIs(MetallicaEngine.list_songs, WorldTourEngine.list_songs)
        # BandHero hereda list_songs y convert_songs de GH5Engine, pero convert_ui de WorldTourEngine
        self.assertIs(BandHeroEngine.convert_songs, GH5Engine.convert_songs)
        self.assertIs(BandHeroEngine.convert_ui, WorldTourEngine.convert_ui)
        # DJHero2 hereda la familia FreeStyle de DJHeroEngine y sobreescribe lectura desde DISC0.IMG
        self.assertTrue(issubclass(DJHero2Engine, DJHeroEngine))
        self.assertIsNot(DJHero2Engine.list_skins, DJHeroEngine.list_skins)
        # Aerosmith hereda load_global_zone e import_battle_assets de GH3Engine
        self.assertIs(GHAerosmithEngine.import_battle_assets, GH3Engine.import_battle_assets)

    def test_detect_wor_assets_and_real_song_listing(self) -> None:
        wor_assets = ROOT / "re-wor" / "assets"
        if wor_assets.is_dir():
            eng = EngineRegistry.detect(wor_assets)
            self.assertIsInstance(eng, WarriorsOfRockEngine)
            songs = eng.list_songs()
            self.assertGreater(len(songs), 0)
        themes = list_supported_ui_themes()
        self.assertIn("world_tour", themes)
        self.assertIn("band_hero", themes)
        self.assertIn("smash_hits", themes)


if __name__ == "__main__":
    unittest.main()
