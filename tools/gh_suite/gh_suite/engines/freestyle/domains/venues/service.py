"""Servicio del dominio Venues: catálogo desde EnvList.xml y archivos Env*.FAR."""
from __future__ import annotations

from pathlib import Path

from gh_suite.containers.freestyle.fsar import FsarReader
from gh_suite.engines.freestyle.domains.venues.models import VenuePackage
from gh_suite.formats.manifests import ManifestReader
from gh_suite.formats.textures import ImgDecoder
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError


class VenuesService:
    def __init__(self, game_root: str | Path) -> None:
        self.root = Path(game_root)
        self.far_dir = self.root / "X360" / "FAR"
        self.env_xml = self.root / "common" / "Xml" / "EnvList.xml"

    def _find_matching_far(self, code_id: str, id_tag: str) -> Path | None:
        if not self.far_dir.is_dir():
            return None
        candidates = [
            self.far_dir / f"Env{int(code_id):02d}.FAR" if code_id.isdigit() else None,
            self.far_dir / f"{id_tag}.FAR",
        ]
        for cand in candidates:
            if cand is not None and cand.is_file():
                return cand
        return None

    def list_venues(self) -> list[VenuePackage]:
        if not self.env_xml.is_file():
            return []
        specs = ManifestReader.read_venues(self.env_xml)
        return [
            VenuePackage(
                code_id=s.code_id,
                id_tag=s.id_tag,
                entity_path=s.entity_path,
                ingame=s.ingame,
                ondisc=s.ondisc,
                far_path=self._find_matching_far(s.code_id, s.id_tag),
            )
            for s in specs
        ]

    def list_venue_fars(self) -> list[Path]:
        if not self.far_dir.is_dir():
            return []
        return sorted(p for p in self.far_dir.glob("Env*.FAR"))

    def export_venue_pngs(self, far_name_or_id: str, out_dir: str | Path) -> list[Path]:
        cand = self.far_dir / (far_name_or_id if far_name_or_id.endswith(".FAR") else f"{far_name_or_id}.FAR")
        if not cand.is_file() and far_name_or_id.isdigit():
            cand = self.far_dir / f"Env{int(far_name_or_id):02d}.FAR"
        if not cand.is_file():
            raise FileNotFoundError(f"No se encontró el venue FAR para {far_name_or_id!r}")

        reader = FsarReader.from_file(cand)
        out_root = Path(out_dir) / cand.stem
        exported: list[Path] = []
        for entry in reader.entries:
            if not entry.path.lower().endswith(".img"):
                continue
            try:
                png_path = (out_root / entry.path).with_suffix(".png")
                ImgDecoder.export_png(reader.read_bytes(entry), png_path)
                exported.append(png_path)
            except DjHeroError:
                continue
        return exported
