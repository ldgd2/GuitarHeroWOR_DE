#!/usr/bin/env python3
"""Precompila con fxc los shaders HLSL del render nativo (cache/native_shaders/*.vs.hlsl / *.ps.hlsl -> .cso).

Uso:  python tools/precompile_shaders.py [carpeta]
      carpeta: por defecto re-wor/cache/native_shaders de este repositorio
      fxc.exe: variable de entorno FXC, el PATH o el Windows SDK mas reciente instalado
"""
import os
import shutil
import sys
import subprocess
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

RE_WOR = Path(__file__).resolve().parent.parent
DEFAULT_SHADERS_DIR = RE_WOR / "cache" / "native_shaders"


def find_fxc():
    if os.environ.get("FXC") and Path(os.environ["FXC"]).exists():
        return os.environ["FXC"]
    if p := shutil.which("fxc.exe"):
        return p
    kits = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Windows Kits" / "10" / "bin"
    cands = sorted(kits.glob("10.*/x64/fxc.exe"), reverse=True)
    return str(cands[0]) if cands else None


def compile_shader(fxc, shaders_dir, hlsl_file):
    name = hlsl_file.name
    if name.endswith(".vs.hlsl"):
        stage = "vs_5_0"
        cso_file = hlsl_file.with_name(name[:-7] + "vs.cso")
    elif name.endswith(".ps.hlsl"):
        stage = "ps_5_0"
        cso_file = hlsl_file.with_name(name[:-7] + "ps.cso")
    else:
        return name, "skipped"

    if cso_file.exists() and cso_file.stat().st_size > 0:
        return name, "cached"

    # Try optimization level 1 first
    cmd1 = [fxc, "/T", stage, "/E", "main", "/O1", "/nologo", "/I", str(shaders_dir), "/Fo", str(cso_file),
            str(hlsl_file)]
    res1 = subprocess.run(cmd1, capture_output=True, text=True)
    if res1.returncode == 0:
        return name, "ok (O1)"

    # Fallback to /Od (no optimizations) if fxc internal compiler error
    cmd2 = [fxc, "/T", stage, "/E", "main", "/Od", "/nologo", "/I", str(shaders_dir), "/Fo", str(cso_file),
            str(hlsl_file)]
    res2 = subprocess.run(cmd2, capture_output=True, text=True)
    if res2.returncode == 0:
        return name, "ok (Od)"

    return name, f"failed: {res2.stderr.strip() or res1.stderr.strip()}"


def main():
    shaders_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SHADERS_DIR
    fxc = find_fxc()
    if not fxc:
        print("Error: no se encuentra fxc.exe (instala el Windows SDK o define la variable de entorno FXC)")
        sys.exit(1)

    hlsl_files = list(shaders_dir.glob("*.hlsl"))
    hlsl_files = [f for f in hlsl_files if f.name.endswith(".vs.hlsl") or f.name.endswith(".ps.hlsl")]
    total = len(hlsl_files)
    print(f"Precompiling {total} HLSL shaders using 16 workers...")

    success = 0
    cached = 0
    failed = 0

    with ProcessPoolExecutor(max_workers=16) as executor:
        futures = {executor.submit(compile_shader, fxc, shaders_dir, f): f for f in hlsl_files}
        for future in as_completed(futures):
            name, status = future.result()
            if status == "cached":
                cached += 1
            elif status.startswith("ok"):
                success += 1
            else:
                failed += 1
                print(f"[{name}] {status}")

    print(f"\nDone: {success} newly compiled, {cached} already cached, {failed} failed out of {total} total.")


if __name__ == "__main__":
    main()
