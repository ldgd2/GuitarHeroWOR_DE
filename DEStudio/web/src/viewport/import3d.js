// Importar archivos 3D de cualquier formato comun: se cargan con los lectores de three.js y se guardan como .glb
// (el formato con el que el editor guarda y vuelve a abrir los modelos). Se pueden elegir varios archivos a la vez:
// el modelo y sus texturas / .mtl / .bin (se buscan por nombre de archivo, sin carpetas).
// El modelo queda con su base en el suelo (centro abajo = origen del objeto) y, si sus unidades no parecen metros
// (FBX en centimetros, etc.), se propone una escala.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { FBXLoader } from 'three/addons/loaders/FBXLoader.js';
import { OBJLoader } from 'three/addons/loaders/OBJLoader.js';
import { MTLLoader } from 'three/addons/loaders/MTLLoader.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { PLYLoader } from 'three/addons/loaders/PLYLoader.js';
import { ColladaLoader } from 'three/addons/loaders/ColladaLoader.js';
import { ThreeMFLoader } from 'three/addons/loaders/3MFLoader.js';
import { TDSLoader } from 'three/addons/loaders/TDSLoader.js';
import { VRMLLoader } from 'three/addons/loaders/VRMLLoader.js';
import { USDZLoader } from 'three/addons/loaders/USDZLoader.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';

// en orden de preferencia para elegir el archivo principal
export const IMPORT_FORMATS = [
  ['glb', 'glTF binario'], ['gltf', 'glTF'], ['fbx', 'FBX'], ['obj', 'Wavefront OBJ'], ['dae', 'Collada'],
  ['3ds', '3D Studio'], ['3mf', '3MF'], ['stl', 'STL'], ['ply', 'PLY'], ['wrl', 'VRML'], ['usdz', 'USDZ'],
];
export const IMPORT_ACCEPT = [...IMPORT_FORMATS.map(([e]) => '.' + e), '.mtl', '.bin', '.png', '.jpg', '.jpeg', '.tga', '.bmp', '.webp'].join(',');
const ext = n => n.toLowerCase().split('.').pop();
const base = u => decodeURIComponent(String(u).split(/[?#]/)[0]).split(/[\\/]/).pop().toLowerCase();

function solid(geo) {
  const m = new THREE.MeshStandardMaterial({ color: 0xcccccc, roughness: 0.7, vertexColors: !!geo.attributes.color });
  if (!geo.attributes.normal) geo.computeVertexNormals();
  return new THREE.Mesh(geo, m);
}

// carga y devuelve {object, kind}; files: File[] (el principal y sus anexos)
async function load(files) {
  const main = IMPORT_FORMATS.map(([e]) => files.find(f => ext(f.name) === e)).find(Boolean);
  if (!main) throw new Error('No hay ningun archivo 3D reconocido (' + IMPORT_FORMATS.map(([e]) => e).join(', ') + ').');
  const urls = new Map(files.map(f => [f.name.toLowerCase(), URL.createObjectURL(f)]));
  const manager = new THREE.LoadingManager();
  let pending = 0, done;
  const allLoaded = new Promise(r => { done = r; });
  manager.onStart = () => { pending++; };
  manager.onLoad = () => done();
  manager.onError = u => console.warn('[import3d] no se encontro', u);
  manager.setURLModifier(u => (u.startsWith('blob:') || u.startsWith('data:') ? u : urls.get(base(u)) || u));
  const k = ext(main.name), buf = await main.arrayBuffer(), txt = () => new TextDecoder().decode(buf);
  let object;
  try {
    switch (k) {
      case 'glb': case 'gltf': object = (await new GLTFLoader(manager).parseAsync(k === 'glb' ? buf : txt(), '')).scene; break;
      case 'fbx': object = new FBXLoader(manager).parse(buf, ''); break;
      case 'obj': {
        const L = new OBJLoader(manager), mtl = files.find(f => ext(f.name) === 'mtl');
        if (mtl) { const M = new MTLLoader(manager).parse(await mtl.text(), ''); M.preload(); L.setMaterials(M); }
        object = L.parse(txt()); break;
      }
      case 'dae': object = new ColladaLoader(manager).parse(txt(), '').scene; break;
      case '3ds': object = new TDSLoader(manager).parse(buf, ''); break;
      case '3mf': object = new ThreeMFLoader(manager).parse(buf); break;
      case 'stl': object = solid(new STLLoader(manager).parse(buf)); break;
      case 'ply': object = solid(new PLYLoader(manager).parse(buf)); break;
      case 'wrl': object = new VRMLLoader(manager).parse(txt(), ''); break;
      case 'usdz': object = new USDZLoader(manager).parse(buf); break;
    }
  } catch (e) { throw new Error(`No se pudo leer ${main.name}: ${e.message || e}`); }
  // texturas que se cargan aparte: se esperan (como mucho 20 s)
  if (pending) await Promise.race([allLoaded, new Promise(r => setTimeout(r, 20000))]);
  setTimeout(() => urls.forEach(u => URL.revokeObjectURL(u)), 30000);
  return { object, kind: k, main };
}

// {glb: ArrayBuffer, name, scale, info}
export async function importModel(fileList) {
  const files = [...fileList];
  const { object, kind, main } = await load(files);
  let tris = 0, meshes = 0;
  object.traverse(m => {
    if (m.isMesh && m.geometry) { meshes++; const g = m.geometry; tris += (g.index ? g.index.count : g.attributes.position.count) / 3; }
    if (m.isSkinnedMesh) m.frustumCulled = false;
  });
  if (!meshes) throw new Error(`${main.name} no tiene ninguna malla.`);
  // base en el suelo y centrada
  const root = new THREE.Group(); root.add(object);
  object.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(object), c = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3());
  object.position.sub(new THREE.Vector3(c.x, box.min.y, c.z));
  const big = Math.max(size.x, size.y, size.z) || 1;
  // unidades: lo que mida mas de 40 m o menos de 5 cm se deja de 2 m (se puede cambiar con la escala)
  const scale = big > 40 || big < 0.05 ? +(2 / big).toPrecision(3) : 1;
  const glb = await new GLTFExporter().parseAsync(root, { binary: true, onlyVisible: true, maxTextureSize: 2048 });
  return { glb, name: main.name.replace(/\.[^.]+$/, ''), scale,
    info: `${IMPORT_FORMATS.find(([e]) => e === kind)[1]}: ${meshes} malla(s), ${Math.round(tris).toLocaleString('es')} triangulos, ${size.x.toFixed(2)} x ${size.y.toFixed(2)} x ${size.z.toFixed(2)}` + (scale !== 1 ? ` (escala ${scale})` : '') };
}
