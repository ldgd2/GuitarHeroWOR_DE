"""Familia Neversoft GH3 (GH3 -> Aerosmith): GOD/XDVDFS e importación de batalla."""
from __future__ import annotations

from pathlib import Path

from gh_suite.engines.base import EngineAdapter, EngineCapabilities, EngineRegistry


@EngineRegistry.register
class GH3Engine(EngineAdapter):
    engine_id = "gh3"
    display_name = "Guitar Hero III: Legends of Rock"
    family = "neversoft_gh3"
    parent_engine_id = None
    capabilities = EngineCapabilities(
        can_import_songs=True,
        can_import_ui=True,
        can_convert_to_wor=True,
    )

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        if (root / "Data0000").is_file() or any(root.glob("*.data")):
            return True
        data = root / "DATA" if (root / "DATA").is_dir() else root
        return (data / "PAK" / "qb.pak.xen").is_file() and not (data / "PAK" / "qs.pak.xen").is_file()

    def load_global_zone(self) -> tuple[bytes, bytes]:
        from gh_suite.engines.neversoft.gh3.battle import load_global_zone

        return load_global_zone(self.root)

    def import_battle_assets(self) -> int:
        from gh_suite.engines.neversoft.gh3.battle import main as battle_main

        return battle_main([str(self.root)])

    def list_songs(self) -> list[dict]:
        from gh_suite.containers.neversoft.wor_pak import dechnk, read_pak
        from gh_suite.formats.qb.qb_io import QbFile, QbStruct
        from gh_suite.formats.charts.wt_chart import qbkey

        pak_bytes, _pab = self.load_global_zone()
        entries, _ = read_pak(dechnk(pak_bytes))
        k_list = qbkey("gh3_songlist_props")
        out: list[dict] = []
        for e in entries:
            if e.type != qbkey(".qb"):
                continue
            for it in QbFile(e.data).items:
                if it.name == k_list and isinstance(it.value, QbStruct):
                    for m in it.value.members:
                        if isinstance(m.value, QbStruct):
                            title = m.value.get(qbkey("title")) or str(m.name)
                            artist = m.value.get(qbkey("artist")) or ""
                            out.append({"id": f"gh3_{m.name:08x}", "title": str(title), "artist": str(artist), "engine": self.engine_id})
        return out


@EngineRegistry.register
class GHAerosmithEngine(GH3Engine):
    engine_id = "aerosmith"
    display_name = "Guitar Hero: Aerosmith"
    parent_engine_id = "gh3"

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        return super().matches_path(root) and "aerosmith" in str(root).lower()
