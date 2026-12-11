"""Familia Neversoft World Tour (World Tour -> Smash Hits, Van Halen, Metallica)."""
from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from gh_suite.engines.base import EngineAdapter, EngineCapabilities, EngineRegistry


def take_old_characters(out_root: Path, engine_id: str) -> dict[str, dict]:
    """Borra las carpetas de personajes que genero gh_suite para este motor (Mesh=models/<motor>/...) y devuelve,
    por nombre del personaje, el nombre del mod y la descripcion que tenian (pueden estar editados a mano)."""
    import shutil

    kept: dict[str, dict] = {}
    if not out_root.is_dir():
        return kept
    for ini in out_root.glob("*/character.ini"):
        txt = ini.read_text(encoding="utf-8", errors="replace")
        vals: dict[tuple[str, str], str] = {}
        sec = ""
        for ln in txt.splitlines():
            ln = ln.strip()
            if ln.startswith("[") and ln.endswith("]"):
                sec = ln[1:-1].lower()
            elif "=" in ln:
                k, v = ln.split("=", 1)
                vals.setdefault((sec, k.strip().lower()), v.strip())
        if vals.get(("modinfo", "author")) != "gh_suite":
            continue
        if not vals.get(("characterinfo", "mesh"), "").lower().startswith(f"models/{engine_id}/"):
            continue
        name = vals.get(("characterinfo", "name"), "")
        info = {"mod_name": vals.get(("modinfo", "name"), "")}
        desc = vals.get(("characterinfo", "description"), "")
        if desc and not desc.startswith("Personaje de "):
            info["desc"] = desc
        if name and info["mod_name"]:
            kept[name.lower()] = info
        shutil.rmtree(ini.parent)
    return kept


def _material_textures(skin: bytes) -> set[int]:
    """Claves de todas las texturas que piden los materiales de una escena .skin (WT o WoR)."""
    import struct

    from gh_suite.formats.graphics import gh_scene

    try:
        L = gh_scene.layout(skin)
    except ValueError:
        return set()
    out: set[int] = set()
    o = L.mat_start + 16
    for _chk, _tpl, sz in gh_scene.materials(skin, L):
        m = skin[o:o + sz]
        if len(m) >= 0x90:
            tx_n, tx_o = struct.unpack_from(">II", m, 0x88)
            if 0 < tx_n <= 16 and tx_o + 4 * tx_n <= len(m):
                out.update(k for k in struct.unpack_from(f">{tx_n}I", m, tx_o) if k)
        o += sz
    return out


def _pretty_name(internal: str) -> str:
    """'M_Folk_Special' -> 'Folk Special', 'BoneMan_Female' -> 'BoneMan Female'."""
    import re

    n = re.split(r"[/\\]", internal)[-1].split(".")[0]
    n = re.sub(r"^(?:[MF]_)", "", n)
    n = n.replace("_", " ").strip()
    return n or internal


