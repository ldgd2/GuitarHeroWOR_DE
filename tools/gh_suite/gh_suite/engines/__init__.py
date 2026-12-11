"""Registro unificado de motores: importa todas las familias para auto-registro."""
from gh_suite.engines.base import EngineAdapter, EngineCapabilities, EngineRegistry
from gh_suite.engines.freestyle import DJHero2Engine, DJHeroEngine
from gh_suite.engines.neversoft.gh3 import GHAerosmithEngine, GH3Engine
from gh_suite.engines.neversoft.gh5 import BandHeroEngine, GH5Engine, WarriorsOfRockEngine
from gh_suite.engines.neversoft.world_tour import (
    MetallicaEngine,
    SmashHitsEngine,
    VanHalenEngine,
    WorldTourEngine,
)

__all__ = [
    "BandHeroEngine",
    "DJHero2Engine",
    "DJHeroEngine",
    "EngineAdapter",
    "EngineCapabilities",
    "EngineRegistry",
    "GH3Engine",
    "GH5Engine",
    "GHAerosmithEngine",
    "MetallicaEngine",
    "SmashHitsEngine",
    "VanHalenEngine",
    "WarriorsOfRockEngine",
    "WorldTourEngine",
]
