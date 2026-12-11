"""Lector de contenedores de shaders (.psl/.vsl de DJ Hero) y wrapper de xenos2hlsl (Neversoft)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import subprocess


@dataclass(frozen=True)
class FsgShaderTable:
    variant_count: int
    offsets: tuple[int, ...]
    total_size: int


def parse_fsg_shader_table(raw: bytes) -> FsgShaderTable:
    if len(raw) < 8:
        return FsgShaderTable(variant_count=0, offsets=(), total_size=len(raw))
    first = struct.unpack_from(">I", raw, 0)[0]
    offsets: list[int] = []
    if first == 0:
        for pos in range(0, min(len(raw), 256), 4):
            val = struct.unpack_from(">I", raw, pos)[0]
            if pos > 0 and (val <= offsets[-1] or val >= len(raw)):
                break
            offsets.append(val)
    return FsgShaderTable(variant_count=len(offsets), offsets=tuple(offsets), total_size=len(raw))


def find_xenos2hlsl(repo_root: Path) -> Path | None:
    for cand in (
        repo_root / "re-wor" / "out" / "build" / "win-amd64-relwithdebinfo" / "xenos2hlsl.exe",
        repo_root / "re-wor" / "out" / "build" / "win-amd64-debug" / "xenos2hlsl.exe",
    ):
        if cand.is_file():
            return cand
    return None


def translate_xenos_shader(repo_root: Path, shader_path: str | Path, out_hlsl: str | Path) -> Path:
    exe = find_xenos2hlsl(repo_root)
    if exe is None:
        raise FileNotFoundError("No se encontró xenos2hlsl.exe compilado en re-wor/out/build/")
    subprocess.run([str(exe), str(shader_path), str(out_hlsl)], check=True)
    return Path(out_hlsl)
