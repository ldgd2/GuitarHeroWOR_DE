"""Familia Neversoft GH5 (GH5 -> Band Hero, Warriors of Rock)."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from gh_suite.engines.base import EngineCapabilities, EngineRegistry
from gh_suite.engines.neversoft.world_tour import WorldTourEngine
from gh_suite.engines.neversoft.world_tour.engine import take_old_characters


# ---------------------------------------------------------------- personajes (CAS_Full_Body del juego)
_FB_MESH = 0x1E90C5A9          # mesh (clave de la ruta: la pieza es <ruta>.skin / <ruta>.tex)
_FB_SKELETON_PATH = 0xA590BA1B  # "skeletons/GH_Rocker_<nombre>.ske"
_FB_NAME = 0x77F49808          # frontend_desc (clave del texto en qs.pak)
_FB_FEMALE = 0xC833C263        # primer miembro sin nombre: c833c263 mujer, 53528665 hombre


def _ext_key(key: int, ext: str) -> int:
    """Clave de <ruta><ext> a partir de la clave de <ruta> (crc32 encadenado)."""
    import zlib

    return (~zlib.crc32(ext.encode(), (~key) & 0xFFFFFFFF)) & 0xFFFFFFFF


def _qb_dir(data_dir: Path) -> Path:
    for d in (data_dir / "compressed" / "PAK", data_dir / "pak"):
        if (d / "qb.pak.xen").is_file():
            return d
    raise FileNotFoundError(f"No existe qb.pak.xen en {data_dir}")


def _qs_texts(qb_dir: Path) -> dict[int, str]:
    import re

    from gh_suite.containers.neversoft.wor_pak import dechnk, read_pak

    p = qb_dir / "qs.pak.xen"
    if not p.is_file():
        return {}
    entries, _, _ = read_pak(dechnk(p.read_bytes()))
    out: dict[int, str] = {}
    for e in entries:
        if e.data[:2] != b"\xff\xfe":
            continue
        for ln in e.data[2:].decode("utf-16-le", "ignore").split("\n"):
            m = re.match(r'\s*([0-9a-fA-F]{8})\s+"(.*)"\s*$', ln)
            if m:
                out[int(m.group(1), 16)] = m.group(2)
    return out


def full_bodies(data_dir: Path) -> list[dict]:
    """Entradas de CAS_Full_Body del qb.pab de GH5 / Band Hero (en GH5 los offsets del .pak van sobre el .pab)."""
    import struct

    from gh_suite.containers.neversoft.cas_archive import qbkey
    from gh_suite.containers.neversoft.wor_pak import dechnk
    from gh_suite.formats.qb.qb_io import QbArray, QbFile, QbStruct

    qd = _qb_dir(data_dir)
    pak = dechnk((qd / "qb.pak.xen").read_bytes())
    pab = dechnk((qd / "qb.pab.xen").read_bytes())
    texts = _qs_texts(qd)
    want = qbkey("CAS_Full_Body")
    out: list[dict] = []
    for off in range(0, len(pak) - 31, 32):
        t, o, size = struct.unpack_from(">III", pak, off)
        if (size == 0 and o == 0) or t in (0x2CB3EF3B, 0xB524565F):
            break
        data = pab[o:o + size]
        if want.to_bytes(4, "big") not in data:
            continue
        try:
            item = QbFile(data).find(want)
        except Exception:
            continue
        if item is None or not isinstance(item.value, QbArray):
            continue
        for s in item.value.values:
            if not isinstance(s, QbStruct):
                continue
            mesh = s.get(_FB_MESH)
            if not isinstance(mesh, int):
                continue
            ske = s.get(_FB_SKELETON_PATH)
            ske = ske.decode("latin1") if isinstance(ske, bytes) else ""
            ske_name = Path(ske.replace("\\", "/")).name
            ske_name = ske_name[:-4] if ske_name.lower().endswith(".ske") else ske_name
            name = texts.get(s.get(_FB_NAME) or 0, "")
            name = name[2:] if name.startswith("\\L") else name
            out.append({
                "mesh": mesh,
                "skin_key": _ext_key(mesh, ".skin"),
                "tex_key": _ext_key(mesh, ".tex"),
                "skeleton": ske_name,
                "name": name.strip(),
                "female": s.get(0) == _FB_FEMALE,
            })
    return out


_INSTRUMENT_BONES = range(122, 128)   # guitarra / mastil / IK de las manos: cuelgan de la raiz


def wor_instrument_bones(ske: bytes, generic: bytes | None) -> bytes:
    """Algunos esqueletos de GH5 (GH_Rocker_JohnnyCash_1, GH_Rocker_M_Bellamy_1) traen la guitarra (huesos 122-127)
    en otro sitio que WoR: las manos van por IK a ella y los brazos salen retorcidos. Se copian los de WoR (posicion
    local, rotacion y matriz inversa de reposo), que no dependen del cuerpo."""
    if generic is None or len(ske) != len(generic) or len(ske) < 0x3480:
        return ske
    out = bytearray(ske)
    for i in _INSTRUMENT_BONES:
        for base, size in ((0x80, 16), (0x880, 16), (0x1080, 64), (0x3280, 4)):
            out[base + i * size: base + (i + 1) * size] = generic[base + i * size: base + (i + 1) * size]
    return bytes(out)


def rocker_skeletons(data_dir: Path) -> dict[str, bytes]:
    """Esqueletos de los personajes (global_rag_skel.pak): nombre en minusculas -> .ske con el formato de WoR.
    En el pak van comprimidos ('GZ', tamano, deflate desde el byte 16)."""
    import struct
    import zlib

    from gh_suite.containers.neversoft.cas_archive import qbkey
    from gh_suite.containers.neversoft.wor_pak import dechnk, read_pak

    qd = _qb_dir(data_dir)
    p = qd / "global_rag_skel.pak.xen"
    if not p.is_file():
        return {}
    by_key = {}
    entries, _, _ = read_pak(dechnk(p.read_bytes()))
    for e in entries:
        d = e.data
        if d[:2] == b"GZ":
            size = struct.unpack_from(">I", d, 4)[0]
            try:
                d = zlib.decompress(d[16:], -15)
            except zlib.error:
                continue
            if len(d) != size:
                continue
        by_key[e.fullname] = d
    names = set()
    for b in full_bodies(data_dir):
        if b["skeleton"]:
            names.add(b["skeleton"])
    out = {}
    for n in names:
        d = by_key.get(qbkey("skeletons\\" + n + ".ske"))
        if d is not None:
            out[n.lower()] = d
    return out



@EngineRegistry.register
class GH5Engine(WorldTourEngine):
    engine_id = "gh5"
    display_name = "Guitar Hero 5"
    family = "neversoft_gh5"
    parent_engine_id = "world_tour"
    ui_theme_id: ClassVar[str] = "guitar_hero_5"
    song_prefix: ClassVar[str] = "gh5"
    capabilities = EngineCapabilities(
        can_import_songs=True,
        can_import_ui=True,
        can_import_venues=True,
        can_convert_to_wor=True,
    )

    def _data_dir(self) -> Path:
        return self.root / "data" if (self.root / "data").is_dir() else self.root

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        data = root / "data" if (root / "data").is_dir() else root
        has_qb = (data / "pak" / "qb.pak.xen").is_file() or (data / "compressed" / "PAK" / "qb.pak.xen").is_file()
        return has_qb and ("gh5" in str(root).lower() or "hero 5" in str(root).lower())

    def list_songs(self) -> list[dict]:
        import gh5_song

        lista = gh5_song.canciones(self._data_dir())
        return [
            {
        "id": f"{self.song_prefix}_{k}",
        "short_name": k,
        "title": ficha.get("title", k),
        "artist": ficha.get("artist", ""),
        "engine": self.engine_id,
            }
            for k, (_path, ficha) in sorted(lista.items())
        ]

    def convert_songs(
        self,
        out_dir: str | Path,
        assets_dir: str | Path,
        *,
        keys_path: str | Path | None = None,
        songs: list[str] | None = None,
        force: bool = False,
        limit: int = 0,
    ) -> dict:
        import gh5_song
        from build_customs import plantilla_pak, source_hash
        from fsb_crypto import load_key_table
        from song_package import Cancion, busca, carpeta, lee_estado, motivo_editada

        src, out, assets = self._data_dir(), Path(out_dir), Path(assets_dir)
        keys_file = Path(keys_path) if keys_path else (assets.parent / "mods" / "_cache" / "wor_fsb_keys.bin")
        lista = gh5_song.canciones(src)
        pedidas = {c.lower().removeprefix(f"{self.song_prefix}_") for c in (songs or [])}
        orden = [n for n in lista if not pedidas or n in pedidas][: limit or None]

        molde = plantilla_pak(assets)
        table = load_key_table(keys_file)
        disco = gh5_song.AnimDisco(src)
        estado = lee_estado(out)

        converted, skipped, failed = [], [], []
        for n in orden:
            (s, ficha), ident = lista[n], f"{self.song_prefix}_{n}"
            h, ya = source_hash(s), busca(ident, out)
            if ya and not force:
                motivo = "ya convertida" if estado.get(ident) == h else motivo_editada(ident, ya.pak)
                if motivo:
                    skipped.append({"id": ident, "reason": motivo})
                    continue
            c = ya or Cancion(
                ident,
                **ficha,
                game=self.display_name,
                dir=carpeta(ident, self.engine_id, ficha["title"], out),
            )
            try:
                gh5_song.convierte(s, c, molde, assets, table, disco)
                converted.append(ident)
            except Exception as exc:  # noqa: BLE001
                failed.append({"id": ident, "error": str(exc)})

        return {"engine": self.engine_id, "converted": converted, "skipped": skipped, "failed": failed}

    def port_characters(
        self,
        out_dir: str | Path,
        *,
        assets_dir: str | Path | None = None,
        min_skin_size: int = 150_000,
        limit: int = 0,
    ) -> dict:
        """Extrae los personajes exclusivos de GH5 / Band Hero hacia `mods/characters/`.

        La lista sale de la tabla CAS_Full_Body del propio juego (qb.pab): cada entrada da la malla
        (pieza <malla>.skin y su textura <malla>.tex en cas_pieces), el esqueleto propio del personaje
        (skeletons/<nombre>.ske en global_rag_skel.pak) y su nombre (frontend_desc en qs.pak)."""
        import struct
        from gh_suite.containers.neversoft import cas_archive
        from gh_suite.formats.graphics import gh_scene, gh_tex

        def _shrink_x360_tex(raw_tex: bytes, max_bytes: int) -> bytes:
            if len(raw_tex) <= max_bytes or len(raw_tex) < 28:
                return raw_tex
            if struct.unpack_from(">I", raw_tex, 0)[0] != gh_tex.MAGIC:
                return raw_tex
            cnt = struct.unpack_from(">H", raw_tex, 6)[0]
            tbl = struct.unpack_from(">I", raw_tex, 8)[0]
            entries_info = []
            for i in range(cnt):
                o = tbl + i * gh_tex.ENTRY
                if o + gh_tex.ENTRY > len(raw_tex):
                    break
                mip_off, d3d_off, sz, off = struct.unpack_from(">IIII", raw_tex, o + 24)
                lvl0_sz = (mip_off - off) if (mip_off > off and (mip_off - off) < sz) else sz
                if lvl0_sz <= 0:
                    lvl0_sz = sz
                entries_info.append((d3d_off, lvl0_sz, off))
            if not entries_info:
                return raw_tex

            data_start = min(off for _, _, off in entries_info)
            out = bytearray(raw_tex[:data_start])
            for i, (d3d_off, lvl0_sz, off) in enumerate(entries_info):
                o = tbl + i * gh_tex.ENTRY
                new_off = len(out)
                out.extend(raw_tex[off : off + lvl0_sz])
                pad = (-len(out)) % gh_tex.PAGE
                out.extend(b"\x00" * pad)
                out[o + 20] = 1  # mipmaps = 1
                struct.pack_into(">I", out, o + 24, new_off + lvl0_sz)  # mip_off = fin de nivel 0
                struct.pack_into(">II", out, o + 32, lvl0_sz, new_off)
                if d3d_off + 48 <= len(out):
                    # mipmax = 0 esta en d4 (d3d_off + 28 + 16 = d3d_off + 44), bits 6..9
                    d4 = struct.unpack_from(">I", out, d3d_off + 44)[0]
                    struct.pack_into(">I", out, d3d_off + 44, d4 & ~(0xF << 6))
            return bytes(out)

        data_dir = self._data_dir()
        arch = data_dir / "pak" / "archive"
        pak_p, pab_p = arch / "cas_pieces.pak.xen", arch / "cas_pieces.pab.xen"
        if not pak_p.is_file() or not pab_p.is_file():
            raise FileNotFoundError(f"No existe cas_pieces en {arch}")

        wor_keys: set[int] = set()
        if assets_dir:
            wor_pak = Path(assets_dir) / "data" / "pak" / "archive" / "cas_pieces.pak.xen"
            if wor_pak.is_file():
                wrows, _ = cas_archive.read_index(wor_pak.read_bytes())
                wor_keys = {r.key for r in wrows if r.type == cas_archive.TYPE[".skin"]}

        rows, _ = cas_archive.read_index(pak_p.read_bytes())
        by_key = {r.key: r for r in rows}
        bodies = full_bodies(data_dir)
        skeletons = rocker_skeletons(data_dir)
        generic_ske: dict[bool, bytes] = {}
        if assets_dir:
            garch = Path(assets_dir) / "data" / "pak" / "archive"
            if (garch / "cas_globalarchive.pak.xen").is_file():
                grows, _ = cas_archive.read_index((garch / "cas_globalarchive.pak.xen").read_bytes())
                gkeys = {r.key: r for r in grows}
                for fem, nm in ((False, "Male"), (True, "Female")):
                    r = gkeys.get(cas_archive.piece_key(f"skeletons/GH_Rocker_{nm}", ".ske"))
                    if r is not None:
                        generic_ske[fem] = cas_archive.read_piece(garch / "cas_globalarchive.pab.xen", r)

        out_root = Path(out_dir)
        short_game = "GH5" if self.engine_id == "gh5" else self.display_name
        # Carpetas que genero antes este mismo porteador (Mesh=models/<motor>/...): se rehacen desde cero, pero
        # se conserva lo editado a mano (nombre del mod, del que sale el id registrado, y la descripcion)
        kept = take_old_characters(out_root, self.engine_id)
        exported: list[str] = []
        skipped: list[str] = []
        seen: set[int] = set()
        for body in bodies:
            skin_r = by_key.get(body["skin_key"])
            if skin_r is None or skin_r.key in wor_keys or skin_r.key in seen or skin_r.usize < min_skin_size:
                continue
            seen.add(skin_r.key)
            if limit and len(exported) >= limit:
                break
            skin_bytes = cas_archive.read_piece(pab_p, skin_r)
            if cas_archive.skin_format(skin_bytes) != "wor":
                skipped.append(f"{body['name']}: formato de malla desconocido")
                continue
            tex_r = by_key.get(body["tex_key"])
            ske_name = body["skeleton"]
            ske = skeletons.get(ske_name.lower()) if ske_name else None
            # con su propio esqueleto los huesos > 92 (dedos, ropa) son validos: no se remapean
            skin_bytes = gh_scene.gh5_to_wor(skin_bytes, remap_bones=ske is None)

            char_name = body["name"] or f"{self.display_name} {skin_r.key:08x}"
            folder_name = f"{short_game} - {char_name}"
            # el mismo nombre dos veces (variantes de un personaje): carpetas distintas
            n = 2
            while folder_name in {Path(e).name for e in exported}:
                folder_name = f"{short_game} - {char_name} ({n})"
                n += 1
            cid = f"{self.song_prefix}_{skin_r.key:08x}"
            char_dir = out_root / folder_name
            models_dir = char_dir / "Content" / "models" / self.engine_id
            models_dir.mkdir(parents=True, exist_ok=True)
            for old in models_dir.glob("*.xen"):
                old.unlink()
            (models_dir / f"{cid}.skin.xen").write_bytes(skin_bytes)
            if tex_r is not None:
                tex_bytes = _shrink_x360_tex(cas_archive.read_piece(pab_p, tex_r),
                                             max(1_000_000, 5_100_000 - len(skin_bytes)))
                (models_dir / f"{cid}.tex.xen").write_bytes(tex_bytes)
            ske_line = "CustomSkeleton=False\n"
            if ske is not None:
                ske = wor_instrument_bones(ske, generic_ske.get(bool(body.get("female"))))
                (models_dir / f"{ske_name}.ske.xen").write_bytes(ske)
                ske_line = f"CustomSkeleton=True\nSkeleton={ske_name}\n"
            prev = kept.get(char_name.lower(), {})
            desc = prev.get("desc", f"Personaje de {self.display_name}.")
            (char_dir / "character.ini").write_text(
                "[ModInfo]\n"
                f"Name={prev.get('mod_name', folder_name)}\n"
                f"Description=Personaje porteado desde {self.display_name} con gh_suite.\n"
                "Author=gh_suite\n"
                "Version=1.0\n\n"
                "[CharacterInfo]\n"
                f"Name={char_name}\n"
                f"Description={desc}\n"
                f"Gender={'Female' if body['female'] else 'Male'}\n"
                f"Mesh=models/{self.engine_id}/{cid}.skin\n"
                + ske_line,
                encoding="utf-8",
            )
            exported.append(str(char_dir))

        return {
            "engine": self.engine_id,
            "characters_exported": len(exported),
            "out_dir": str(out_root),
            "characters": exported,
            "skipped": skipped,
        }


@EngineRegistry.register
class BandHeroEngine(GH5Engine):
    engine_id = "band_hero"
    display_name = "Band Hero"
    parent_engine_id = "gh5"
    ui_theme_id = "band_hero"
    song_prefix = "bh"

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        data = root / "data" if (root / "data").is_dir() else root
        has_qb = (data / "pak" / "qb.pak.xen").is_file() or (data / "compressed" / "PAK" / "qb.pak.xen").is_file()
        return has_qb and "band" in str(root).lower()


@EngineRegistry.register
class WarriorsOfRockEngine(GH5Engine):
    engine_id = "warriors_of_rock"
    display_name = "Guitar Hero: Warriors of Rock"
    parent_engine_id = "gh5"
    ui_theme_id = "warriors_of_rock"
    song_prefix = "wor"

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        data = root / "data" if (root / "data").is_dir() else root
        return (data / "pak" / "qb.pak.xen").is_file() or (data / "songs").is_dir()

    def list_songs(self) -> list[dict]:
        from convert_wor_dlc import fichas

        text_paks = sorted(self.root.rglob("cdl*_text.pak.xen"))
        if not text_paks:
            songs_dir = self._data_dir() / "songs"
            if songs_dir.is_dir():
                return [
                    {"id": p.name.replace("_song.pak.xen", ""), "short_name": p.name, "engine": self.engine_id}
                    for p in sorted(songs_dir.glob("*_song.pak.xen"))
                ]
            return []
        return [
            {"id": k, "short_name": k, "title": v.get("title", k), "artist": v.get("artist", ""), "engine": self.engine_id}
            for k, v in sorted(fichas(text_paks).items())
        ]

    def convert_songs(
        self,
        out_dir: str | Path,
        assets_dir: str | Path,
        *,
        keys_path: str | Path | None = None,
        songs: list[str] | None = None,
        force: bool = False,
        limit: int = 0,
    ) -> dict:
        from convert_wor_dlc import convierte

        count = convierte([self.root], Path(out_dir))
        return {"engine": self.engine_id, "converted_dlc_count": count}

    def compile_wui_script(
        self,
        source: str,
        filename: str = "<interfaz>",
        *,
        layers: list[str] | None = None,
        screens: list[str] | None = None,
    ) -> bytes:
        from gh_suite.formats import ui_script as wui

        prog = wui.compile_or_raise(source, filename=filename, layers=layers, screens=screens)
        return prog.to_bytes()
