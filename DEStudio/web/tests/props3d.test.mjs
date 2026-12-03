// Pruebas de los objetos 3D del editor (sin navegador):  node DEStudio/web/tests/props3d.test.mjs [salida.json]
//   - animacion por claves (propanim.js): interpolacion, saltos, claves desde el gizmo, muestreo para el juego
//   - importacion de archivos 3D (import3d.js): OBJ y STL -> .glb que se vuelve a leer
//   - extraccion de mallas para el juego (meshparts.js): partes por material, escala, giro, uv
// Con [salida.json] escribe las partes de un modelo para que la prueba de Python las convierta a .mdl.
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { fitDur, propPose, sampleMotion, setKey, syncRest } from '../src/viewport/propanim.js';
import { meshParts } from '../src/camera/meshparts.js';

// lo que el exportador de glTF necesita del navegador
globalThis.FileReader ??= class {
  readAsArrayBuffer(b) { b.arrayBuffer().then(r => { this.result = r; this.onloadend?.(); this.onload?.(); }); }
  readAsDataURL(b) { b.arrayBuffer().then(r => { this.result = 'data:application/octet-stream;base64,' + Buffer.from(r).toString('base64'); this.onloadend?.(); this.onload?.(); }); }
};
const { importModel } = await import('../src/viewport/import3d.js');

let n = 0;
const near = (a, b, eps = 1e-4, msg) => { assert.ok(Math.abs(a - b) < eps, `${msg}: ${a} != ${b}`); };
const test = async (name, fn) => { await fn(); n++; console.log('ok', name); };

await test('pose sin claves = pose del objeto', () => {
  const P = propPose({ pos: [1, 2, 3], rot: [0, 90, 0], scale: [2, 2, 2] }, 5000);
  assert.deepEqual(P.pos.toArray(), [1, 2, 3]);
  near(P.q.y, Math.SQRT1_2, 1e-6, 'giro');
  assert.deepEqual(P.scale.toArray(), [2, 2, 2]);
});

await test('interpolacion entre claves (desde el inicio del objeto)', () => {
  const p = { t: 1000, dur: 4000, pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] };
  setKey(p, 0, [0, 0, 0], [0, 0, 0], [1, 1, 1]);
  setKey(p, 2000, [10, 0, 0], [0, 180, 0], [1, 1, 1]);
  p.keys[0].ease = 'linear';
  near(propPose(p, 2000).pos.x, 5, 1e-6, 'mitad lineal');
  near(propPose(p, 500).pos.x, 0, 1e-6, 'antes de la primera');
  near(propPose(p, 9000).pos.x, 10, 1e-6, 'despues de la ultima');
  p.keys[0].ease = 'smooth';
  assert.ok(propPose(p, 1500).pos.x < 2.5, 'suave: empieza despacio');
  p.keys[0].ease = 'step';
  near(propPose(p, 2999).pos.x, 0, 1e-6, 'salto: aun no');
  near(propPose(p, 3000).pos.x, 10, 1e-6, 'salto: en la clave');
});

await test('clave en el mismo fotograma se sustituye; la duracion crece', () => {
  const p = { t: 0, dur: 1000, pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] };
  setKey(p, 0, [0, 0, 0], [0, 0, 0], [1, 1, 1]);
  setKey(p, 3000, [1, 0, 0], [0, 0, 0], [1, 1, 1]);
  setKey(p, 3010, [2, 0, 0], [0, 0, 0], [1, 1, 1]);
  assert.equal(p.keys.length, 2);
  assert.equal(p.keys[1].pos[0], 2);
  fitDur(p); assert.ok(p.dur >= 3000);
  p.keys[0].pos = [5, 5, 5]; syncRest(p); assert.deepEqual(p.pos, [5, 5, 5]);
});

await test('muestreo para el juego: tiempos de cancion, claves exactas, tramos quietos fuera', () => {
  const p = { t: 1000, dur: 6000, pos: [0, 0, 0], rot: [0, 0, 0], scale: [1, 1, 1] };
  setKey(p, 0, [0, 0, 0], [0, 0, 0], [1, 1, 1]);
  setKey(p, 1000, [0, 0, 0], [0, 0, 0], [1, 1, 1]);        // quieto el primer segundo
  setKey(p, 2000, [4, 0, 0], [0, 0, 0], [1, 1, 1]);
  p.keys[1].ease = 'step';
  const s = sampleMotion(p, 1000, 7000);
  assert.equal(s[0][0], 1000); assert.equal(s.at(-1)[0], 7000);
  for (let i = 1; i < s.length; i++) assert.ok(s[i][0] > s[i - 1][0], 'en orden');
  const at = t => s.find(x => x[0] === t);
  assert.ok(at(2999) && at(3000), 'el salto lleva el instante de antes y el de la clave');
  near(at(2999)[1][0], 0, 1e-6, 'antes del salto'); near(at(3000)[1][0], 4, 1e-6, 'tras el salto');
  assert.ok(s.filter(x => x[0] > 1000 && x[0] < 2000).length <= 1, 'el tramo quieto no se repite');
  assert.deepEqual(sampleMotion({ pos: [0, 0, 0] }, 0, 1000), [], 'sin claves no hay movimiento');
  const fix = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), Math.PI / 2);
  near(sampleMotion(p, 1000, 7000, 15, fix)[0][2][0], Math.SQRT1_2, 1e-6, 'giro extra (focos)');
});

