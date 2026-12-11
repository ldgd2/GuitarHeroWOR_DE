"""Canciones de Guitar Hero 5 y Band Hero (X360) -> Warriors of Rock.

Es el motor inmediatamente anterior al de WoR y casi todo pasa tal cual: notas (.note), camaras (.perf), textos de las
secciones (.qs), momentos de banda (clips y sus .ska) y luces. Lo que cambia:

  .note   version 0x40A000D2 -> 0x40C001A3; la bateria experta pasa de 8 a 9 bytes por nota (el ultimo, 0).
  .perf   los bucles se piden como en World Tour: un JUEGO de animaciones por musico y el motor elige al tempo de la
          cancion. gh5_actor_loops son 27 claves: 4 bloques de 6 (guitarra, bajo, voz, segunda guitarra) con paquete,
          juego, dedos, mastil, cuerpo y cara, y 3 del baterista. En WoR son listas de animaciones (wor_song) y eventos
          Band_PlayLoop con su bucle (band_loops).
  .mid.qb golpes de bateria con la numeracion de World Tour. <cancion>_performance y <cancion>_cameras_notes son restos
          de la version anterior de la cancion: el juego usa scriptevents y .perf.
  clips   sin los arrays de efectos de WoR y con dataformat.
  _rms.qd no existe: se calcula del audio (build_customs.set_rms).
  audio   mismo FSB4 (bateria 8 canales, guitarra/bajo/voz 6, mezcla y publico 4), cifrado como en World Tour.
"""
from __future__ import annotations

import copy
import struct
from dataclasses import dataclass, field
from pathlib import Path

import anim_origen
import band_loops
import lista_juego
from camaras_wt import CLIP, MOMENTO
from build_customs import TEMPLATE, build_audio, rename_song_pak, scriptevents_qb_key, set_rms
from qb_io import QbArray, QbFile, QbStruct
from ska_convert import convert_wt_to_wor, is_wor
from song_package import Cancion, escribe
from wor_note import MAGIC
from wor_pak import dechnk, read_pak, write_pak
from lados_banda import arregla_pak
from wor_song import (BS, K_CHARS, K_CLIP, K_PARAMS, K_SCR, PLAY_CLIP, PLAY_LOOP, SKA_TYPE, VUELVE_A_ESPERA, build_mid_qb, clip_windows,
                      completa_clips, filter_scriptevents, rebuild_perf_lists, tramos_de_clip, wt_event_ok)
from wt_clipdefs import K, ska_frames, translate
from wt_chart import qbkey

K_CAM, K_LOOPS = qbkey("gh5_camera_note"), qbkey("gh5_actor_loops")
QB, NOTE, PERF = qbkey(".qb"), qbkey(".note"), qbkey(".perf")
MUSICOS = ("guitarist", "bassist", "vocalist")
LISTAS = ("gh5_songlist_props", "gh5_1_disc_songlist_props")        # Guitar Hero 5, Band Hero


@dataclass
class Gh5Song:
    name: str                           # como sale en la lista del juego (da igual mayusculas)
    pak_path: Path
    audio: dict[str, Path] = field(default_factory=dict)


def canciones(data: Path) -> dict[str, tuple[Gh5Song, dict]]:
    """{nombre: (cancion, campos de la ficha)} de la lista oficial del disco, en su orden."""
    comp = anim_origen._comprimidos(Path(data))
    nombres, textos = anim_origen.Nombres.carga(), lista_juego._textos(comp)
    clave = qbkey(lista_de(data))
    songs = {p.name.lower(): p for p in (comp / "SONGS").glob("*_song.pak.xen")}
    music = {p.name.lower(): p for p in (comp.parent / "music").glob("*.fsb.xen")}
    out: dict[str, tuple[Gh5Song, dict]] = {}
    for _t, _k, d in anim_origen.archivos_pak(comp / "PAK" / "qb.pak.xen"):
        if clave.to_bytes(4, "big") not in d:
            continue
        try:
            it = QbFile(d).find(clave)
        except Exception:       # un script que solo la nombra
            continue
        if it is None or not isinstance(it.value, QbStruct):
            continue
        for m in it.value.members:
            s = m.value
            n = s.get(qbkey("name")).decode("latin-1")
            b = n.lower()
            texto = {c: lista_juego._limpia(textos.get(s.get(qbkey(c)), "")) for c in ("title", "artist")}
            if f"{b}_song.pak.xen" not in songs or not texto["title"]:
                raise ValueError(f"{n}: esta en la lista del juego pero falta su pak o su titulo")
            dif = {p: s.get(qbkey(f"{p}_difficulty_rating")) for p in ("guitar", "bass", "vocals", "drums", "band")}
            anio = s.get(qbkey("year"))
            out[b] = (Gh5Song(n, songs[f"{b}_song.pak.xen"], {x: music[f"{b}_{x}.fsb.xen"] for x in ("1", "2", "3", "preview")}),
                      {**texto, "year": anio if isinstance(anio, int) and 1900 < anio < 2100 else 0,
                       "duration": s.get(qbkey("duration")) or 0, "difficulty": {a: b_ for a, b_ in dif.items() if b_},
                       **lista_juego._de_wor(s, nombres)})
    return out


