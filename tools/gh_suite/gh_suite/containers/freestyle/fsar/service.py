"""Servicios de inspección para archivos `.FAR`."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from gh_suite.containers.freestyle.fsar.reader import FsarReader


def summarize_far(path: str | Path) -> dict:
    reader = FsarReader.from_file(path)
    ext_counts = Counter((Path(e.path).suffix.lower() or "<sin_ext>") for e in reader.entries)
    total_uncompressed = sum(e.size for e in reader.entries)
    total_compressed = sum(e.compressed_size for e in reader.entries)
    return {
        "file": Path(path).name,
        "version": reader.header.version,
        "entry_count": reader.header.entry_count,
        "total_size": total_uncompressed,
        "compressed_size": total_compressed,
        "extensions": dict(sorted(ext_counts.items())),
        "sample_paths": [e.path for e in reader.entries[:6]],
    }
