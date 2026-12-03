// Mallas de un objeto three.js -> partes por material para wor_model.py (ver realmodels.js). Sin dependencias de la
// vista (se prueba con node: DEStudio/web/tests/props3d.test.mjs).
import * as THREE from 'three';

export const MAX_TEX = 512, MAX_TRIS = 300000;
const b64 = typed => {
  const u8 = new Uint8Array(typed.buffer, typed.byteOffset, typed.byteLength);
  let s = '';
  for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
  return btoa(s);
};
const toSRGB = v => (v <= 0.0031308 ? v * 12.92 : 1.055 * Math.pow(v, 1 / 2.4) - 0.055);

function imagePng(map) {
  const img = map?.image;
  if (!img || !(img.width > 0) || typeof document === 'undefined') return null;
  const k = Math.min(1, MAX_TEX / Math.max(img.width, img.height));
  const c = document.createElement('canvas');
  c.width = Math.max(4, Math.round(img.width * k)); c.height = Math.max(4, Math.round(img.height * k));
  try {
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL('image/png').split(',')[1];
  } catch { return null; }   // imagen que el navegador no deja leer
}

// partes (una por material) del objeto three.js `root`, en su espacio con la escala `scale` aplicada
// Luz horneada: el material de WoR que usamos (D_1VertexColorOnly) no tiene luz y todo saldria plano. Se multiplica el
// color de cada vertice por una luz principal (de arriba y de frente), un relleno suave y luz ambiente, con la normal
// girada a como esta el objeto al empezar. shade = {q: giro del objeto (Quaternion), amount: 0..1} o null.
const KEY = new THREE.Vector3(0.3, 0.85, 0.45).normalize(), FILL = new THREE.Vector3(-0.55, 0.15, -0.4).normalize();
export function shadeFactor(nw, amount = 1) {
  const s = 0.38 + 0.62 * Math.max(0, nw.dot(KEY)) + 0.22 * Math.max(0, nw.dot(FILL));
  return 1 + (Math.min(1.08, s) - 1) * amount;
}
export function meshParts(root, scale, warns, name, shade = null) {
  const nw = new THREE.Vector3();
  root.updateMatrixWorld(true);
  const inv = root.matrixWorld.clone().invert(), S4 = new THREE.Matrix4().makeScale(...scale);
  const parts = new Map();
  let total = 0;
  const v = new THREE.Vector3(), n = new THREE.Vector3(), nm = new THREE.Matrix3();
  root.traverse(m => {
    if (!m.isMesh || !m.geometry?.attributes?.position || m.visible === false) return;
    let g = m.geometry;
    if (!g.attributes.normal) { g = g.clone(); g.computeVertexNormals(); }
    const M = S4.clone().multiply(inv.clone().multiply(m.matrixWorld));
    nm.getNormalMatrix(M);
    const flip = M.determinant() < 0;   // escala negativa: se da la vuelta a los triangulos
    const pos = g.attributes.position, nor = g.attributes.normal, uv = g.attributes.uv, col = g.attributes.color;
    const idx = g.index;
    const mats = [].concat(m.material);
    const groups = g.groups?.length ? g.groups : [{ start: 0, count: idx ? idx.count : pos.count, materialIndex: 0 }];
    for (const gr of groups) {
      const mat = mats[gr.materialIndex] || mats[0];
      if (!mat || mat.blending === THREE.AdditiveBlending) continue;
      const key = mat.uuid;
      if (!parts.has(key)) {
        const c = mat.color ? [toSRGB(mat.color.r), toSRGB(mat.color.g), toSRGB(mat.color.b)] : [1, 1, 1];
        parts.set(key, { mat, pos: [], normal: [], color: [], uv: [], tris: [], remap: new Map(), diffuse: [...c, mat.transparent ? mat.opacity ?? 1 : 1],
          flipY: mat.map ? mat.map.flipY !== false : true });
      }
      const P = parts.get(key), remap = new Map();
      const vert = i => {
        let j = remap.get(i);
        if (j !== undefined) return j;
        j = P.pos.length / 3; remap.set(i, j);
        v.fromBufferAttribute(pos, i).applyMatrix4(M); P.pos.push(v.x, v.y, v.z);
        n.fromBufferAttribute(nor, i).applyMatrix3(nm).normalize(); P.normal.push(n.x || 0, n.y || 0, n.z || 1);
        if (uv) { const y = uv.getY(i); P.uv.push(uv.getX(i), P.flipY ? y : 1 - y); } else P.uv.push(0, 0);
        const L = shade ? shadeFactor(nw.copy(n).applyQuaternion(shade.q).normalize(), shade.amount ?? 1) : 1;
        if (col) P.color.push(toSRGB(col.getX(i)) * L, toSRGB(col.getY(i)) * L, toSRGB(col.getZ(i)) * L, col.itemSize > 3 ? col.getW(i) : 1);
        else P.color.push(L, L, L, 1);
        return j;
      };
      for (let t = gr.start; t + 2 < gr.start + gr.count; t += 3) {
        if (total >= MAX_TRIS) break;
        const a = idx ? idx.getX(t) : t, b = idx ? idx.getX(t + 1) : t + 1, c = idx ? idx.getX(t + 2) : t + 2;
        P.tris.push(vert(a), ...(flip ? [vert(c), vert(b)] : [vert(b), vert(c)]));
        total++;
      }
    }
  });
  if (total >= MAX_TRIS) warns.push(`${name}: mas de ${MAX_TRIS} triangulos; se exporta solo una parte (simplifica el modelo)`);
  return [...parts.values()].filter(P => P.tris.length).map(P => ({
    pos: b64(new Float32Array(P.pos)), normal: b64(new Float32Array(P.normal)), color: b64(new Float32Array(P.color)),
    uv: b64(new Float32Array(P.uv)), tris: b64(new Uint32Array(P.tris)), image: imagePng(P.mat.map), diffuse: P.diffuse,
    verts: P.pos.length / 3,
  }));
}

