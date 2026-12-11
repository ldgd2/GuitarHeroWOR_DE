"""Servicios de inspección para `DISC0.IMG` de DJ Hero 2."""
from __future__ import annotations

from pathlib import Path

from gh_suite.containers.freestyle.fsg_img.reader import FsgImageReader


def summarize_disc(root: str | Path) -> dict:
    reader = FsgImageReader.from_disc_dir(root)
    dirs = reader.list_directories()
    files = reader.list_files()
    root_listing = next((d for d in dirs if d.byte_offset == reader.header.root_dir_offset), None)
    return {
        "total_size_gb": round(reader.volume.total_size / (1024**3), 3),
        "version": reader.header.version,
        "toc_entries": len(reader.items),
        "directory_count": len(dirs),
        "file_count": len(files),
        "root_subdirs": list(root_listing.subdirs) if root_listing else [],
        "root_files": list(root_listing.files) if root_listing else [],
    }
