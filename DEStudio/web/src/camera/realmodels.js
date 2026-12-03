// Objetos de malla en modo "real" (propanim.inGameReal): su geometria se manda al compilar y el servidor la convierte
// en modelos de WoR (.mdl/.tex con tools/wtde2wor/wor_model.py) que van en el pak de la cancion; re-wor los crea y
// los quita a su tiempo y los mueve con su animacion (song_extras.py, origen "s" -> <cancion>.studio.edfx).
// Por cada material: pos/normal (f32 x3, espacio propio del objeto con su escala ya aplicada), color (f32 x4),
// uv (f32 x2, convenio de Blender: v hacia arriba), tris (u32 x3), imagen PNG (base64) y color difuso.
// Coordenadas: el mundo del editor es el de WoR (sin conversion).
import { propObject } from '../viewport/props.js';
import { inGameReal, propPose, propStart, sampleMotion } from '../viewport/propanim.js';
import { meshParts } from './meshparts.js';

// trabajos de modelos reales para el servidor; dur/t en ms de la cancion
export function realModelJobs(proj, props, warns) {
  const out = [];
  for (const p of props) {
    if (!inGameReal(p)) continue;
    const o = propObject(p.id);
    if (!o) { warns.push(`${p.name}: no esta cargado en la vista; no se exporta`); continue; }
    const t = propStart(p), dur = p.t == null ? (proj.length || 600000) : (p.dur ?? 8000);
    const P0 = propPose(p, t);
    // la escala no se puede animar en el juego: va dentro de la malla (la del inicio)
    if (p.keys?.some(k => k.scale.some((s, i) => Math.abs(s - p.keys[0].scale[i]) > 1e-3)))
      warns.push(`${p.name}: el cambio de escala no se anima en el juego (se usa la escala del inicio)`);
    const parts = meshParts(o, P0.scale.toArray(), warns, p.name, p.shade === 0 ? null : { q: P0.q, amount: p.shade ?? 1 });
    if (!parts.length) { warns.push(`${p.name}: sin geometria (el modelo aun no ha cargado)`); continue; }
    out.push({ id: p.id, name: p.name, t, dur, pos: P0.pos.toArray(), quat: [P0.q.x, P0.q.y, P0.q.z, P0.q.w],
      keys: sampleMotion(p, t, t + dur).map(([ms, pp, q]) => [ms / 1000, ...pp, ...q]), parts });
  }
  return out;
}
