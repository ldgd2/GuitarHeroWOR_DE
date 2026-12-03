// Ficha de una toma de captura (pistas "Captura" de cada musico) y de la espera del juego (pista de bucles).
import { changed, emit, pushUndo, S } from '../../core/state.js';
import { K, mkStruct, qbkey } from '../../core/qb.js';
import { ROLE_ES, ROLES } from '../../core/roles.js';
import { CAP_CHANNELS, resmoothTake, takeChan, takeOf, takes } from '../../capture/capture.js';
import { takeToPoseLayer } from '../../capture/takebake.js';
import { copySelection, copyTakesTo, deleteSel, duplicateSelection, setT, setTakeEnd, setTakeStart, splitAtCursor } from '../../timeline/edit.js';
import { GAME_IDLE } from '../../viewport/band.js';
import { kfOpenPose } from '../../keyframes/kf.js';
import { seek } from '../playback.js';
import { toast } from '../overlay.js';
import { Card, edit, Field, Note, Num } from '../components/fields.jsx';
import { FxCurves } from '../camera/FxKeys.jsx';
import { Icon } from '../react.jsx';

// la toma vista como un "efecto" para el editor de curvas: un canal por parte, de 0 a 1
function curveDoc(kind, tk, role) {
  return {
    id: 'take' + kind + role + tk.id, t: tk.a + (tk.off || 0), dur: tk.b - tk.a,
    chans: CAP_CHANNELS[kind].map(([c, l]) => [c, l, 0, 1, 0.01]),
    get keys() { return tk.keys; }, set keys(v) { if (v) tk.keys = v; else delete tk.keys; },
    now: (ch, t) => takeChan(tk, ch, t - tk.a - (tk.off || 0)),
    base: ch => tk.w?.[ch] ?? 1,
  };
}

