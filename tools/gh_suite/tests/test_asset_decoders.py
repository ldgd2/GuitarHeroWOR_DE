"""Pruebas unitarias para decodificadores GR2, MSB/CENT/WLD, shaders y list_venues."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT / "tools" / "gh_suite") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools" / "gh_suite"))

from gh_suite.engines import EngineRegistry, GH3Engine, GHAerosmithEngine, WarriorsOfRockEngine, WorldTourEngine  # noqa: E402
from gh_suite.formats.freestyle_ui import parse_cent, parse_msb_header, parse_wld_xml  # noqa: E402
from gh_suite.formats.graphics.gr2 import GR2_MAGIC_BE_X360, parse_gr2_header  # noqa: E402
from gh_suite.formats.shaders import parse_fsg_shader_table  # noqa: E402


class AssetDecoderTests(unittest.TestCase):
    def test_gr2_big_endian_header(self) -> None:
        buf = bytearray(80)
        buf[:16] = GR2_MAGIC_BE_X360
        struct.pack_into(">II", buf, 16, 148, 0)
        struct.pack_into(">10I", buf, 32, 7, 20156, 0x12345678, 148, 6, 0, 0, 1, 16, 0x80000037)
        info = parse_gr2_header(bytes(buf))
        self.assertEqual(info.endian, "big")
        self.assertEqual(info.total_size, 20156)
        self.assertEqual(info.section_count, 6)

    def test_msb_cent_wld_and_psl(self) -> None:
        msb = struct.pack(">4sI4sIIIII", b"FSG*", 864, b"*3X*", 12, 201, 4, 32, 576)
        hdr = parse_msb_header(msb)
        self.assertEqual(hdr.platform_tag, "*3X*")
        self.assertEqual(hdr.section_count, 12)

        path_bytes = b"Decks\\Deck01\\Deck01.ENT\x00"
        cent = struct.pack(">I", len(path_bytes)) + path_bytes + struct.pack(">I", 9)
        cinfo = parse_cent(cent)
        self.assertEqual(cinfo.entity_path, "Decks\\Deck01\\Deck01.ENT")
        self.assertEqual(cinfo.property_count, 9)

        wld = parse_wld_xml(b'<?xml version="1.0" encoding="utf-8"?><World><Camera /><Light /></World>')
        self.assertEqual(wld["root_tag"], "World")
        self.assertEqual(wld["child_count"], 2)

        psl = struct.pack(">4I", 0, 640, 1280, 1920) + b"\x00" * 2048
        st = parse_fsg_shader_table(psl)
        self.assertEqual(st.variant_count, 4)
        self.assertEqual(st.offsets, (0, 640, 1280, 1920))

    def test_wor_venues_and_gh3_inheritance(self) -> None:
        self.assertIs(GHAerosmithEngine.list_songs, GH3Engine.list_songs)
        self.assertIs(WarriorsOfRockEngine.list_venues, WorldTourEngine.list_venues)
        wor_assets = ROOT / "re-wor" / "assets"
        if (wor_assets / "data" / "zones").is_dir():
            eng = EngineRegistry.detect(wor_assets)
            venues = eng.list_venues()
            self.assertGreater(len(venues), 0)


    def test_msb_mesh_parse_and_obj_export(self) -> None:
        import tempfile
        from gh_suite.formats.freestyle_ui.msb_mesh import export_msb_to_obj, parse_msb_mesh

        def chunk(ctype: int, payload: bytes) -> bytes:
            pad = (32 - (len(payload) % 32)) % 32
            psz = len(payload) + pad
            return struct.pack(">3I20s", ctype, len(payload), psz, b"\xad" * 20) + payload + b"\xad" * pad

        tex_list = struct.pack(">II", 1, 8) + b"tex0.img"
        shd_list = struct.pack(">I", 0)
        mat_rec = b"AtlasMat0".ljust(0x138, b"\x00")
        submesh = struct.pack(">7I", 0, 1, 4, 0x186400, 0, 0, 0)
        sub_tbl = struct.pack(">I", 1) + submesh
        pad_to_0x500 = b"\x00" * (0x500 - 0x40 - len(mat_rec) - len(sub_tbl) + 10)
        indices = struct.pack(">3H", 0, 1, 2)
        verts = b"".join(
            struct.pack(">3fI12s2f", float(i), float(i + 1), 0.0, 0, b"\x00" * 12, 0.5, 0.25)
            for i in range(4)
        )
        mesh_payload = pad_to_0x500 + mat_rec + sub_tbl + indices + verts
        body = chunk(1, b"") + chunk(3, tex_list) + chunk(4, shd_list) + chunk(6, mesh_payload)
        msb = struct.pack(">4sI4sIIII", b"FSG*", 0x20 + len(body), b"*3X*", 4, 201, 4, 0x20) + body

        parsed = parse_msb_mesh(msb)
        self.assertEqual(parsed.vertex_stride, 36)
        self.assertEqual(len(parsed.positions), 4)
        self.assertEqual(parsed.triangles_by_submesh, (((0, 1, 2),),))

        with tempfile.TemporaryDirectory() as tmp:
            obj = export_msb_to_obj(msb, Path(tmp) / "test.obj", scale=1.0)
            txt = obj.read_text(encoding="utf-8")
            self.assertIn("v 1.000000 2.000000 0.000000", txt)
            self.assertIn("f 1/1/1 2/2/2 3/3/3", txt)


if __name__ == "__main__":
    unittest.main()
