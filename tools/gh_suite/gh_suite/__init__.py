"""Suite modular unificada por capacidades y jerarquia de motores Guitar Hero / DJ Hero."""
from __future__ import annotations

import sys
from pathlib import Path

_PKG = Path(__file__).resolve().parent
_LAYERS = (
    _PKG.parent,
    _PKG / "containers" / "neversoft",
    _PKG / "containers" / "freestyle",
    _PKG / "formats" / "qb",
    _PKG / "formats" / "audio",
    _PKG / "formats" / "graphics",
    _PKG / "formats" / "charts",
    _PKG / "formats" / "animation",
    _PKG / "formats" / "manifests",
    _PKG / "formats" / "textures",
    _PKG / "formats",
    _PKG / "engines" / "neversoft" / "gh3",
    _PKG / "engines" / "neversoft" / "world_tour",
    _PKG / "engines" / "neversoft" / "world_tour" / "ui" / "core",
    _PKG / "engines" / "neversoft" / "world_tour" / "ui" / "compiler",
    _PKG / "engines" / "neversoft" / "world_tour" / "ui" / "porters",
    _PKG / "engines" / "neversoft" / "gh5",
    _PKG / "engines" / "freestyle",
    _PKG / "converting" / "cli",
)
for _p in _LAYERS:
    _s = str(_p)
    if _s not in sys.path:
        sys.path.insert(0, _s)

__all__ = ["__version__"]
__version__ = "0.1.0"
