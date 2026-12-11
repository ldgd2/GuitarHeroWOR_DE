"""Decodificador de texturas `.img` (Xbox 360 DXT1/DXT5 con swap de 16 bits) a PNG."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from gh_suite.formats.textures.models import ImgHeader, ImgPixelFormat
from gh_suite.containers.freestyle.shared.binary.stream import unpack_be
from gh_suite.containers.freestyle.shared.errors.exceptions import DjHeroFormatError, UnsupportedAssetError

IMG_HEADER_SIZE = 20


class ImgDecoder:
    """Lee cabeceras `.img` y convierte el plano principal a RGBA / PNG."""

    @staticmethod
    def parse_header(raw: bytes) -> ImgHeader:
        if len(raw) < IMG_HEADER_SIZE:
            raise DjHeroFormatError("Archivo .img demasiado pequeño (< 20 bytes).")
        width, height, depth, pitch, fmt_id, flags, extra = unpack_be(">HHHHIII", raw, 0)
        return ImgHeader(
            width=width,
            height=height,
            depth=depth,
            pitch=pitch,
            format_id=fmt_id,
            flags=flags,
            extra=extra,
        )

    @classmethod
    def decode_image(cls, raw: bytes) -> tuple[ImgHeader, Image.Image]:
        hdr = cls.parse_header(raw)
        payload = raw[IMG_HEADER_SIZE:]

        if hdr.format_id == ImgPixelFormat.DXT1:
            bcn_mode = 1
            expected = max(1, (hdr.width + 3) // 4) * max(1, (hdr.height + 3) // 4) * 8
        elif hdr.format_id == ImgPixelFormat.DXT5:
            bcn_mode = 3
            expected = max(1, (hdr.width + 3) // 4) * max(1, (hdr.height + 3) // 4) * 16
        else:
            raise UnsupportedAssetError(
                f"Formato .img no soportado: format_id={hdr.format_id} ({hdr.width}x{hdr.height})"
            )

        if len(payload) < expected:
            raise DjHeroFormatError(
                f"Payload .img truncado: {len(payload)} bytes < {expected} esperados para {hdr.width}x{hdr.height}."
            )

        block_data = payload[:expected]
        swapped = bytearray(expected)
        swapped[0::2] = block_data[1::2]
        swapped[1::2] = block_data[0::2]

        img = Image.frombytes("RGBA", (hdr.width, hdr.height), bytes(swapped), "bcn", bcn_mode)
        img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        return hdr, img

    @classmethod
    def export_png(cls, raw: bytes, out_path: str | Path) -> ImgHeader:
        hdr, img = cls.decode_image(raw)
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        img.save(target, format="PNG")
        return hdr
