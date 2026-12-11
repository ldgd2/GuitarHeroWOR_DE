"""Contrato base polimórfico y registro de motores por familia."""
from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar


@dataclass(frozen=True)
class EngineCapabilities:
    can_import_songs: bool = False
    can_import_ui: bool = False
    can_import_venues: bool = False
    can_import_skins: bool = False
    can_export_png: bool = False
    can_convert_to_wor: bool = False


class EngineAdapter(ABC):
    """Clase padre de todos los motores soportados en gh_suite."""

    engine_id: ClassVar[str] = "base"
    display_name: ClassVar[str] = "Base Engine"
    family: ClassVar[str] = "generic"
    parent_engine_id: ClassVar[str | None] = None
    capabilities: ClassVar[EngineCapabilities] = EngineCapabilities()

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        return False

    def inspect_summary(self) -> dict:
        return {
            "engine_id": self.engine_id,
            "display_name": self.display_name,
            "family": self.family,
            "parent": self.parent_engine_id,
            "root": str(self.root),
            "capabilities": self.capabilities.__dict__,
        }

    def list_songs(self) -> list[dict]:
        return []

    def list_venues(self) -> list[dict]:
        return []

    def list_skins(self) -> list[dict]:
        return []

    def list_interfaces(self) -> list[dict]:
        return []

    def convert_songs(
        self,
        out_dir: str | Path,
        assets_dir: str | Path,
        *,
        keys_path: str | Path | None = None,
        songs: list[str] | None = None,
        force: bool = False,
        limit: int = 0,
    ) -> dict:
        raise NotImplementedError(f"{self.display_name} no soporta conversión de canciones hacia WoR")

    def convert_ui(
        self,
        out_dir: str | Path | None = None,
        *,
        base_root: str | Path | None = None,
        pieces: list[str] | None = None,
        inventory_only: bool = False,
    ) -> dict:
        raise NotImplementedError(f"{self.display_name} no soporta conversión de interfaz hacia WoR")

    def export_ui_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        raise NotImplementedError(f"{self.display_name} no soporta export_ui_pngs")

    def export_skin_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        raise NotImplementedError(f"{self.display_name} no soporta export_skin_pngs")

    def export_venue_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        raise NotImplementedError(f"{self.display_name} no soporta export_venue_pngs")


class EngineRegistry:
    """Registro polimórfico: resuelve cualquier juego o ruta sin cadenas if/elif externas."""

    _engines: dict[str, type[EngineAdapter]] = {}
    _detection_order: list[type[EngineAdapter]] = []

    @classmethod
    def register(cls, adapter_cls: type[EngineAdapter]) -> type[EngineAdapter]:
        cls._engines[adapter_cls.engine_id] = adapter_cls
        if adapter_cls not in cls._detection_order:
            cls._detection_order.append(adapter_cls)
        return adapter_cls

    @classmethod
    def get(cls, engine_id: str) -> type[EngineAdapter]:
        key = engine_id.lower()
        if key not in cls._engines:
            raise KeyError(f"Motor desconocido: {engine_id!r}. Disponibles: {sorted(cls._engines)}")
        return cls._engines[key]

    @classmethod
    def list_engines(cls) -> list[type[EngineAdapter]]:
        return list(cls._engines.values())

    @classmethod
    def detect(cls, root: str | Path) -> EngineAdapter:
        path = Path(root)
        # Se evaluan primero las subclases mas especificas (hijos antes que padres)
        for adapter_cls in reversed(cls._detection_order):
            if adapter_cls.matches_path(path):
                return adapter_cls(path)
        raise ValueError(f"No se pudo reconocer el motor en {path}")