@EngineRegistry.register
class WorldTourEngine(EngineAdapter):
    engine_id = "world_tour"
    display_name = "Guitar Hero World Tour"
    family = "neversoft_wt"
    parent_engine_id = None
    ui_theme_id: ClassVar[str] = "world_tour"
    song_prefix: ClassVar[str] = "wt"
    capabilities = EngineCapabilities(
        can_import_songs=True,
        can_import_ui=True,
        can_import_venues=True,
        can_convert_to_wor=True,
    )

    def _data_dir(self) -> Path:
        return self.root / "DATA" if (self.root / "DATA").is_dir() else self.root

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        data = root / "DATA" if (root / "DATA").is_dir() else root
        return ((data / "PAK" / "qb.pak.xen").is_file() and (data / "PAK" / "qs.pak.xen").is_file()) or (
            (data / "COMPRESSED" / "PAK" / "qb.pak.xen").is_file()
            and (data / "COMPRESSED" / "PAK" / "qs.pak.xen").is_file()
        )

    def _enrich_song_list(self, lista: dict[str, dict]) -> dict[str, dict]:
        from ghwt_metadata import GHWT_SONGS

        return {k: {**v, **GHWT_SONGS.get(k, {})} for k, v in lista.items()}

    def list_songs(self) -> list[dict]:
        import lista_juego

        src = self._data_dir()
        lista = self._enrich_song_list(lista_juego.canciones(src))
        return [
            {
                "id": f"{self.song_prefix}_{k}",
                "short_name": k,
                "title": v.get("title", k),
                "artist": v.get("artist", ""),
                "engine": self.engine_id,
            }
            for k, v in sorted(lista.items())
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
        import anim_origen
        import lista_juego
        from build_customs import convierte, plantilla_pak, source_hash
        from fsb_crypto import load_key_table
        from song_package import Cancion, busca, carpeta, lee_estado, motivo_editada, repetida
        from wt_song import find_songs

        src, out, assets = self._data_dir(), Path(out_dir), Path(assets_dir)
        keys_file = Path(keys_path) if keys_path else (assets.parent / "mods" / "_cache" / "wor_fsb_keys.bin")
        lista = self._enrich_song_list(lista_juego.canciones(src))
        pedidas = {c.lower().removeprefix(f"{self.song_prefix}_") for c in (songs or [])}

        found: dict[str, Path] = {}
        for s in find_songs(src):
            n = s.name.lower().strip()
            if n in lista and (not pedidas or n in pedidas):
                found.setdefault(n, s)

        orden = sorted(found)[: limit or None]
        origen = anim_origen.asegura(src)
        molde = plantilla_pak(assets)
        table = load_key_table(keys_file)
        estado = lee_estado(out)

        converted, skipped, failed = [], [], []
        for n in orden:
            s, ident = found[n], f"{self.song_prefix}_{n}"
            h, ya = source_hash(s), busca(ident, out)
            if ya and not force:
                motivo = "ya convertida" if estado.get(ident) == h else motivo_editada(ident, ya.pak)
                if motivo:
                    skipped.append({"id": ident, "reason": motivo})
                    continue
            if not ya and n not in pedidas:
                otra = repetida(lista[n]["title"], lista[n].get("artist", ""), ident, out)
                if otra:
                    skipped.append({"id": ident, "reason": f"repetida en {otra.dir.name}"})
                    continue
            c = ya or Cancion(
                ident,
                **lista[n],
                game=self.display_name,
                dir=carpeta(ident, self.engine_id, lista[n]["title"], out),
            )
            try:
                convierte(s, c, molde, assets, table, origen)
                converted.append(ident)
            except Exception as exc:  # noqa: BLE001
                failed.append({"id": ident, "error": str(exc)})

        return {"engine": self.engine_id, "converted": converted, "skipped": skipped, "failed": failed}

    def list_interfaces(self) -> list[dict]:
        return [{"theme_id": self.ui_theme_id, "engine": self.engine_id, "source": str(self.root)}]

    def list_venues(self) -> list[dict]:
        src = self._data_dir()
        for folder_name in ("ZONES", "zones"):
            zdir = src / folder_name
            if zdir.is_dir():
                return [
                    {
                        "id": p.name.replace(".pak.xen", ""),
                        "pak": str(p),
                        "size": p.stat().st_size,
                        "engine": self.engine_id,
                    }
                    for p in sorted(zdir.glob("*.pak.xen"))
                ]
        return []

    def convert_ui(
        self,
        out_dir: str | Path | None = None,
        *,
        base_root: str | Path | None = None,
        pieces: list[str] | None = None,
        inventory_only: bool = False,
    ) -> dict:
        import piezas
        from juego import Juego
        from port_gh_ui import TEMAS, inventario
        from port_ghwt_ui import WOR_DATA, load_keys

        base = Juego("world_tour", Path(base_root)) if base_root and self.ui_theme_id != "world_tour" else None
        j = Juego(self.ui_theme_id, self.root, base)
        if self.ui_theme_id == "world_tour":
            piezas.actualiza_contrato(j)
        t = piezas.Taller(j, WOR_DATA, load_keys(), zonas=not inventory_only)
        estado = piezas.construye(t, list(pieces) if pieces else None)
        informe = inventario(t, estado)
        if inventory_only:
            return {"engine": self.engine_id, "theme_id": self.ui_theme_id, "report": informe, "estado": estado}
        if all(estado.values()):
            raise RuntimeError(f"{self.ui_theme_id}: no se ha podido hacer ninguna pieza\n{informe}")

        destino = Path(out_dir) if out_dir else (TEMAS / j.f["tema"])
        piezas.escribe(t, destino)
        (destino / "LEEME.txt").write_text(informe + "\n\n" + "\n".join(t.log) + "\n", encoding="utf-8")
        return {"engine": self.engine_id, "theme_id": self.ui_theme_id, "out_dir": str(destino), "estado": estado}

    def port_characters(
        self,
        out_dir: str | Path,
        *,
        assets_dir: str | Path | None = None,
        min_skin_size: int = 150_000,
        limit: int = 0,
    ) -> dict:
        """Extrae los cuerpos completos de `DATA/PAK/CAS/cas_full_parts.pak.xen` hacia `mods/characters/`.

        Cada malla va con la textura que tiene su mismo nombre en el pak (no la de la misma posicion). Si la malla
        ya existe en WoR (cas_pieces) se usan la malla y la textura de WoR. Las texturas que piden los materiales y
        no estan ni en su .tex ni en global_model_tex de WoR se copian de los paks del juego. Los instrumentos
        (microfono con pie, etc.) no son personajes y se saltan."""
        import re
        import zlib

        from gh_suite.containers.neversoft import cas_archive
        from gh_suite.containers.neversoft.wor_pak import dechnk, read_pak
        from gh_suite.formats.graphics import gh_scene, gh_tex

        data_dir = self._data_dir()
        full_parts = data_dir / "PAK" / "CAS" / "cas_full_parts.pak.xen"
        if not full_parts.is_file():
            raise FileNotFoundError(f"No existe {full_parts}")

        def unpack(d: bytes) -> bytes:
            return zlib.decompress(d[16:], -15) if d[:2] == b"GZ" else d

        # nombres internos: cadenas del qb (rutas de mallas, ids) por su clave
        names: dict[int, str] = {}
        qb_dir = next((p for p in (data_dir / "COMPRESSED" / "PAK", data_dir / "pak") if (p / "qb.pab.xen").is_file()),
                      None)
        if qb_dir is not None:
            blob = dechnk((qb_dir / "qb.pab.xen").read_bytes())
            for s in set(re.findall(rb"[A-Za-z0-9_/\\.]{4,96}", blob)):
                t = s.decode("latin1")
                for c in (t, re.split(r"[/\\]", t)[-1].split(".")[0]):
                    names.setdefault(cas_archive.qbkey(c), c)

        skins: dict[int, tuple[int, bytes]] = {}       # nombre -> (clave de la malla, malla)
        texs: dict[int, tuple[int, bytes]] = {}        # nombre -> (clave de la textura, textura)
        entries, _, _ = read_pak(dechnk(full_parts.read_bytes()))
        for e in entries:
            d = unpack(e.data)
            if len(d) >= 8 and d[4:8] == b"\xfa\xaa\xba\xca":
                skins[e.name] = (e.fullname, d)
            elif d[:4] == b"\xfa\xce\xca\xa7":
                texs[e.name] = (e.fullname, d)

        wor_rows: dict[int, cas_archive.Row] = {}
        wor_pab = None
        wor_global: set[int] = set()
        if assets_dir:
            arch = Path(assets_dir) / "data" / "pak" / "archive"
            if (arch / "cas_pieces.pak.xen").is_file():
                wor_rows = {r.key: r for r in cas_archive.read_index((arch / "cas_pieces.pak.xen").read_bytes())[0]}
                wor_pab = arch / "cas_pieces.pab.xen"
            gm = Path(assets_dir) / "data" / "pak" / "global_model_tex.pak.xen"
            if gm.is_file():
                for e in read_pak(dechnk(gm.read_bytes()))[0]:
                    wor_global |= gh_tex.x360_keys(unpack(e.data))

        game_tex: dict[int, dict] | None = None

        def game_textures() -> dict[int, dict]:
            """Todas las texturas de los paks del juego (sin canciones), por clave."""
            nonlocal game_tex
            if game_tex is None:
                game_tex = {}
                for p in sorted(data_dir.rglob("*.pak.xen")):
                    if "song" in p.name.lower() or p.stat().st_size > 200_000_000:
                        continue
                    try:
                        ents = read_pak(dechnk(p.read_bytes()))[0]
                    except Exception:
                        continue
                    for e in ents:
                        try:
                            d = unpack(e.data)
                        except zlib.error:
                            continue
                        for en in gh_tex.x360_entries(d):
                            game_tex.setdefault(en["key"], en)
            return game_tex

        out_root = Path(out_dir)
        kept = take_old_characters(out_root, self.engine_id)
        exported: list[str] = []
        skipped: list[str] = []
        for name_key, (key, raw_skin) in skins.items():
            internal = names.get(name_key, f"{key:08x}")
            if internal.lower().startswith(("mic_", "gtr_", "bass_", "drum")) or len(raw_skin) < min_skin_size:
                skipped.append(f"{internal}: instrumento o pieza suelta, no es un personaje")
                continue
            if limit and len(exported) >= limit:
                break
            if key in wor_rows and wor_pab is not None:
                # la misma malla esta en WoR: la de WoR ya va en su formato (la de WT convertida cierra el juego)
                skin = cas_archive.read_piece(wor_pab, wor_rows[key])
                tkey, tex = texs.get(name_key, (0, b""))
                if tkey in wor_rows:
                    tex = cas_archive.read_piece(wor_pab, wor_rows[tkey])
            else:
                skin = gh_scene.wt_to_wor(raw_skin) if gh_scene.detect(raw_skin) == "wt" else raw_skin
                tex = texs.get(name_key, (0, b""))[1]
                missing = _material_textures(raw_skin) - (gh_tex.x360_keys(tex) if tex else set()) - wor_global
                if missing:
                    pool = game_textures()
                    add = [pool[k] for k in sorted(missing) if k in pool]
                    if add and tex:
                        tex = gh_tex.merge_x360(tex, add)
                    lost = sorted(missing - set(pool))
                    if lost:
                        skipped.append(f"{internal}: texturas que no estan en el juego: "
                                       + ", ".join(f"{k:08x}" for k in lost))
            if tex:
                tex = gh_tex.shrink_x360(tex, max(1_000_000, 5_100_000 - len(skin)))

            char_name = _pretty_name(internal)
            female = "female" in internal.lower() or internal.lower().startswith("f_")
            folder_name = f"{self.display_name} - {char_name}"
            cid = f"{self.song_prefix}_{key:08x}"
            char_dir = out_root / folder_name
            models_dir = char_dir / "Content" / "models" / self.engine_id
            models_dir.mkdir(parents=True, exist_ok=True)
            (models_dir / f"{cid}.skin.xen").write_bytes(skin)
            if tex:
                (models_dir / f"{cid}.tex.xen").write_bytes(tex)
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
                f"Gender={'Female' if female else 'Male'}\n"
                f"Mesh=models/{self.engine_id}/{cid}.skin\n"
                "CustomSkeleton=False\n",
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
class SmashHitsEngine(WorldTourEngine):
    engine_id = "smash_hits"
    display_name = "Guitar Hero Smash Hits"
    parent_engine_id = "world_tour"
    ui_theme_id = "smash_hits"
    song_prefix = "sh"

    def _enrich_song_list(self, lista: dict[str, dict]) -> dict[str, dict]:
        return lista

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        return super().matches_path(root) and ("smash" in str(root).lower() or "ghsh" in str(root).lower())


@EngineRegistry.register
class VanHalenEngine(WorldTourEngine):
    engine_id = "van_halen"
    display_name = "Guitar Hero: Van Halen"
    parent_engine_id = "world_tour"
    ui_theme_id = "van_halen"
    song_prefix = "vh"

    def _enrich_song_list(self, lista: dict[str, dict]) -> dict[str, dict]:
        return lista

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        return super().matches_path(root) and ("halen" in str(root).lower() or "ghvh" in str(root).lower())


@EngineRegistry.register
class MetallicaEngine(WorldTourEngine):
    engine_id = "metallica"
    display_name = "Guitar Hero: Metallica"
    parent_engine_id = "world_tour"
    ui_theme_id = "metallica"
    song_prefix = "ghm"

    def _enrich_song_list(self, lista: dict[str, dict]) -> dict[str, dict]:
        return lista

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        return super().matches_path(root) and ("metallica" in str(root).lower() or "ghm" in str(root).lower())
