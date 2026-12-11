"""Servicio del dominio Interfaces: menús 3D, HUDs y pantallas Splash."""
from __future__ import annotations

from pathlib import Path

from gh_suite.containers.freestyle.fsar import FsarReader
from gh_suite.engines.freestyle.domains.interfaces.models import InterfacePackage
from gh_suite.formats.textures import ImgDecoder
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError


class InterfacesService:
    def __init__(self, game_root: str | Path) -> None:
        self.root = Path(game_root)
        self.far_dir = self.root / "X360" / "FAR"
        self.splash_dir = self.root / "X360" / "Art" / "Splash"

    def list_interfaces(self) -> list[InterfacePackage]:
        items: list[InterfacePackage] = []
        if self.far_dir.is_dir():
            for far in sorted(self.far_dir.glob("*.FAR")):
                low = far.stem.lower()
                if "menusystem" in low or "frontend" in low:
                    kind = "menu_3d"
                elif "hud" in low:
                    kind = "hud"
                elif "tutorial" in low:
                    kind = "tutorial"
                else:
                    continue
                reader = FsarReader.from_file(far)
                tex = sum(1 for e in reader.entries if e.path.lower().endswith(".img"))
                msb = sum(1 for e in reader.entries if e.path.lower().endswith(".msb"))
                items.append(
                    InterfacePackage(
                        name=far.stem,
                        kind=kind,
                        path=far,
                        texture_count=tex,
                        screen_count=msb,
                        total_files=len(reader.entries),
                    )
                )

        if self.splash_dir.is_dir():
            splash_imgs = sorted(self.splash_dir.glob("*.img"))
            if splash_imgs:
                items.append(
                    InterfacePackage(
                        name="Art_Splash",
                        kind="splash",
                        path=self.splash_dir,
                        texture_count=len(splash_imgs),
                        screen_count=0,
                        total_files=len(splash_imgs),
                    )
                )
        return items

    def export_interface_pngs(self, name: str, out_dir: str | Path) -> list[Path]:
        if name.lower() in {"art_splash", "splash"}:
            out_root = Path(out_dir) / "Art_Splash"
            exported: list[Path] = []
            for img_file in sorted(self.splash_dir.glob("*.img")):
                try:
                    png_path = (out_root / img_file.name).with_suffix(".png")
                    ImgDecoder.export_png(img_file.read_bytes(), png_path)
                    exported.append(png_path)
                except DjHeroError:
                    continue
            return exported

        target = self.far_dir / (name if name.endswith(".FAR") else f"{name}.FAR")
        if not target.is_file():
            raise FileNotFoundError(f"No se encontró paquete de interfaz {name!r}")

        reader = FsarReader.from_file(target)
        out_root = Path(out_dir) / target.stem
        exported = []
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