export function TakeItem({ sel }) {
  const tk = takeOf(sel.kind, sel.id, sel.role); if (!tk) return null;
  const body = sel.kind === 'body', st = tk.a + (tk.off || 0), dur = tk.b - tk.a;
  const n = takes(sel.kind, sel.role).find(x => x.id === tk.id);
  const convert = () => {
    pushUndo();
    const L = takeToPoseLayer(tk.id, 100, sel.role);
    if (typeof L === 'string') { toast(L, 'err'); return; }
    changed(); emit('timeline');
    toast(`Toma convertida en el retoque «${L.name}»: ${L.keys.length} claves`);
    S.sel = { type: 'pose', id: L.id }; emit('inspector'); kfOpenPose(L);
  };
  return (<div className="fade">
    <Card title={`${body ? 'Cuerpo' : 'Rostro y cabeza'} · ${ROLE_ES[sel.role] || ''} · toma ${tk.id}`} icon={body ? 'user' : 'face'}
      actions={<button className="small" onClick={() => seek(st)}><Icon n="play" s={12} />Ir</button>}>
      <Field label="Empieza (s)"><Num value={+(st / 1000).toFixed(3)} step={0.1} min={0} onCommit={edit(v => setT(sel, Math.round(v * 1000)))} /></Field>
      <Field label="Dura (s)" hint="Solo se puede acortar: mas alla no hay nada grabado">
        <Num value={+(dur / 1000).toFixed(3)} step={0.1} min={0.05} onCommit={edit(v => setTakeEnd(sel.kind, tk.id, v * 1000, sel.role))} /></Field>
      <Field label="Recortar inicio (s)" hint="Quita el principio de la toma; lo demas se queda donde estaba">
        <Num value={0} step={0.1} onCommit={edit(v => setTakeStart(sel.kind, tk.id, v * 1000, sel.role))} /></Field>
      <p className="muted small">{n ? `${n.i1 - n.i0 + 1} muestras grabadas` : 'Sin muestras en ese tramo'}{tk.off ? ` · movida ${(tk.off / 1000).toFixed(2)} s` : ''}</p>
      <div className="row">
        <button className="small" title="Ctrl+C. Pega con Ctrl+V en el cursor, en la pista de captura donde hagas clic (puede ser de otro musico)"
          onClick={() => { copySelection(); toast('Toma copiada: haz clic en la pista de un musico y Ctrl+V'); }}><Icon n="copy" s={12} />Copiar</button>
        <button className="small" title="Ctrl+D: copia la toma justo despues de si misma" onClick={duplicateSelection}><Icon n="duplicate" s={12} />Duplicar</button>
        <button className="small" title="Ctrl+B: parte la toma en dos en el cursor" disabled={S.t <= st || S.t >= st + dur}
          onClick={() => { const n = splitAtCursor(); if (n) toast('Toma dividida en el cursor'); }}><Icon n="split" s={12} />Dividir en el cursor</button>
        <button className="small" onClick={edit(() => { tk.mute = !tk.mute; })}><Icon n={tk.mute ? 'vol' : 'mute'} s={12} />{tk.mute ? 'Activar' : 'Silenciar'}</button>
      </div>
      <Field label="Copiar a" hint="Copia la toma al mismo instante en otro musico; la original se queda">
        <select value="" onChange={e => { const r = e.target.value; if (r && copyTakesTo(r)) toast(`Toma copiada a ${ROLE_ES[r]}`); }}>
          <option value="">Elegir musico...</option>
          {ROLES.filter(r => r !== sel.role).map(r => <option key={r} value={r}>{ROLE_ES[r]}</option>)}
        </select></Field>
      {tk.mute && (<Note kind="warn">Esta toma esta silenciada (no suena; si se convirtio en retoque de pose, el retoque es el que manda).
        <button className="small" onClick={edit(() => { tk.mute = false; })}>Volver a activarla</button></Note>)}
    </Card>
    <Card title="Intensidad por partes (con claves)" icon="keyframe">
      <FxCurves key={sel.kind + sel.role + tk.id} e={curveDoc(sel.kind, tk, sel.role)} />
      <Note>Cada canal es cuanto manda la captura en esa parte: 1 = todo lo grabado, 0 = nada
        ({body ? 'se ve la animacion de debajo' : 'cara en reposo'}). Pon claves para que entre o salga poco a poco.</Note>
    </Card>
    <div className="row">
      {body && !tk.mute && (<button className="primary" onClick={convert} title="Convierte la toma en un retoque de pose: claves por hueso cada 0.1 s, editables en el editor de animacion">
        <Icon n="bone" s={13} />Convertir en retoque con claves</button>)}
      <button onClick={() => { const n = resmoothTake(sel.kind, tk.id, sel.role, 1); toast(n ? `Toma suavizada (${n} muestras). Deshacer: Ctrl+Z` : 'Nada que suavizar'); }}
        title="Pasa otra vez el filtro (temblor fuera, movimientos rapidos intactos). Se puede repetir para mas suavidad">
        <Icon n="wave" s={13} />Suavizar otra vez</button>
      <button className="danger" onClick={deleteSel}>Borrar toma</button>
    </div>
    {body ? (<Note>Convertir en retoque guarda la diferencia con la animacion de debajo hueso a hueso; despues puedes mover cada
      clave, girar huesos o borrar tramos en el editor de animacion. La toma se silencia (se puede volver a activar).</Note>)
      : (<Note>El rostro se edita con las curvas de intensidad (boca, ojos, cejas, cabeza). Los huesos de la cara no son
        parte de los retoques de pose.</Note>)}
  </div>);
}

// Espera del juego: lo que hace un musico mientras la cancion no le manda ningun bucle
export function DefLoopItem({ sel }) {
  const gi = GAME_IDLE[sel.role]; if (!gi) return null;
  const make = () => {
    pushUndo();
    const P = S.proj, t = 0;
    P.events.push(mkStruct([['int', 'time', t], ['qbkey', 'scr', K.Band_PlayLoop], ['struct', 'params', mkStruct([
      ['qbkey', 'name', K[sel.role]], ['qbkey', 'male', qbkey(gi[0])], ['qbkey', 'female', qbkey(gi[1])]])]]));
    changed();
    S.sel = { type: 'event', i: P.events.length - 1 }; emit('inspector'); emit('timeline');
  };
  return (<div className="fade">
    <Card title={`Espera del juego · ${ROLE_ES[sel.role]}`} icon="user">
      <Field label="Hombre"><span className="mono">{gi[0]}</span></Field>
      <Field label="Mujer"><span className="mono">{gi[1]}</span></Field>
      <div className="row"><button className="primary" onClick={make}><Icon n="plus" s={13} />Cambiar la animacion de espera</button></div>
      <Note>Mientras la cancion no le da ningun bucle, el juego deja al musico en esta animacion. Al cambiarla se crea un bucle
        en el segundo 0 con la misma animacion: escribe ahi otra (hombre y mujer) y se exporta como un bucle normal.</Note>
    </Card>
  </div>);
}
