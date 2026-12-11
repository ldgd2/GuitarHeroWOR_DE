"""Servicio del dominio Skins: catálogo y exportación de decks/skins/DJs."""
from __future__ import annotations

from pathlib import Path

from gh_suite.containers.freestyle.fsar import FsarReader
from gh_suite.engines.freestyle.domains.skins.models import DeckSkinPackage
from gh_suite.formats.manifests import DjCharacterSpec, ManifestReader
from gh_suite.formats.textures import ImgDecoder
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError


class SkinsService:
    def __init__(self, game_root: str | Path) -> None:
        self.root = Path(game_root)
        self.far_dir = self.root / "X360" / "FAR"
        self.dj_list_xml = self.root / "common" / "Xml" / "DJList.xml"

    def list_djs(self) -> list[DjCharacterSpec]:
        if not self.dj_list_xml.is_file():
            return []
        return ManifestReader.read_djs(self.dj_list_xml)

    def list_skin_packages(self) -> list[DeckSkinPackage]:
        if not self.far_dir.is_dir():
            return []
        packages: list[DeckSkinPackage] = []
        for far in sorted(self.far_dir.glob("*.FAR")):
            low = far.stem.lower()
            if "deck" in low and "skin" in low:
                kind = "deck_skin"
            elif low.startswith("deck"):
                kind = "deck"
            elif "costume" in low or "skin" in low:
                kind = "costume"
            else:
                continue
            reader = FsarReader.from_file(far)
            tex_count = sum(1 for e in reader.entries if e.path.lower().endswith(".img"))
            packages.append(
                DeckSkinPackage(
                    name=far.stem,
                    far_path=far,
                    kind=kind,
                    texture_count=tex_count,
                    total_files=len(reader.entries),
                )
            )
        return packages

    def export_skin_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        target_far = self.far_dir / f"{package_name}.FAR"
        if not target_far.is_file():
            matches = [p.far_path for p in self.list_skin_packages() if p.name.lower() == package_name.lower()]
            if not matches:
                raise FileNotFoundError(f"No existe el paquete de skin {package_name!r} en {self.far_dir}")
            target_far = matches[0]

        reader = FsarReader.from_file(target_far)
        out_root = Path(out_dir) / target_far.stem
        exported: list[Path] = []
        for entry in reader.entries:
            if not entry.path.lower().endswith(".img"):
                continue
            raw = reader.read_bytes(entry)
            png_path = (out_root / entry.path).with_suffix(".png")
            try:
                ImgDecoder.export_png(raw, png_path)
                exported.append(png_path)
            except DjHeroError:
                continue
        return exported
