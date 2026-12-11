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


# ------------------------------------------------------------- esqueleto propio a partir de articulaciones

# hueso de WoR -> el hijo hacia el que apunta (de su direccion sale el giro de la pose de reposo)
_MAIN_CHILD = {1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 7: 8, 8: 9, 9: 10, 11: 12, 12: 13, 13: 14,
               15: 16, 16: 17, 17: 25, 18: 19, 19: 20, 20: 26}


def _align(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Giro minimo (para vectores fila: v @ R) que lleva la direccion a a la de b."""
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    if np.linalg.norm(v) < 1e-9:
        if c > 0:
            return np.eye(3)
        axis = np.cross(a, [1.0, 0.0, 0.0])
        if np.linalg.norm(axis) < 1e-6:
            axis = np.cross(a, [0.0, 1.0, 0.0])
        axis /= np.linalg.norm(axis)
        rc = 2 * np.outer(axis, axis) - np.eye(3)
        return rc.T
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    rc = np.eye(3) + vx + vx @ vx * (1.0 / (1.0 + c))      # columnas: rc @ a = b
    return rc.T


def _mat_quat(m: np.ndarray) -> tuple[float, float, float, float]:
    """Inversa de _qmat: cuaternion (x, y, z, w) con _qmat(q) == m."""
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        w, x, y, z = (m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        w, x, y, z = (m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        w, x, y, z = (m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s
    return float(x), float(y), float(z), float(w)


def fit_to_joints(generic: bytes, joints: dict[int, "np.ndarray | tuple"]) -> bytes:
    """Esqueleto propio de un personaje que no viene de Neversoft (DJ Hero): los huesos, nombres y jerarquia del
    generico de WoR (las animaciones del juego valen tal cual), con las articulaciones en `joints` (indice de hueso
    de WoR -> posicion en metros, en el espacio de la malla) y la pose de reposo de la malla (T-pose, A-pose...).

    Cada hueso gira lo justo para que su hijo principal (_MAIN_CHILD) quede donde dice la malla: asi las traslaciones
    locales siguen el eje de las del generico y las rotaciones de las animaciones de WoR le sientan igual. Los huesos
    sin articulacion (giro, cara, dedos) se colocan como en el generico respecto a su padre, a la escala del
    personaje; los que no cuelgan de la cadera (instrumento, IK) quedan como en el generico."""
    if len(generic) != SIZE:
        raise ValueError("ske: tamano inesperado")
    t, q, names, parents = _read(generic)
    wg = _worlds(t, q, names, parents)
    index = {n: i for i, n in enumerate(names)}
    par = [index[p] if p in index and index[p] != i else None for i, p in enumerate(parents)]
    rg = [w[:3, :3] for w in wg]
    pg = [w[3, :3] for w in wg]
    J = {int(k): np.asarray(v, dtype=np.float64) for k, v in joints.items()}

    def under_hips(i: int) -> bool:
        while i is not None:
            if i == 1:
                return True
            i = par[i]
        return False

    k = 1.0
    if 1 in J and 6 in J:
        k = float(np.linalg.norm(J[6] - J[1]) / max(1e-6, np.linalg.norm(pg[6] - pg[1])))

    rc: list = [None] * BONES
    pc: list = [None] * BONES
    dc: list = [None] * BONES

    def solve(i: int) -> None:
        if rc[i] is not None:
            return
        p = par[i]
        if p is not None:
            solve(p)
        if p is None or not under_hips(i):
            rc[i], pc[i], dc[i] = rg[i], pg[i], np.eye(3)
            return
        if i in J:
            pc[i] = J[i]
        else:
            local = (pg[i] - pg[p]) @ rg[p].T
            pc[i] = pc[p] + (local * k) @ rc[p]
        c = _MAIN_CHILD.get(i)
        if c is not None and i in J and c in J and np.linalg.norm(J[c] - J[i]) > 1e-4:
            dc[i] = _align(pg[c] - pg[i], J[c] - J[i])
        else:
            dc[i] = dc[p] if dc[p] is not None else np.eye(3)
        rc[i] = rg[i] @ dc[i]

    for i in range(BONES):
        solve(i)
    out = bytearray(generic)
    for i in range(BONES):
        p = par[i]
        if p is None:
            loc_r, loc_t = rc[i], pc[i]
        else:
            loc_r = rc[i] @ rc[p].T
            loc_t = (pc[i] - pc[p]) @ rc[p].T
        struct.pack_into(">3f", out, T + 16 * i, *loc_t)
        struct.pack_into(">4f", out, Q + 16 * i, *_mat_quat(loc_r))
    t2, q2, n2, p2 = _read(bytes(out))
    for i, w in enumerate(_worlds(t2, q2, n2, p2)):
        struct.pack_into(">16f", out, M + 64 * i, *np.linalg.inv(w).reshape(16))
    return bytes(out)
