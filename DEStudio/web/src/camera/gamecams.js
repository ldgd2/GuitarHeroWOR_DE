// Camaras del juego -> tomas editables. Un corte de las pistas del juego (autocut o momento) se convierte en una toma
// del editor con claves (preset 'keys') que reproduce exactamente lo que se veia: la camara del escenario o la del
// clip, con su movimiento, su lente y el seguimiento de la camara en mano. Desde ahi se edita en el editor de claves
// como cualquier toma (mover, girar, cambiar el FOV, curvas...). El corte original se queda debajo: las tomas mandan.
import { changed, emit, pushUndo, S } from '../core/state.js';
import { toast } from '../ui/overlay.js';
import { newShot, shots } from './shots.js';
import { sampleGameCam } from '../viewport/program.js';
import { poseBandAt } from '../viewport/band.js';
import { firstTrack } from '../timeline/layout.js';
import { cutName } from '../core/cutnames.js';
import { kfOpen } from '../keyframes/kf.js';

const sleep = ms => new Promise(r => setTimeout(r, ms));

// sels: [{type:'cam', track:'auto'|'moment', i}] -> tomas nuevas (una por corte). open: abrir la primera en el editor.
export async function editGameCuts(sels, { open = true, step = 100 } = {}) {
  const P = S.proj; if (!P) return [];
  const cuts = sels.filter(s => s?.type === 'cam').map(s => ({ s, c: P.cameras[s.track]?.[s.i] })).filter(x => x.c && x.c[1] > 0);
  if (!cuts.length) return [];
  pushUndo();
  const made = [];
  for (const { s, c } of cuts) {
    let keys = null;
    for (let k = 0; k < 40 && !keys; k++) {          // la camara de un clip puede estar descargandose
      keys = sampleGameCam(c[0], c[1], step, poseBandAt);
      if (!keys) await sleep(250);
    }
    if (!keys?.length) { toast(`No se pudo leer la camara del corte en ${(c[0] / 1000).toFixed(1)} s`, 'err'); continue; }
    const sh = newShot(c[0], 'vocalist', 'keys');
    Object.assign(sh, { dur: c[1], preset: 'keys', keys, interp: 'linear', fps: 30, track: firstTrack('shots')?.id,
      from: { track: s.track, cut: c[2], name: cutName(c[2]) } });
    shots().push(sh);
    made.push(sh);
  }
  if (made.length) {
    changed(); emit('timeline');
    toast(made.length === 1 ? `Camara del juego convertida en la toma ${made[0].id}: ahora es editable con claves`
      : `${made.length} camaras del juego convertidas en tomas editables`);
    if (open) { S.sel = { type: 'shot', id: made[0].id }; emit('inspector'); kfOpen(made[0]); }
  }
  return made;
}
