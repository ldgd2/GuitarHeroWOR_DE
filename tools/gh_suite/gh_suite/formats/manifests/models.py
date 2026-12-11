"""Modelos tipados para manifiestos XML de DJ Hero."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DjCharacterSpec:
    code_id: str
    id_tag: str
    name_key: str
    bio_key: str
    costumes: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class VenueSpec:
    code_id: str
    id_tag: str
    name_key: str
    entity_path: str
    ingame: bool
    ondisc: bool
    is_tutorial: bool


@dataclass(frozen=True)
class SamplePackSpec:
    name: str
    path: str
