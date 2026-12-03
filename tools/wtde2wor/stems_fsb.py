"""Audio de una cancion de WoR (<cancion>_1/_2/_3/_preview.fsb.xen) a partir de audios por instrumento.

Formato copiado de las customs de GHWT:DE que ya suenan en el juego (FSB4 con MP3, cifrado de WoR):
  _1       bateria: 4 pistas estereo (bombo, caja, platos, toms); aqui la bateria entera va en la primera
  _2       guitarra, bajo, voz
  _3       acompanamiento, publico
  _preview mezcla estereo de ~30 s para el menu
Cada pista es MP3 de 128 kbps, 48 kHz, estereo, tramas de 384 bytes, y las pistas van entrelazadas trama a trama
(pista 0, pista 1, ..., pista 0, ...). Una pista que no hay va en silencio.
"""
from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

SR = 48000
KBPS = 128
FRAME = 144000 * KBPS // SR      # 384 bytes, sin relleno a 48 kHz
SPF = 1152                        # muestras por trama
LAME_DELAY = 1105                 # retraso del codificador+decodificador (576 + 529 muestras)
LAYOUT = {"1": ["drums", None, None, None], "2": ["guitar", "bass", "vocal"], "3": ["backing", None]}
MODE_MULTI = 0x04000200           # MPEG + multicanal
MODE_STEREO = 0x00000240          # MPEG + estereo (preview)


def load_pcm(path: Path) -> np.ndarray:
    import miniaudio
    a = miniaudio.decode_file(str(path), output_format=miniaudio.SampleFormat.SIGNED16, nchannels=2, sample_rate=SR)
    return np.frombuffer(a.samples, dtype=np.int16).reshape(-1, 2)


def encode(pcm: np.ndarray) -> list[bytes]:
    """Tramas MP3 de 384 bytes. Se recortan al principio las muestras de retraso del codificador para que el
    audio siga cuadrando con el chart (lameenc no escribe trama Info/Xing)."""
    import lameenc
    enc = lameenc.Encoder()
    enc.set_bit_rate(KBPS)
    enc.set_in_sample_rate(SR)
    enc.set_out_sample_rate(SR)
    enc.set_channels(2)
    enc.set_quality(2)
    pcm = np.ascontiguousarray(pcm[LAME_DELAY:])
    data = bytes(enc.encode(pcm.tobytes())) + bytes(enc.flush())
    frames, o = [], 0
    while o + 4 <= len(data):
        if data[o] != 0xFF or (data[o + 1] & 0xE0) != 0xE0:
            raise ValueError(f"MP3 desalineado en el byte {o}")
        frames.append(data[o:o + FRAME])
        o += FRAME
    if any(len(f) != FRAME for f in frames):
        raise ValueError("tramas MP3 de tamano distinto (se esperaba CBR de 384 bytes)")
    return frames


def fsb4(name: str, streams: list[list[bytes]], mode: int) -> bytes:
    n = max(len(s) for s in streams)
    data = bytearray()
    for i in range(n):
        for s in streams:
            data += s[i] if i < len(s) else SILENT_FRAME
    samples = n * SPF
    sh = struct.pack("<H30sIIIIIiHHHH", 0x50, name.encode()[:29], samples, len(data), 0, samples - 1, mode, SR,
                     255, 128, 128, 2 * len(streams))
    sh += struct.pack("<ff", 1.0, 10000.0) + bytes(0x50 - len(sh) - 8)
    assert len(sh) == 0x50
    head = b"FSB4" + struct.pack("<IIIII", 1, 0x50, len(data), 0x00040000, 0x20) + bytes(8) + bytes(16)
    return head + sh + bytes(data)


SILENT_FRAME = b""   # se rellena en build_audio con una trama de silencio real


def build_song_audio(stems: dict[str, Path], name: str, out_music: Path, key_table: bytes, trailers: dict[str, bytes],
                     preview_ms: tuple[int, int] = (30000, 60000)) -> list[Path]:
    """Escribe <name>_1/_2/_3/_preview.fsb.xen en out_music. trailers: cola de cifrado por archivo (la de una
    cancion del juego, como hace build_customs)."""
    from fsb_crypto import wor_encrypt
    global SILENT_FRAME
    pcm = {r: load_pcm(p) for r, p in stems.items()}
    length = max(len(x) for x in pcm.values())
    pcm = {r: np.pad(x, ((0, length - len(x)), (0, 0))) for r, x in pcm.items()}
    SILENT_FRAME = encode(np.zeros((SPF * 4, 2), dtype=np.int16))[1]
    frames = {r: encode(x) for r, x in pcm.items()}
    out_music.mkdir(parents=True, exist_ok=True)
    written = []
    for k, roles in LAYOUT.items():
        n = max(len(f) for f in frames.values())
        streams = [frames.get(r) or [SILENT_FRAME] * n for r in roles]
        p = out_music / f"{name}_{k}.fsb.xen"
        p.write_bytes(wor_encrypt(fsb4(f"{name}_{k}.wav", streams, MODE_MULTI), key_table, trailers[k]))
        written.append(p)
    a, b = (int(v * SR / 1000) for v in preview_ms)
    mix = sum(x[a:b].astype(np.int32) for x in pcm.values())
    mix = np.clip(mix * 0.7, -32768, 32767).astype(np.int16)
    fade = np.linspace(0, 1, SR)[:, None]
    mix[:SR] = (mix[:SR] * fade).astype(np.int16)
    mix[-SR:] = (mix[-SR:] * fade[::-1]).astype(np.int16)
    p = out_music / f"{name}_preview.fsb.xen"
    p.write_bytes(wor_encrypt(fsb4(f"{name}_preview.wav", [encode(mix)], MODE_STEREO), key_table, trailers["preview"]))
    written.append(p)
    return written
