"""Familia FreeStyleGames DJ Hero (DJ Hero -> DJ Hero 2)."""
from __future__ import annotations

from pathlib import Path

from gh_suite.engines.base import EngineAdapter, EngineCapabilities, EngineRegistry


def generic_wor_skeleton(assets_dir: str | Path | None = None, female: bool = False) -> bytes | None:
    """GH_Rocker_Male/Female.ske de WoR (cas_globalarchive), base de los esqueletos propios de los DJs."""
    from gh_suite.containers.neversoft import cas_archive

    root = Path(assets_dir) if assets_dir else Path(__file__).resolve().parents[5] / "re-wor" / "assets"
    arch = root / "data" / "pak" / "archive"
    if not (arch / "cas_globalarchive.pak.xen").is_file():
        return None
    rows, _ = cas_archive.read_index((arch / "cas_globalarchive.pak.xen").read_bytes())
    key = cas_archive.piece_key(f"skeletons/GH_Rocker_{'Female' if female else 'Male'}", ".ske")
    r = next((r for r in rows if r.key == key), None)
    return cas_archive.read_piece(arch / "cas_globalarchive.pab.xen", r) if r is not None else None


def skeleton_ini(models_dir: Path, stem: str) -> str:
    """Lineas del ini para el esqueleto propio que escribio msb_meshes_to_wor_skin (si lo hay)."""
    if (models_dir / f"{stem}.ske.xen").is_file():
        return f"CustomSkeleton=True\nSkeleton={stem}\n"
    return "CustomSkeleton=False\n"


def costume_pages(far_dir: Path, far_stem: str) -> tuple[Path | None, list[list[str]]]:
    """Paginas de textura del traje 1 de un DJ (su `<far>Costume1Skin1.FAR`), leidas de su `.cent`: cada pagina es la
    lista de rutas de sus pasadas (0 color+alfa `_DA`, 1 normal/especular `_NS`, ...). Las de Wii se ignoran."""
    import re

    from gh_suite.containers.freestyle.fsar import FsarReader

    base = far_stem.lower()
    names = [base] + ([base[:-1]] if base.endswith("v") else [])     # DJ04V usa los trajes de DJ04
    cands = sorted(p for p in far_dir.iterdir() if p.suffix.lower() == ".far"
                   and any(p.stem.lower().startswith(n + "costume") for n in names) and not p.stem.lower().endswith("fe"))
    cands.sort(key=lambda p: (not p.stem.lower().endswith("costume1skin1"), p.stem.lower()))
    for far in cands:
        r = FsarReader.from_file(far)
        cent = next((r.read_bytes(e) for e in r.entries if e.path.lower().endswith(".cent")), None)
        if cent is None:
            continue
        pages = []
        for chunk in cent.split(b"SDJCostumeTexturePage")[1:]:
            if chunk.startswith(b"WiiOnly"):
                continue
            paths = [m.group(0).decode("latin1") for m in re.finditer(rb"Art\\[^\x00]+?\.img", chunk, re.I)]
            if paths:
                pages.append(paths)
        if pages:
            return far, pages
    return None, []


def placeholder_pages(meshes: list, atlas_order: list[str], pages: list[list[str]]) -> dict[str, int]:
    """Los .msb de DJ Hero apuntan a texturas "NO SKIN" de 32x32 (TexAtlas/<hash>.img), una por pasada; el traje dice
    las reales. Cada material usa un grupo de pasadas que empieza en la de color: los grupos (ordenados como el atlas
    del FAR) se emparejan con las paginas que tienen el mismo numero de pasadas, en orden. Devuelve hash -> pagina."""
    groups: dict[str, int] = {}
    tris: dict[str, int] = {}
    for m in meshes:
        stems = [Path(t).stem.lower() for t in m.textures]
        for idx in m.material_textures:
            if idx and idx[0] < len(stems):
                groups[stems[idx[0]]] = max(groups.get(stems[idx[0]], 0), len(idx))
        for sm in m.submeshes:
            idx = m.material_textures[sm.material_index] if sm.material_index < len(m.material_textures) else ()
            if idx and idx[0] < len(stems):
                tris[stems[idx[0]]] = tris.get(stems[idx[0]], 0) + sm.tri_count
    # entre paginas con las mismas pasadas, la primera (el cuerpo) es la del grupo con mas triangulos: el orden del
    # atlas no sirve (DJ Shadow y Daft Punk lo tienen al reves que el traje, DJ10 no)
    pos = {s.lower(): i for i, s in enumerate(atlas_order)}
    order = sorted(groups, key=lambda s: (-tris.get(s, 0), pos.get(s, len(pos))))
    free = list(range(len(pages)))
    out: dict[str, int] = {}
    for s in order:                                  # primero, mismo numero de pasadas
        hit = next((p for p in free if len(pages[p]) == groups[s]), None)
        if hit is not None:
            out[s] = hit
            free.remove(hit)
    for s in order:                                  # el resto, por orden
        if s not in out and pages:
            out[s] = free.pop(0) if free else 0
    return out