def lista_de(data: Path) -> str:
    """Que lista tiene el disco: de ahi sale que juego es."""
    ds = [d for _t, _k, d in anim_origen.archivos_pak(anim_origen._comprimidos(Path(data)) / "PAK" / "qb.pak.xen")]
    for n in reversed(LISTAS):          # Band Hero nombra tambien la de Guitar Hero 5
        for d in ds:
            if qbkey(n).to_bytes(4, "big") in d:
                try:
                    it = QbFile(d).find(qbkey(n))
                except Exception:
                    continue
                if it is not None and isinstance(it.value, QbStruct):
                    return n
    raise SystemExit(f"{data}: no es Guitar Hero 5 ni Band Hero")


def secciones(note: bytes) -> dict[int, tuple[int, int, bytes]]:
    """{nombre: (tipo, tamano de elemento, datos)} de un .note"""
    out, off = {}, 0x1C
    for _ in range(struct.unpack_from(">I", note, 8)[0]):
        name, n, typ, size = struct.unpack_from(">4I", note, off)
        out[name] = (typ, size, note[off + 16:off + 16 + n * size])
        off += 16 + n * size
    if off != len(note):
        raise ValueError(f".note con formato inesperado ({off} != {len(note)})")
    return out


def note_a_wor(note: bytes) -> bytes:
    k_exp, out = qbkey("drumsexpertinstrument"), b""
    secs = secciones(note)
    for name, (typ, size, d) in secs.items():
        if name == k_exp and size == 8:
            typ, size, d = qbkey("gh6_expert_drum_note"), 9, b"".join(d[i:i + 8] + b"\0" for i in range(0, len(d), 8))
        out += struct.pack(">4I", name, len(d) // size, typ, size) + d
    return struct.pack(">I", MAGIC) + note[4:8] + struct.pack(">I", len(secs)) + note[12:0x1C] + out


def lee_perf(perf: bytes) -> tuple[dict[int, bytes], list[tuple[int, ...]]]:
    """({pista: cortes de camara en bruto}, listas de bucles en el orden del archivo)"""
    cams, listas, off = {}, [], 0x1C
    for _ in range(struct.unpack_from(">I", perf, 8)[0]):
        name, n, typ = struct.unpack_from(">III", perf, off)
        if typ not in (K_CAM, K_LOOPS):
            raise ValueError(f".perf con una seccion desconocida ({typ:08x})")
        size = n * (7 if typ == K_CAM else 108)
        d = perf[off + 12:off + 12 + size]
        if typ == K_CAM:
            cams[name] = d
        elif n:
            listas.append(struct.unpack(">27I", d))
        off += 12 + size
    if off != len(perf):
        raise ValueError(f".perf con formato inesperado ({off} != {len(perf)})")
    return cams, listas


def perf_a_wor(molde: bytes, cams: dict[int, bytes]) -> bytes:
    """El .perf de la plantilla con las camaras de la cancion, iguales a como estaban."""
    out, off = bytearray(molde[:0x1C]), 0x1C
    for _ in range(struct.unpack_from(">I", molde, 8)[0]):
        name, n, typ = struct.unpack_from(">III", molde, off)
        fin = off + 12 + n * (7 if typ == K_CAM else 1000)
        d = cams.get(name, b"") if typ == K_CAM else molde[off + 12:fin]
        out += struct.pack(">III", name, len(d) // 7 if typ == K_CAM else n, typ) + d
        off = fin
    return bytes(out)


def _juegos(listas: list[tuple[int, ...]]) -> dict[str, int]:
    """{musico: juego de bucles} de hombre. El orden de las listas en el archivo no es fijo: se miran los nombres."""
    nombres = band_loops._nombres()[1]
    hombre = qbkey("facial_anims_male_rocker")
    for v in sorted((v for v in listas if hombre in v), key=lambda v: -sum(v[i * 6 + 1] in nombres for i in range(3))):
        return {m: v[i * 6 + 1] for i, m in enumerate(MUSICOS)}
    return {}


class AnimDisco:
    """Las .ska del disco que una cancion usa pero no lleva dentro (perm_anims, paks de momento u otra cancion)."""

    def __init__(self, data: Path):
        self.comp, self.donde = anim_origen._comprimidos(Path(data)), None

    def _indice(self) -> dict[int, tuple[Path, int]]:
        out: dict[int, tuple[Path, int]] = {}
        # L_*_Moment_<cancion>_anims: los bailes propios de una cancion (No Doubt en Band Hero), fuera de su pak
        for p in [self.comp / "PAK" / "perm_anims.pak.xen", *sorted((self.comp / "PAK").glob("L_*_Moment_*_anims.pak.xen")),
                  *sorted((self.comp / "SONGS").glob("*_song.pak.xen"))]:
            for i, (t, k, _d) in enumerate(anim_origen.archivos_pak(p) if p.is_file() else ()):
                if t == SKA_TYPE:
                    out.setdefault(k, (p, i))
        return out

    def __call__(self, k: int) -> bytes | None:
        if self.donde is None:
            self.donde = self._indice()
        if k not in self.donde:
            return None
        p, i = self.donde[k]
        return anim_origen.archivos_pak(p)[i][2]


def momento_valido(d: bytes, ventanas: list[tuple[int, int, set[int]]]) -> bytes:
    """La pista de momento sin los cortes que WoR no puede ensenar: tomas que esa pista no tiene y camaras 3..6 de un clip
    que no esta sonando o cuya animacion no existe en el disco (se verian desde debajo del escenario). En esos tramos el
    juego usa la otra pista, que cubre toda la cancion."""
    out = b""
    for i in range(0, len(d), 7):
        t, ms, n = struct.unpack_from(">IHB", d, i)
        if n in CLIP:
            vale = any(n - 3 in slots and a <= t + 100 and min(b, t + ms) - max(a, t) > 0.5 * ms for a, b, slots in ventanas)
        else:
            vale = n in MOMENTO
        out += d[i:i + 7] if vale else b""
    return out


def convierte_pak(song: Gh5Song, molde: bytes, informe: dict, disco: AnimDisco | None = None) -> bytes:
    """PAK de WoR con el nombre de la plantilla."""
    n = song.name
    src = read_pak(dechnk(song.pak_path.read_bytes()))[0]
    por_ruta = {e.fullname: e for e in src}
    note = por_ruta[qbkey(f"songs{BS}{n}.note")].data
    mid = QbFile(por_ruta[qbkey(f"songs{BS}{n}.mid.qb")].data)
    cams, listas = lee_perf(por_ruta[qbkey(f"songs{BS}{n}.perf")].data)
    se = QbFile(por_ruta[scriptevents_qb_key(n)].data)
    ev_it = se.find(qbkey(f"{n}_scriptevents"))
    eventos = ev_it.value.values if ev_it and isinstance(ev_it.value, QbArray) and ev_it.value.elem == "struct" else []
    ska = {e.fullname: e for e in src if e.type == SKA_TYPE}

    # --- momentos de banda
    frames, clips = ska_frames(src), {}
    llamados = {ev.get(K_PARAMS).get(K_CLIP) for ev in eventos if ev.get(K_SCR) == PLAY_CLIP}
    informe.update(clips_llamados=len(llamados), sin_ska=0)
    for it in se.items:
        st = translate(it.value, frames) if it.name in llamados and isinstance(it.value, QbStruct) else None
        if st is None:
            continue
        for c in (c for campo in ("characters", "cameras") for c in st.get(K[campo]).values if isinstance(c, QbStruct)):
            k = c.get(K["anim"])
            d = disco(k) if disco and k and k not in ska else None
            if d is not None:
                ska[k] = copy.copy(next(iter(ska.values())))
                ska[k].fullname = ska[k].name = k
                ska[k].data = d
                informe["de_otro_pak"] = informe.get("de_otro_pak", 0) + 1
        # sin su .ska el musico se queda en pose T, y la camara, en el origen
        for campo in ("characters", "cameras"):
            m = next(m for m in st.members if m.name == K[campo])
            hay = [c for c in m.value.values if c.get(K["anim"]) in ska] if m.value.elem == "struct" else []
            informe["sin_ska"] += len(m.value.values) - len(hay)
            m.value = QbArray("struct", hay) if hay else QbArray("empty", [])
        if st.get(K_CHARS).values:
            clips[it.name] = st
    informe["clips"] = len(clips)

    # --- eventos y bucles
    extra = completa_clips([ev for ev in eventos if ev.get(K_SCR) != PLAY_LOOP and wt_event_ok(ev, clips)], clips)
    quedan = {id(ev) for ev in eventos if ev.get(K_SCR) in VUELVE_A_ESPERA | {PLAY_LOOP} or wt_event_ok(ev, clips)}
    informe["eventos_fuera"] = len(eventos) - len(quedan)
    paradas = [(ev.get(qbkey("time"), 0), ev.get(K_PARAMS).get(qbkey("name")) if isinstance(ev.get(K_PARAMS), QbStruct) else None)
               for ev in eventos if ev.get(K_SCR) in VUELVE_A_ESPERA]
    k_mom = qbkey("momentcameras")
    antes = len(cams.get(k_mom, b""))
    cams[k_mom] = momento_valido(cams.get(k_mom, b""), clip_windows(extra, clips))
    informe["cortes_fuera"] = (antes - len(cams[k_mom])) // 7
    secs = secciones(note)

    def tiempos(seccion: str) -> list[int]:
        _t, size, d = secs.get(qbkey(seccion), (0, 4, b""))
        return [struct.unpack_from(">I", d, i)[0] for i in range(0, len(d), size)]
    _t, _s, vd = secs.get(qbkey("vocals"), (0, 7, b""))
    vocals = [struct.unpack_from(">IHB", vd, i) for i in range(0, len(vd), 7)]
    linea = band_loops.linea_de_bucles(_juegos(listas), tiempos("guitarexpertinstrument"), vocals, tiempos("guitarmarkers"),
                                       tiempos("fretbar"))
    propios = band_loops.de_la_cancion(eventos)       # los que elige la cancion mandan sobre los generados
    linea.update(propios)
    informe["bucles_propios"] = sorted(propios)
    loops = band_loops.coloca(linea, tramos_de_clip(extra, clips), paradas)
    informe["bucles"] = len(loops)

    def con_bucles(de_plantilla):
        return loops + band_loops.eventos_de_animo(de_plantilla, min((e.get(qbkey("time")) for e in loops), default=0))

    # --- pak
    entries, last, first = read_pak(molde)
    t = TEMPLATE
    ctx = entries[0].ctx
    entries = [e for e in entries if e.type != SKA_TYPE]
    finales: list = []
    for e in entries:
        propio = next((x for x in src if x.type == e.type and x.fullname == qbkey(f"songs{BS}{n}.mid.qs")), None)
        if propio is not None and e.fullname == qbkey(f"songs{BS}{t}.mid.qs"):
            e.data = propio.data                    # nombres de las secciones
        elif e.type == NOTE:
            e.data = struct.pack(">II", MAGIC, qbkey(t)) + note_a_wor(note)[8:]
        elif e.fullname == qbkey(f"songs{BS}{t}.mid.qb"):
            e.data = build_mid_qb(e.data, t, mid, n)
            q, caras = QbFile(e.data), mid.find(qbkey(f"{n}_facial"))
            if caras is not None and isinstance(caras.value, QbArray) and caras.value.elem == "struct":
                # las que no llevan params son llamadas a dummy_function (Band Hero): no hacen nada, fuera
                ok = [copy.deepcopy(v) for v in caras.value.values
                      if isinstance(v.get(K_PARAMS), QbStruct) and v.get(K_PARAMS).get(qbkey("anim")) in ska]
                q.find(qbkey(f"{t}_facial")).value = QbArray("struct", ok) if ok else QbArray("empty", [])
                e.data = q.build()
        elif e.type == QB and QbFile(e.data).find(qbkey(f"{t}_scriptevents")) is not None:
            q = QbFile(filter_scriptevents(e.data, t, extra, clips, con_bucles))
            q.items = [i for i in q.items if i.name in clips or not isinstance(i.value, QbStruct)]  # los de la plantilla
            e.data, finales = q.build(), q.find(qbkey(f"{t}_scriptevents")).value.values
    for e in entries:
        if e.type == PERF:
            e.data = rebuild_perf_lists(perf_a_wor(e.data, cams), finales)
    for e in ska.values():
        e = copy.copy(e)
        if not is_wor(e.data):
            raise ValueError("una .ska no esta en el formato de WoR")
        e.data, e.ctx = convert_wt_to_wor(e.data), ctx
        entries.append(e)
    informe["ska"] = len(ska)
    # guitarrista y bajista en el lado de WoR (No Doubt los tiene al reves)
    out, informe["lados_cambiados"] = arregla_pak(write_pak(entries, header_area=first, last=last))
    return out


def convierte(song: Gh5Song, ficha: Cancion, molde: bytes, assets: Path, table, disco: AnimDisco | None = None) -> dict:
    """La carpeta completa de la cancion en ficha.dir. Devuelve lo que se ha traducido y lo que no."""
    informe: dict = {}
    pak = rename_song_pak(convierte_pak(song, molde, informe, disco), TEMPLATE, ficha.id)
    pak, informe["volumen"] = set_rms(pak, ficha.id, song)
    ficha.data.mkdir(parents=True, exist_ok=True)
    build_audio(song, ficha.id, assets, table, ficha.data)
    tmp = ficha.pak.with_suffix(".tmp")
    tmp.write_bytes(pak)
    tmp.replace(ficha.pak)
    escribe(ficha)                      # al final: sin la ficha el juego no mira la carpeta
    return informe
