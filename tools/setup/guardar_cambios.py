"""Guarda en el repositorio los cambios que viven en carpetas que git no sube, para que quien clone los tenga.

1. rexglue-sdk (re-wor/thirdparty/rexglue-sdk, lo descarga setup.bat): compara cada archivo de include/, src/,
   cmake/ y CMakeLists.txt con el SDK original de la version fijada en tools/setup/setup.ps1 y copia los distintos
   a re-wor/patches/rexglue-sdk (setup.bat los aplica al preparar un PC). El original se descarga una vez a
   re-wor/cache/rexsdk_original (solo esas carpetas). Funciona aunque tu copia del SDK no sea un clon de git.

2. Codigo generado (re-wor/generated, lo genera re_wor_codegen): lo vuelve a generar en una carpeta temporal y
   avisa de los archivos que no coinciden, es decir, editados a mano. Esos cambios se pierden al clonar: hay que
   pasarlos a re-wor/src/de/generated_fixes.cpp (sustituyendo la funcion) y regenerar. No toca generated/.

Uso:  python tools/setup/guardar_cambios.py [--solo-sdk | --solo-generado]
      (o setup.bat -GuardarParchesSDK)
"""
from __future__ import annotations

import argparse
import filecmp
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RE_WOR = ROOT / "re-wor"
SDK = RE_WOR / "thirdparty" / "rexglue-sdk"
PATCHES = RE_WOR / "patches" / "rexglue-sdk"
ORIGINAL = RE_WOR / "cache" / "rexsdk_original"
SDK_PARTS = ["include", "src", "cmake"]
SDK_FILES = ["CMakeLists.txt"]


def setup_value(name: str) -> str:
    """$RexUrl, $RexTag, $RexCommit de setup.ps1 (una sola fuente de la version del SDK)."""
    text = (ROOT / "tools" / "setup" / "setup.ps1").read_text(encoding="utf-8", errors="replace")
    m = re.search(rf'^\${name}\s*=\s*"([^"]+)"', text, re.M)
    if not m:
        sys.exit(f"no encuentro ${name} en tools/setup/setup.ps1")
    return m.group(1)


def git(*args: str, cwd: Path | None = None) -> str:
    r = subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def original_sdk() -> Path:
    url, tag, commit = setup_value("RexUrl"), setup_value("RexTag"), setup_value("RexCommit")
    if (ORIGINAL / ".git").exists() and git("rev-parse", "HEAD", cwd=ORIGINAL) == commit:
        return ORIGINAL
    shutil.rmtree(ORIGINAL, ignore_errors=True)
    ORIGINAL.parent.mkdir(parents=True, exist_ok=True)
    print(f"Descargando el SDK original {tag} (solo {', '.join(SDK_PARTS)})...")
    git("clone", "-q", "--depth", "1", "--branch", tag, "--filter=blob:none", "--sparse", url, str(ORIGINAL))
    git("sparse-checkout", "set", *SDK_PARTS, cwd=ORIGINAL)
    head = git("rev-parse", "HEAD", cwd=ORIGINAL)
    if head != commit:
        print(f"  [!] {tag} apunta a {head} y setup.ps1 espera {commit}: la etiqueta cambio en el original")
    return ORIGINAL


def save_sdk() -> int:
    if not SDK.exists():
        print("No hay rexglue-sdk en re-wor/thirdparty (ejecuta setup.bat).")
        return 0
    orig = original_sdk()
    mine = []
    for part in SDK_PARTS:
        mine += [f for f in (SDK / part).rglob("*") if f.is_file()]
    mine += [SDK / f for f in SDK_FILES if (SDK / f).is_file()]
    changed = []
    for f in mine:
        rel = f.relative_to(SDK)
        o = orig / rel
        if not o.exists() or not filecmp.cmp(f, o, shallow=False):
            changed.append(rel)
    copied = 0
    for rel in changed:
        dst = PATCHES / rel
        if dst.exists() and filecmp.cmp(SDK / rel, dst, shallow=False):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SDK / rel, dst)
        print(f"  {rel.as_posix()}")
        copied += 1
    same = [p.relative_to(PATCHES) for p in PATCHES.rglob("*") if p.is_file()
            and (orig / p.relative_to(PATCHES)).exists()
            and filecmp.cmp(p, orig / p.relative_to(PATCHES), shallow=False)]
    print(f"rexglue-sdk: {len(changed)} archivos distintos del original, {copied} copiados o actualizados en "
          f"re-wor/patches/rexglue-sdk")
    for p in same:
        print(f"  [!] re-wor/patches/rexglue-sdk/{p.as_posix()} es igual al original: sobra")
    if copied:
        print("Haz commit de re-wor/patches.")
    return 0


def rexglue_exe() -> Path | None:
    cands = sorted((SDK / "out").rglob("rexglue*.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def check_generated() -> int:
    gen = RE_WOR / "generated"
    if not (gen / "codegen.stamp").exists():
        print("No hay codigo generado (re-wor/generated): nada que comprobar.")
        return 0
    exe = rexglue_exe()
    if not exe:
        print("No encuentro rexglue.exe (compila el objetivo rexglue): no se comprueba re-wor/generated.")
        return 0
    out = RE_WOR / "out" / "codegen_check"
    shutil.rmtree(out, ignore_errors=True)
    cfg_src = (RE_WOR / "re_wor_config.toml").read_text(encoding="utf-8")
    cfg_text, n = re.subn(r'^out_directory_path\s*=\s*"[^"]*"', 'out_directory_path = "out/codegen_check"',
                          cfg_src, flags=re.M)
    if n != 1:
        print("re_wor_config.toml no tiene out_directory_path: no se comprueba re-wor/generated.")
        return 0
    # junto a re_wor_config.toml: el generador resuelve las rutas del manifiesto desde su carpeta
    cfg = RE_WOR / "re_wor_config.check.toml"
    cfg.write_text(cfg_text, encoding="utf-8")
    print("Regenerando el codigo en re-wor/out/codegen_check para compararlo...")
    try:
        r = subprocess.run([str(exe), "--log-level", "error", "codegen", str(cfg)], cwd=RE_WOR,
                           capture_output=True, text=True)
    finally:
        cfg.unlink(missing_ok=True)
    if r.returncode != 0:
        print(f"  [!] rexglue codegen fallo: {(r.stderr or r.stdout).strip()[:500]}")
        return 1
    edited = []
    for f in sorted(gen.iterdir()):
        if f.suffix in (".cpp", ".h") and (out / f.name).exists():
            if not filecmp.cmp(f, out / f.name, shallow=False):
                edited.append(f.name)
    if not edited:
        print("re-wor/generated coincide con lo que genera re_wor_codegen: no hay ediciones a mano.")
        return 0
    print(f"[!] {len(edited)} archivos de re-wor/generated estan editados a mano (se pierden al clonar):")
    for name in edited:
        print(f"    {name}")
    print("    Pasa esos cambios a re-wor/src/de/generated_fixes.cpp y vuelve a generar el codigo.")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--solo-sdk", action="store_true")
    ap.add_argument("--solo-generado", action="store_true")
    a = ap.parse_args()
    rc = 0
    if not a.solo_generado:
        rc |= save_sdk()
    if not a.solo_sdk:
        rc |= check_generated()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