def costume_texture_map(far_dir: Path, far_stem: str, meshes: list, atlas_order: list[str], tmp: Path) -> dict[str, Path]:
    """hash de la textura de color de cada material -> PNG del color (`_DA`) de su pagina del traje."""
    from gh_suite.containers.freestyle.fsar import FsarReader
    from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError
    from gh_suite.formats.textures.decoder import ImgDecoder

    far, pages = costume_pages(far_dir, far_stem)
    if far is None:
        return {}
    r = FsarReader.from_file(far)
    by_path = {e.path.lower().replace("\\", "/"): e for e in r.entries}
    pngs: dict[int, Path] = {}
    for i, page in enumerate(pages):
        e = by_path.get(page[0].lower().replace("\\", "/"))
        if e is None:
            continue
        dst = tmp / f"page{i}_{Path(e.path).stem}.png"
        try:
            ImgDecoder.export_png(r.read_bytes(e), dst)
            pngs[i] = dst
        except DjHeroError:
            continue
    return {s: pngs[p] for s, p in placeholder_pages(meshes, atlas_order, pages).items() if p in pngs}


@EngineRegistry.register
class DJHeroEngine(EngineAdapter):
    engine_id = "dj_hero"
    display_name = "DJ Hero"
    family = "freestyle_dj"
    parent_engine_id = None
    capabilities = EngineCapabilities(
        can_import_ui=True,
        can_import_venues=True,
        can_import_skins=True,
        can_export_png=True,
        can_convert_to_wor=True,
    )

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        return (root / "X360" / "FAR").is_dir() and (root / "common" / "Xml").is_dir()

    def inspect_summary(self) -> dict:
        from gh_suite.containers.freestyle.shared.binary.stream import detect_game_source

        info = super().inspect_summary()
        src = detect_game_source(self.root)
        info["has_common_xml"] = src.has_common_xml
        info["has_far_dir"] = src.has_far_dir
        if src.has_far_dir:
            info["far_count"] = len(list((self.root / "X360" / "FAR").glob("*.FAR")))
        return info

    def list_skins(self) -> list[dict]:
        from gh_suite.engines.freestyle.domains.skins import SkinsService

        return [
            {"name": p.name, "kind": p.kind, "textures": p.texture_count, "files": p.total_files}
            for p in SkinsService(self.root).list_skin_packages()
        ]

    def list_venues(self) -> list[dict]:
        from gh_suite.engines.freestyle.domains.venues import VenuesService

        return [
            {
                "code_id": v.code_id,
                "id_tag": v.id_tag,
                "ingame": v.ingame,
                "ondisc": v.ondisc,
                "far": v.far_path.name if v.far_path else None,
            }
            for v in VenuesService(self.root).list_venues()
        ]

    def list_interfaces(self) -> list[dict]:
        from gh_suite.engines.freestyle.domains.interfaces import InterfacesService

        return [
            {"name": u.name, "kind": u.kind, "textures": u.texture_count, "screens_msb": u.screen_count}
            for u in InterfacesService(self.root).list_interfaces()
        ]

    def export_ui_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        from gh_suite.engines.freestyle.domains.interfaces import InterfacesService

        return InterfacesService(self.root).export_interface_pngs(package_name, out_dir)

    def export_skin_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        from gh_suite.engines.freestyle.domains.skins import SkinsService

        return SkinsService(self.root).export_skin_pngs(package_name, out_dir)

    def export_venue_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        from gh_suite.engines.freestyle.domains.venues import VenuesService

        return VenuesService(self.root).export_venue_pngs(package_name, out_dir)

    def convert_models(
        self,
        out_dir: str | Path,
        *,
        package_filter: str | None = None,
        limit: int = 0,
    ) -> dict:
        """Convierte modelos `.msb` + `.img` de DJ Hero directo a un `.skin.xen`/`.tex.xen` con pesos reales para WoR DE."""
        import shutil
        import struct
        import tempfile
        from gh_suite.containers.freestyle.fsar import FsarReader
        from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError
        from gh_suite.formats.freestyle_ui.msb_mesh import parse_msb_mesh
        from gh_suite.formats.graphics.msb_to_wor import msb_meshes_to_wor_skin
        from gh_suite.formats.textures.decoder import ImgDecoder

        far_dir = self.root / "X360" / "FAR"
        fars = sorted(p for p in far_dir.iterdir() if p.is_file() and p.suffix.lower() == ".far")
        if package_filter:
            needle = package_filter.lower()
            fars = [p for p in fars if needle in p.stem.lower() and "animset" not in p.stem.lower()]
        if limit > 0:
            fars = fars[:limit]

        out_root = Path(out_dir)
        content_models = out_root / "Content" / "models" / "dj_hero"
        if content_models.exists():
            shutil.rmtree(content_models)
        content_models.mkdir(parents=True, exist_ok=True)

        far_readers = [(p, FsarReader.from_file(p)) for p in fars]
        wor_files: list[str] = []
        errors: list[str] = []

        with tempfile.TemporaryDirectory(prefix="gh_suite_djhero_") as tmp:
            tmp_root = Path(tmp)
            global_textures: dict[str, Path] = {}

            for far_path, reader in far_readers:
                tex_dir = tmp_root / far_path.stem / "textures"
                for entry in reader.entries:
                    if not entry.path.lower().endswith(".img"):
                        continue
                    png_path = tex_dir / f"{Path(entry.path).stem}.png"
                    try:
                        ImgDecoder.export_png(reader.read_bytes(entry), png_path)
                    except DjHeroError:
                        continue
                    # Conservar la version mas grande si hay Costumes FE y Game
                    prev = global_textures.get(Path(entry.path).stem.lower())
                    if prev is None or png_path.stat().st_size > prev.stat().st_size:
                        global_textures[Path(entry.path).stem.lower()] = png_path

            diffuse_pngs = sorted(
                (p for k, p in global_textures.items() if k.endswith(("_da", "_d")) and "display" not in k),
                key=lambda p: p.name,
            )
            display_pngs = sorted(
                (p for k, p in global_textures.items() if "display" in k and k.endswith(("_da", "_d"))),
                key=lambda p: p.name,
            )

            # Recoger todas las piezas .msb del personaje (descartando decks, knobs, guitarras y variantes v duplicadas)
            raw_candidates: list[tuple[str, bytes]] = []
            for far_path, reader in far_readers:
                for entry in reader.entries:
                    if not entry.path.lower().endswith(".msb"):
                        continue
                    stem = Path(entry.path).stem.lower()
                    if any(skip in stem for skip in ("deck", "knob", "guitar", "turntable", "table", "stand")):
                        continue
                    raw_candidates.append((stem, reader.read_bytes(entry)))

            # Si existen tanto dj06_body como dj06v_body, quedarnos solo con el prefijo de _body principal
            body_stems = [s for s, _ in raw_candidates if s.endswith("_body")]
            non_v_bodies = [s for s in body_stems if not s.split("_")[0].endswith("v")]
            chosen_prefix = (non_v_bodies[0].split("_")[0] + "_") if non_v_bodies else (body_stems[0].split("_")[0] + "_" if body_stems else "")

            msb_items: list[tuple[str, bytes, dict[str, Path], set[int] | None, bool]] = []
            main_stem = ""
            parsed_ok: list[tuple[str, bytes, object]] = []
            for stem, raw_msb in raw_candidates:
                if chosen_prefix and not stem.startswith(chosen_prefix):
                    continue
                try:
                    parsed_ok.append((stem, raw_msb, parse_msb_mesh(raw_msb)))
                except (ValueError, OSError, IndexError, struct.error) as exc:
                    errors.append(f"{stem}.msb: {exc}")
            # las texturas de los .msb son marcadores "NO SKIN": las reales son las paginas del traje (.cent)
            atlas_order = [Path(e.path).stem for _p, rd in far_readers for e in rd.entries
                           if e.path.lower().endswith(".img") and "/texatlas/" in e.path.lower().replace("\\", "/")]
            page_tex: dict[str, Path] = {}
            if package_filter:
                page_dir = tmp_root / "_pages"
                page_dir.mkdir(exist_ok=True)
                page_tex = costume_texture_map(far_dir, package_filter, [m for _s, _r, m in parsed_ok], atlas_order,
                                               page_dir)
            if not page_tex:
                errors.append(f"{package_filter}: sin paginas de textura del traje")
            for stem, raw_msb, _parsed in parsed_ok:
                msb_items.append((stem, raw_msb, {**global_textures, **page_tex}, None, False))
                if stem.endswith("_body") or not main_stem:
                    main_stem = stem

            if msb_items and main_stem:
                try:
                    skin_path, tex_path = msb_meshes_to_wor_skin(
                        msb_items,
                        content_models / f"{main_stem}.skin.xen",
                        generic_ske=generic_wor_skeleton(),
                    )
                    wor_files.extend([str(skin_path), str(tex_path)])
                except (ValueError, OSError, IndexError, struct.error) as exc:
                    errors.append(f"{main_stem}: {exc}")

        if wor_files:
            char_name = package_filter.title() if package_filter else main_stem
            ini_path = out_root / "character.ini"
            ini_path.write_text(
                "[ModInfo]\n"
                f"Name=DJ Hero - {char_name}\n"
                "Description=Convertido desde DJ Hero con gh_suite.\n"
                "Author=gh_suite\n"
                "Version=1.0\n\n"
                "[CharacterInfo]\n"
                f"Name={char_name}\n"
                "Description=Personaje importado de DJ Hero.\n"
                "Gender=Male\n"
                f"Mesh=models/dj_hero/{main_stem}.skin\n"
                + skeleton_ini(content_models, main_stem),
                encoding="utf-8",
            )

        return {
            "engine": self.engine_id,
            "fars_processed": len(fars),
            "wor_files": len(wor_files),
            "out_dir": str(out_root),
            "wor_outputs": wor_files,
            "errors": errors,
        }

    def port_characters(
        self,
        out_dir: str | Path,
        *,
        assets_dir: str | Path | None = None,
        limit: int = 0,
    ) -> dict:
        """Portea todos los DJs de `common/Xml/DJList.xml` hacia `mods/characters/`."""
        import xml.etree.ElementTree as ET

        xml_path = self.root / "common" / "Xml" / "DJList.xml"
        if not xml_path.is_file():
            raise FileNotFoundError(f"No existe {xml_path} en {self.root}")

        root_xml = ET.fromstring(xml_path.read_text(encoding="utf-8", errors="replace"))
        seen_fars: set[str] = set()
        targets: list[tuple[str, str]] = []
        for dj in root_xml.findall("DJ"):
            ent = dj.findtext("Costume/Entity", "").strip()
            if not ent:
                continue
            far_stem = Path(ent.replace("\\", "/")).stem
            if far_stem in seen_fars:
                continue
            seen_fars.add(far_stem)
            idtag = dj.findtext("IDTag", "").strip().removeprefix("STR_DJ_").removeprefix("STR_Guitarist_")
            label = idtag or far_stem
            targets.append((label, far_stem))

        if limit > 0:
            targets = targets[:limit]

        out_root = Path(out_dir)
        exported: list[str] = []
        errors: list[str] = []
        for label, far_stem in targets:
            if far_stem.lower() == "dj_daftpunk_x2":
                split_res = self.port_daft_punk_duo(out_root)
                exported.extend(split_res["characters"])
                errors.extend(split_res["errors"])
                continue
            char_dir = out_root / f"DJ Hero - {label}"
            res = self.convert_models(char_dir, package_filter=far_stem)
            if res["wor_files"] > 0:
                ini = char_dir / "character.ini"
                if ini.is_file():
                    txt = ini.read_text(encoding="utf-8")
                    txt = txt.replace(f"Name=DJ Hero - {far_stem.title()}", f"Name=DJ Hero - {label}")
                    txt = txt.replace(f"Name={far_stem.title()}", f"Name={label}")
                    ini.write_text(txt, encoding="utf-8")
                exported.append(str(char_dir))
            errors.extend(res["errors"])

        return {
            "engine": self.engine_id,
            "characters_exported": len(exported),
            "out_dir": str(out_root),
            "characters": exported,
            "errors": errors,
        }

    def port_daft_punk_duo(self, out_dir: str | Path) -> dict:
        """Extrae por separado a TB3 (plateado, 01_*) y GM08 (dorado, 02_*) con esqueleto real desde DJ_DaftPunk_x2.FAR."""
        import shutil
        import tempfile
        from gh_suite.containers.freestyle.fsar import FsarReader
        from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError
        from gh_suite.formats.graphics.msb_to_wor import msb_meshes_to_wor_skin
        from gh_suite.formats.textures.decoder import ImgDecoder

        far_dir = self.root / "X360" / "FAR"
        main_far = far_dir / "DJ_DaftPunk_x2.FAR"
        skin_far = far_dir / "DJ_DaftPunk_x2Costume1Skin1.FAR"
        r_main = FsarReader.from_file(main_far)
        raw_msb = next(r_main.read_bytes(e) for e in r_main.entries if e.path.lower().endswith("daftpunk_x2.msb"))

        out_root = Path(out_dir)
        exported: list[str] = []
        with tempfile.TemporaryDirectory(prefix="gh_suite_dp_") as tmp:
            tmp_root = Path(tmp)
            tex_map: dict[str, Path] = {}
            if skin_far.is_file():
                r_skin = FsarReader.from_file(skin_far)
                for e in r_skin.entries:
                    if not e.path.lower().endswith(".img"):
                        continue
                    png_p = tmp_root / f"{Path(e.path).stem}.png"
                    try:
                        ImgDecoder.export_png(r_skin.read_bytes(e), png_p)
                        tex_map[Path(e.path).stem.lower()] = png_p
                    except DjHeroError:
                        continue

            # TB3 (Thomas Bangalter, plateado, prefijo 01_*): submeshes 1 (visor), 4 (casco) y 5 (cuerpo)
            # GM08 (Guy-Manuel, dorado, prefijo 02_*): submeshes 0 (visor), 2 (casco) y 3 (cuerpo)
            # textura de color de cada material (pasada 0 de AtlasMat0..5) -> pagina del traje. Los dos cuerpos tienen
            # las mismas pasadas: se distinguen por los huesos (01_ Thomas, plateado; 02_ Guy-Manuel, dorado).
            specs = [
                ("TB3", "tb3", {1, 4, 5}, {"2174bf31": "display_da", "b8d4ef7d": "daftpunk01_da"}),
                ("GM08", "gm08", {0, 2, 3}, {"a407b788": "display02_da", "23fe6727": "daftpunk02_da"}),
            ]
            for char_name, stem, sms, mat_alias in specs:
                local_map = dict(tex_map)
                for src_k, dst_k in mat_alias.items():
                    if dst_k in tex_map:
                        local_map[src_k] = tex_map[dst_k]
                char_dir = out_root / char_name
                models_dir = char_dir / "Content" / "models" / "dj_hero"
                if models_dir.exists():
                    shutil.rmtree(models_dir)
                models_dir.mkdir(parents=True, exist_ok=True)
                msb_meshes_to_wor_skin(
                    [(stem, raw_msb, local_map, sms, True)],
                    models_dir / f"{stem}.skin.xen",
                    generic_ske=generic_wor_skeleton(),
                )
                (char_dir / "character.ini").write_text(
                    "[ModInfo]\n"
                    f"Name={char_name}\n"
                    f"Description={char_name} (Daft Punk) porteado desde DJ Hero con gh_suite.\n"
                    "Author=gh_suite\n"
                    "Version=1.0\n\n"
                    "[CharacterInfo]\n"
                    f"Name={char_name}\n"
                    f"Description={char_name} - Daft Punk.\n"
                    "Gender=Male\n"
                    f"Mesh=models/dj_hero/{stem}.skin\n"
                    + skeleton_ini(models_dir, stem),
                    encoding="utf-8",
                )
                exported.append(str(char_dir))

        return {"characters": exported, "errors": []}


