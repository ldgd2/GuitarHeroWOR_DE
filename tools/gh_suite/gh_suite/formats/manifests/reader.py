"""Lectores XML para `DJList.xml`, `EnvList.xml` y `SamplePackList.xml`."""
from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from gh_suite.formats.manifests.models import DjCharacterSpec, SamplePackSpec, VenueSpec


def _text(node: ET.Element, tag: str, default: str = "") -> str:
    el = node.find(tag)
    return el.text.strip() if el is not None and el.text else default


class ManifestReader:
    """Parsea los catálogos XML oficiales de DJ Hero."""

    @staticmethod
    def read_djs(xml_path: str | Path) -> list[DjCharacterSpec]:
        root = ET.parse(xml_path).getroot()
        out: list[DjCharacterSpec] = []
        for dj in root.findall("DJ"):
            costumes = tuple(
                c.attrib.get("Name") or _text(c, "IDTag") or _text(c, "CostumeENT")
                for c in dj.findall(".//Costume")
                if (c.attrib.get("Name") or _text(c, "IDTag") or _text(c, "CostumeENT"))
            )
            out.append(
                DjCharacterSpec(
                    code_id=_text(dj, "CodeID"),
                    id_tag=_text(dj, "IDTag"),
                    name_key=_text(dj, "Name"),
                    bio_key=_text(dj, "Biog"),
                    costumes=costumes,
                )
            )
        return out

    @staticmethod
    def read_venues(xml_path: str | Path) -> list[VenueSpec]:
        root = ET.parse(xml_path).getroot()
        out: list[VenueSpec] = []
        for env in root.findall("Environment"):
            out.append(
                VenueSpec(
                    code_id=_text(env, "CodeID"),
                    id_tag=_text(env, "IDTag"),
                    name_key=_text(env, "Name"),
                    entity_path=_text(env, "EnvironmentENT"),
                    ingame=env.attrib.get("ingame") == "1",
                    ondisc=env.attrib.get("ondisc") == "1",
                    is_tutorial=_text(env, "IsTutorialEnvironment") == "1",
                )
            )
        return out

    @staticmethod
    def read_sample_packs(xml_path: str | Path) -> list[SamplePackSpec]:
        root = ET.parse(xml_path).getroot()
        return [
            SamplePackSpec(
                name=sp.attrib.get("Name", ""),
                path=sp.attrib.get("Path", ""),
            )
            for sp in root.findall("SamplePack")
        ]
