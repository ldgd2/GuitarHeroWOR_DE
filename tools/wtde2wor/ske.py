"""Esqueletos .ske de GHWT / WoR (X360, big endian, 128 huesos, 14592 bytes).

    0x0080  traslacion local por hueso (4 floats)
    0x0880  rotacion local por hueso (cuaternion x y z w)
    0x1080  matriz inversa de la pose de reposo (4x4, filas; traslacion en la ultima fila)
    0x3080  nombre (clave) de cada hueso
    0x3280  clave del padre (0 = raiz)
Matriz local = rotacion del cuaternion + traslacion en la ultima fila; mundo = local x mundo del padre.

Los personajes de bateria usan un segundo esqueleto (CAS_Full_Body body_skeleton2). Solo cambian los huesos de
instrumento e IK:
    WoR: las baquetas (bone_guitar_body, BONE_GUITAR_FRET_POS) cuelgan de las palmas y siguen a las manos.
    WT:  las baquetas cuelgan de la raiz y las manos van por IK a ellas (Bone_IK_hand_Slave_L/R).
Con el montaje de WT las animaciones de bateria de WoR descolocan los brazos y hunden al personaje bajo el
escenario. wor_drummer() monta el de bateria de WoR sobre el esqueleto propio del personaje.
"""
from __future__ import annotations

import struct

import numpy as np

SIZE = 14592
BONES = 128
T, Q, M, NAME, PARENT = 0x80, 0x880, 0x1080, 0x3080, 0x3280


def _read(d: bytes):
    t = np.array(struct.unpack_from(">512f", d, T), dtype=np.float64).reshape(BONES, 4)
    q = np.array(struct.unpack_from(">512f", d, Q), dtype=np.float64).reshape(BONES, 4)
    names = list(struct.unpack_from(">128I", d, NAME))
    parents = list(struct.unpack_from(">128I", d, PARENT))
    return t, q, names, parents


def _qmat(q) -> np.ndarray:
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _worlds(t, q, names, parents) -> list[np.ndarray]:
    index = {n: i for i, n in enumerate(names)}
    worlds: list[np.ndarray | None] = [None] * BONES

    def get(i: int) -> np.ndarray:
        if worlds[i] is None:
            loc = np.eye(4)
            loc[:3, :3] = _qmat(q[i])
            loc[3, :3] = t[i, :3]
            p = parents[i]
            worlds[i] = loc @ get(index[p]) if p in index and index[p] != i else loc
        return worlds[i]

    return [get(i) for i in range(BONES)]


def _rig_bones(normal: bytes, drummer: bytes) -> list[int]:
    """Huesos que cambian del esqueleto normal al de bateria (los de instrumento e IK)."""
    tn, qn, nn, pn = _read(normal)
    td, qd, nd, pd = _read(drummer)
    if nn != nd:
        raise ValueError("ske: los dos esqueletos de WoR no tienen los mismos huesos")
    wn, wd = _worlds(tn, qn, nn, pn), _worlds(td, qd, nd, pd)
    out = []
    for i in range(BONES):
        r = wn[i][:3, :3].T @ wd[i][:3, :3]
        ang = np.degrees(np.arccos(np.clip((np.trace(r) - 1) / 2, -1, 1)))
        if pn[i] != pd[i] or ang > 5 or np.linalg.norm(wn[i][3, :3] - wd[i][3, :3]) > 0.02:
            out.append(i)
    return out


def wor_drummer(custom: bytes, wor_normal: bytes, wor_drummer_ske: bytes) -> bytes:
    """Esqueleto de bateria al estilo de WoR para un esqueleto propio: los huesos del cuerpo son los del
    personaje y los de instrumento/IK (padre, traslacion y rotacion locales) los del de bateria de WoR."""
    if len(custom) != SIZE or len(wor_normal) != SIZE or len(wor_drummer_ske) != SIZE:
        raise ValueError("ske: tamano inesperado")
    t, q, names, parents = _read(custom)
    td, qd, nd, pd = _read(wor_drummer_ske)
    by_name = {n: i for i, n in enumerate(nd)}
    rig = {names.index(nd[i]) for i in _rig_bones(wor_normal, wor_drummer_ske) if nd[i] in names}
    out = bytearray(custom)
    for i in rig:
        j = by_name[names[i]]
        t[i], q[i], parents[i] = td[j], qd[j], pd[j]
        struct.pack_into(">4f", out, T + 16 * i, *td[j])
        struct.pack_into(">4f", out, Q + 16 * i, *qd[j])
        struct.pack_into(">I", out, PARENT + 4 * i, pd[j])
    # matrices inversas de los huesos tocados y de los que cuelgan de ellos
    worlds = _worlds(t, q, names, parents)
    index = {n: k for k, n in enumerate(names)}
    touched = set(rig)
    changed = True
    while changed:
        changed = False
        for k in range(BONES):
            if k not in touched and parents[k] in index and index[parents[k]] in touched:
                touched.add(k)
                changed = True
    for k in touched:
        struct.pack_into(">16f", out, M + 64 * k, *np.linalg.inv(worlds[k]).reshape(16))
    return bytes(out)