@EngineRegistry.register
class DJHero2Engine(DJHeroEngine):
    engine_id = "dj_hero_2"
    display_name = "DJ Hero 2"
    parent_engine_id = "dj_hero"

    @classmethod
    def matches_path(cls, root: Path) -> bool:
        x360 = root / "X360"
        return x360.is_dir() and any(x360.glob("DISC0.IMG.part*"))

    def inspect_summary(self) -> dict:
        from gh_suite.containers.freestyle.fsg_img import summarize_disc

        info = super().inspect_summary()
        info["disc_summary"] = summarize_disc(self.root)
        return info

    def _disc_reader(self):
        from gh_suite.containers.freestyle.fsg_img import FsgImageReader

        return FsgImageReader.from_disc_dir(self.root)

    def _classify_fsar(self, far_reader) -> tuple[str, str]:
        paths = [e.path.lower() for e in far_reader.entries]
        joined = "\n".join(paths)
        if "art/decks/" in joined or "costume" in joined or "characters/" in joined:
            return "skins", (paths[0].split("/")[2] if len(paths[0].split("/")) > 2 else far_reader.source_name)
        if "environments/" in joined or "/env" in joined:
            return "venues", far_reader.source_name
        if "frontend/" in joined or "hud" in joined or "menus" in joined:
            return "ui", far_reader.source_name
        return "other", far_reader.source_name

    def list_skins(self) -> list[dict]:
        out: list[dict] = []
        for it, far in self._disc_reader().iter_fsar_records():
            cat, label = self._classify_fsar(far)
            if cat == "skins":
                tex = sum(1 for e in far.entries if e.path.lower().endswith(".img"))
                out.append({"name": far.source_name, "label": label, "hash": f"0x{it.hash_value:08x}", "textures": tex, "files": len(far.entries)})
        return out

    def list_venues(self) -> list[dict]:
        import xml.etree.ElementTree as ET

        reader = self._disc_reader()
        seen: set[str] = set()
        out: list[dict] = []
        for _it, raw_xml in reader.find_xml_by_root_tag("EnvironmentList"):
            xml_text = raw_xml.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
            try:
                root = ET.fromstring(xml_text)
            except ET.ParseError:
                continue
            for env in root.findall("Environment"):
                code = env.findtext("CodeID", "").strip()
                tag = env.findtext("IDTag", "").strip()
                if not tag or tag in seen:
                    continue
                seen.add(tag)
                ent = env.findtext("EnvironmentENT", "").strip()
                out.append({"code_id": code, "id_tag": tag, "entity_path": ent, "ingame": env.attrib.get("ingame") == "1"})
        return out

    def list_interfaces(self) -> list[dict]:
        out: list[dict] = []
        for it, far in self._disc_reader().iter_fsar_records():
            cat, _ = self._classify_fsar(far)
            if cat == "ui":
                tex = sum(1 for e in far.entries if e.path.lower().endswith(".img"))
                msb = sum(1 for e in far.entries if e.path.lower().endswith(".msb"))
                out.append({"name": far.source_name, "hash": f"0x{it.hash_value:08x}", "textures": tex, "screens_msb": msb})
        return out

    def _export_disc_far_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroError
        from gh_suite.formats.textures import ImgDecoder

        target = package_name.lower()
        for it, far in self._disc_reader().iter_fsar_records():
            if far.source_name.lower() == target or f"0x{it.hash_value:08x}".lower() == target:
                out_root = Path(out_dir) / far.source_name.removesuffix(".FAR")
                exported: list[Path] = []
                for entry in far.entries:
                    if not entry.path.lower().endswith(".img"):
                        continue
                    try:
                        png_path = (out_root / entry.path).with_suffix(".png")
                        ImgDecoder.export_png(far.read_bytes(entry), png_path)
                        exported.append(png_path)
                    except DjHeroError:
                        continue
                return exported
        raise FileNotFoundError(f"No se encontró paquete {package_name!r} en DISC0.IMG")

    def export_ui_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        return self._export_disc_far_pngs(package_name, out_dir)

    def export_skin_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        return self._export_disc_far_pngs(package_name, out_dir)

    def export_venue_pngs(self, package_name: str, out_dir: str | Path) -> list[Path]:
        return self._export_disc_far_pngs(package_name, out_dir)