let parts;
await test('mallas por material, con la escala dentro y sin la pose del objeto', () => {
  const root = new THREE.Group();
  root.position.set(5, 0, 0); root.rotation.y = 1; root.scale.set(3, 3, 3);   // la pose del objeto no entra
  const red = new THREE.MeshStandardMaterial({ color: 0xff0000 }), blue = new THREE.MeshBasicMaterial({ color: 0x0000ff });
  const g = new THREE.BoxGeometry(1, 2, 1);   // 6 grupos (caras): 3 rojas, 3 azules
  const mesh = new THREE.Mesh(g, [red, red, red, blue, blue, blue]);
  mesh.position.set(0, 1, 0);
  root.add(mesh);
  const cone = new THREE.Mesh(new THREE.ConeGeometry(), new THREE.MeshBasicMaterial({ blending: THREE.AdditiveBlending }));
  root.add(cone);                                                               // conos de luz: fuera
  const warns = [];
  parts = meshParts(root, [2, 2, 2], warns, 'caja');
  assert.equal(parts.length, 2);
  const f32 = s => new Float32Array(Uint8Array.from(Buffer.from(s, 'base64')).buffer);
  const u32 = s => new Uint32Array(Uint8Array.from(Buffer.from(s, 'base64')).buffer);
  for (const P of parts) {
    const pos = f32(P.pos), tris = u32(P.tris);
    assert.equal(tris.length, 18, '3 caras x 2 triangulos');
    assert.equal(P.verts, pos.length / 3);
    assert.ok(Math.max(...tris) < P.verts);
    let ymin = 1e9, ymax = -1e9, xmax = 0;
    for (let i = 0; i < pos.length; i += 3) { ymin = Math.min(ymin, pos[i + 1]); ymax = Math.max(ymax, pos[i + 1]); xmax = Math.max(xmax, Math.abs(pos[i])); }
    near(ymin, 0, 1e-5, 'base (escala 2)'); near(ymax, 4, 1e-5, 'alto (escala 2)'); near(xmax, 1, 1e-5, 'ancho');
    assert.equal(f32(P.uv).length, P.verts * 2); assert.equal(f32(P.color).length, P.verts * 4);
  }
  near(parts[0].diffuse[0], 1, 1e-6, 'rojo'); near(parts[1].diffuse[2], 1, 1e-6, 'azul');
  assert.equal(parts[0].image, null);
  assert.deepEqual(warns, []);
});

await test('importar OBJ y STL -> .glb que se vuelve a abrir', async () => {
  const obj = 'v 0 0 0\nv 100 0 0\nv 100 100 0\nv 0 100 0\nf 1 2 3\nf 1 3 4\n';   // 100 m: se propone escala
  const m = await importModel([new File([obj], 'cartel.obj')]);
  assert.equal(m.name, 'cartel');
  near(m.scale, 0.02, 1e-6, 'escala propuesta');
  const back = await new GLTFLoader().parseAsync(m.glb, '');
  const box = new THREE.Box3().setFromObject(back.scene);
  near(box.min.y, 0, 1e-4, 'base en el suelo'); near((box.min.x + box.max.x) / 2, 0, 1e-4, 'centrado');
  // STL binario: cabecera 80 + n + n * 50
  const tri = [[0, 0, 0], [1, 0, 0], [0, 1, 0]], b = Buffer.alloc(84 + 50);
  b.writeUInt32LE(1, 80);
  tri.flat().forEach((v, i) => b.writeFloatLE(v, 84 + 12 + i * 4));
  const s = await importModel([new File([b], 'pieza.stl')]);
  assert.equal(s.scale, 1);
  assert.match(s.info, /STL: 1 malla/);
  await assert.rejects(importModel([new File(['x'], 'nada.txt')]), /reconocido/);
});

if (process.argv[2]) writeFileSync(process.argv[2], JSON.stringify(parts));
console.log(`PROPS3D_TEST OK (${n})`);
