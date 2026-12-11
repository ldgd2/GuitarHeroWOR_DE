"""Guitarrista y bajista en el lado de WoR dentro de los clips de una cancion.

En WoR, desde el sitio del cantante, el guitarrista queda a un lado (raiz z ~ +2.4) y el bajista al otro (~ -2.3);
los escenarios ponen sus camaras ahi. Algunas canciones de otros juegos (No Doubt: el bajista toca en el otro lado)
traen los clips al reves: el bajista acaba encima del guitarrista y su camara enfoca un sitio vacio.
Arreglo: en cada clip, la animacion que cae en el lado del guitarrista es del guitarrista y la del otro lado, del
bajista (son animaciones de guitarra las dos); si solo uno de ellos esta en el clip y cae en el lado ajeno, se le da
al otro.
"""
from __future__ import annotations

from cas_archive import qbkey
from qb_io import QbArray, QbFile, QbStruct
from ska_convert import read_ska
from wor_pak import chnk, dechnk, read_pak, write_pak

SKA = 0x745DCD45
QB = qbkey(".qb")
K_NAME, K_ANIM, K_NODE, K_CHARS = qbkey("name"), qbkey("anim"), qbkey("startnode"), qbkey("characters")
GUIT, BASS = qbkey("guitarist"), qbkey("bassist")
# z del sitio de cada musico respecto al cantante en un escenario de WoR (aproximado: basta el signo)
NODO_Z = {b"vocalist_start": 0.0, b"guitarist_start": 2.4, b"bassist_start": -2.4}
UMBRAL = 1.0


def _pon(c: QbStruct, k: int, v) -> None:
    for m in c.members:
        if m.name == k:
            m.value = v


def _z0(data: bytes) -> float | None:
    s = read_ska(data)
    if not s.trans:
        return None
    v = s.trans[min(s.trans)][0]
    return v[3] if len(v) >= 4 else v[2]


def _lado(c: QbStruct, ska: dict[int, bytes], cache: dict) -> int:
    """+1 lado del guitarrista, -1 del bajista, 0 no se sabe"""
    a, n = c.get(K_ANIM), c.get(K_NODE)
    if a not in ska or not isinstance(n, bytes) or n.lower() not in NODO_Z:
        return 0
    if a not in cache:
        try:
            cache[a] = _z0(ska[a])
        except Exception:  # noqa: BLE001
            cache[a] = None
    if cache[a] is None:
        return 0
    z = NODO_Z[n.lower()] + cache[a]
    return 1 if z > UMBRAL else -1 if z < -UMBRAL else 0


def arregla_qb(data: bytes, ska: dict[int, bytes]) -> tuple[bytes, int]:
    q = QbFile(data)
    cache: dict = {}
    n = 0
    for it in q.items:
        if not isinstance(it.value, QbStruct):
            continue
        ch = it.value.get(K_CHARS)
        if not (isinstance(ch, QbArray) and ch.elem == "struct"):
            continue
        por = {c.get(K_NAME): c for c in ch.values if c.get(K_NAME) in (GUIT, BASS)}
        g, b = por.get(GUIT), por.get(BASS)
        lg = _lado(g, ska, cache) if g else 0
        lb = _lado(b, ska, cache) if b else 0
        if g and b and lg == -1 and lb == 1:
            _pon(g, K_NAME, BASS)
            _pon(b, K_NAME, GUIT)
            n += 1
        elif g and not b and lg == -1:
            _pon(g, K_NAME, BASS)
            n += 1
        elif b and not g and lb == 1:
            _pon(b, K_NAME, GUIT)
            n += 1
    return (q.build() if n else data), n


def arregla_pak(raw: bytes, minimo: int = 3) -> tuple[bytes, int]:
    """Devuelve el pak arreglado y cuantos clips cambio (0: igual que estaba). Con menos de `minimo` clips al reves
    se deja: un clip suelto suele ser un cruce de escenario a proposito (WoR tiene uno en Fascination Street)."""
    era_chnk = raw[:4] == b"CHNK"
    ents, last, first = read_pak(dechnk(raw) if era_chnk else raw)
    ska = {e.fullname: e.data for e in ents if e.type == SKA}
    total = 0
    for e in ents:
        if e.type == QB:
            e.data, n = arregla_qb(e.data, ska)
            total += n
    if total < minimo:
        return raw, 0
    out = write_pak(ents, header_area=first, last=last)
    return (chnk(out) if era_chnk else out), total
