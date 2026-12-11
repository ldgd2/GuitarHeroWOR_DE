"""Rutas del proyecto y ajustes de la herramienta."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2]
CONVERTER = TOOLS / "gh_suite"
if str(CONVERTER) not in sys.path:
    sys.path.insert(0, str(CONVERTER))


@dataclass
class Workspace:
    root: Path                                   # GuitarHeroWOR_DE/
    game: Path = field(init=False)               # re-wor/
    assets: Path = field(init=False)             # re-wor/assets
    mods: Path = field(init=False)               # re-wor/mods
    config: Path = field(init=False)             # re-wor/re_wor_de.toml (orden/estado de mods)
    cache: Path = field(init=False)              # re-wor/mods/_cache
    keys: Path = field(init=False)               # tabla de claves FSB de WoR
    settings_path: Path = field(init=False)

    def __post_init__(self):
        self.game = self.root / "re-wor"
        self.assets = self.game / "assets"
        self.mods = self.game / "mods"
        self.config = self.game / "re_wor_de.toml"
        self.cache = self.mods / "_cache"
        self.keys = self.cache / "wor_fsb_keys.bin"
        self.settings_path = TOOLS / "wormod" / "data" / "settings.json"

    @classmethod
    def default(cls) -> "Workspace":
        return cls(TOOLS.parent)

    # ---------------------------------------------------------------- ajustes
    def settings(self) -> dict:
        try:
            return json.loads(self.settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def save_settings(self, data: dict) -> None:
        self.settings_path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    # Las carpetas dentro del repo se guardan RELATIVAS a la raiz ("song"), para que settings.json sirva en
    # cualquier PC; las de fuera (Descargas, otro disco...) se guardan tal cual.
    def _rel(self, folder: Path) -> str:
        folder = Path(folder)
        try:
            return folder.resolve().relative_to(self.root.resolve()).as_posix()
        except ValueError:
            return str(folder)

    def _abs(self, p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else self.root / q

    def song_sources(self) -> list[Path]:
        """Carpetas donde se buscan canciones custom de WTDE (por defecto GuitarHeroWOR_DE/song)."""
        src = self.settings().get("song_sources") or ["song"]
        return [self._abs(p) for p in src]

    def add_song_source(self, folder: Path) -> None:
        s = self.settings()
        src = [self._rel(self._abs(p)) for p in (s.get("song_sources") or ["song"])]
        if self._rel(folder) not in src:
            src.append(self._rel(folder))
        s["song_sources"] = src
        self.save_settings(s)

    def remove_song_source(self, folder: Path) -> None:
        s = self.settings()
        src = [self._rel(self._abs(p)) for p in (s.get("song_sources") or ["song"])]
        s["song_sources"] = [p for p in src if self._abs(p).resolve() != Path(folder).resolve()]
        self.save_settings(s)

    def check(self) -> list[str]:
        """Problemas que impiden trabajar (texto para mostrar)."""
        out = []
        if not (self.assets / "data").is_dir():
            out.append(f"No se encuentra el juego extraido en {self.assets}")
        if not self.keys.exists():   # se saca sola del default.xex de tu copia
            try:
                import sys
                sys.path.insert(0, str(TOOLS / "gh_suite"))
                from extract_keys import ensure
                ensure(self.keys, self.assets / "default.xex")
            except Exception:  # noqa: BLE001
                pass
        if not self.keys.exists():
            out.append(f"Falta la tabla de claves de audio ({self.keys}); el audio de las canciones no se "
                       "podra convertir")
        return out
