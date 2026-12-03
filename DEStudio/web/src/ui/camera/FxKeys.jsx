// Claves de los efectos: editor de curvas con nodos (un canal cada vez: intensidad o un ajuste) y mezclador de los
// filtros que suenan en el cursor. Datos y cuentas en camera/fxkeys.js.
import { changed, emit, fmt, pushUndo, S } from '../../core/state.js';
import { EFFECTS } from '../../camera/presets.js';
import { baseValue, chanSpec, crossfade, dropChanKey, FX_EASES, fxAt, fxChannels, setChanKey, trackValue } from '../../camera/fxkeys.js';
import { ownTrack, trackActive } from '../../timeline/layout.js';
import { seek } from '../playback.js';
import { Card, Note, Select } from '../components/fields.jsx';
import { Icon, useEffect, useRef, useState } from '../react.jsx';
import { FxGlyph } from './FxPanel.jsx';

const H = 120, PAD = 8;

// valor de un canal en t: con claves, el de la curva; sin ellas, el fijo
export const chanNow = (e, ch, t = S.t) => (e.now ? e.now(ch, t) : ch === 'amount' ? fxAt(e, t).amount : fxAt(e, t).params[ch]);
// escribir un valor desde un deslizador: con claves en ese canal, en la clave del cursor
export function writeChan(e, ch, v) {
  if (e.keys?.[ch]?.length) setChanKey(e, ch, S.t - e.t, v);
  else if (ch === 'amount') { e.amount = v; delete e.baseAmount; }
  else (e.params ||= {})[ch] = v;
}

export function FxCurves({ e }) {
  const chans = fxChannels(e);
  const [ch, setCh] = useState(S.fxChan && chanSpec(e, S.fxChan) ? S.fxChan : 'amount');
  const [sel, setSel] = useState(-1);
  const [, tick] = useState(0);
  const box = useRef(), drag = useRef(null);
  const [w, setW] = useState(300);
  useEffect(() => {
    const ro = new ResizeObserver(() => setW(Math.max(120, box.current?.clientWidth || 300)));
    if (box.current) ro.observe(box.current);
    return () => ro.disconnect();
  }, []);
  const spec = chanSpec(e, ch) || chans[0], [, label, lo, hi, step] = spec;
  const K = e.keys?.[ch] || [];
  const X = t => PAD + (t / Math.max(1, e.dur)) * (w - 2 * PAD), T = x => ((x - PAD) / (w - 2 * PAD)) * e.dur;
  const Y = v => PAD + (1 - (v - lo) / Math.max(1e-6, hi - lo)) * (H - 2 * PAD), Vv = y => lo + (1 - (y - PAD) / (H - 2 * PAD)) * (hi - lo);
  const snapV = v => Math.min(hi, Math.max(lo, Math.round(v / step) * step));
  const pick = c => { S.fxChan = c; setCh(c); setSel(-1); };
  const local = ev => { const r = box.current.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; };

  // curva: muestras de la pista (o la linea del valor fijo)
  const n = 80, pts = [];
  for (let i = 0; i <= n; i++) {
    const t = (e.dur * i) / n, v = K.length ? trackValue(K, t) : baseValue(e, ch);
    pts.push(`${X(t).toFixed(1)},${Y(v).toFixed(1)}`);
  }
  const down = ev => {
    if (ev.button !== 0) return;
    pushUndo();
    const [x, y] = local(ev);
    const hit = K.findIndex(k => Math.hypot(X(k.t) - x, Y(k.v) - y) < 8);
    let i = hit;
    if (i < 0) {   // nodo nuevo donde se hace clic
      const k = setChanKey(e, ch, T(x), snapV(Vv(y)));
      i = e.keys[ch].indexOf(k);
    }
    setSel(i);
    drag.current = { i };
    box.current.setPointerCapture(ev.pointerId);
    tick(x => x + 1);
  };
  const move = ev => {
    const d = drag.current; if (!d) return;
    const L = e.keys?.[ch]; if (!L?.[d.i]) return;
    const [x, y] = local(ev);
    const lo_t = d.i > 0 ? L[d.i - 1].t + 17 : 0, hi_t = d.i < L.length - 1 ? L[d.i + 1].t - 17 : e.dur;
    L[d.i].t = Math.round(Math.min(hi_t, Math.max(lo_t, T(x))));
    L[d.i].v = +snapV(Vv(y)).toFixed(4);
    tick(x => x + 1);
  };
  const up = () => { if (drag.current) { drag.current = null; changed(); } };
  const k = K[sel];
  return (<div className="fxCurves">
    <div className="chips">{chans.map(([c, l]) => (<button key={c} className={'chip' + (c === ch ? ' on' : '')} onClick={() => pick(c)}>
      {l}{e.keys?.[c]?.length ? <Icon n="keyframe" s={10} /> : null}</button>))}</div>
    <div ref={box} className="curveBox" onPointerDown={down} onPointerMove={move} onPointerUp={up} onDoubleClick={ev => {
      const [x, y] = local(ev);
      const i = K.findIndex(q => Math.hypot(X(q.t) - x, Y(q.v) - y) < 8);
      if (i >= 0) { pushUndo(); dropChanKey(e, ch, i); setSel(-1); changed(); }
    }}>
      <svg width={w} height={H}>
        <line className="mid" x1={PAD} x2={w - PAD} y1={Y((lo + hi) / 2)} y2={Y((lo + hi) / 2)} />
        <polyline className={K.length ? 'curve' : 'flat'} points={pts.join(' ')} />
        {S.t >= e.t && S.t <= e.t + e.dur && (<line className="head" x1={X(S.t - e.t)} x2={X(S.t - e.t)} y1={0} y2={H} />)}
        {K.map((q, i) => (<rect key={i} className={'node' + (i === sel ? ' on' : '')} x={X(q.t) - 5} y={Y(q.v) - 5} width={10} height={10}
          transform={`rotate(45 ${X(q.t)} ${Y(q.v)})`} />))}
      </svg>
    </div>
    <div className="row small">
      <span className="muted">{label}: {lo}–{hi}</span><span className="sep" />
      <button onClick={() => { pushUndo(); const i = e.keys?.[ch]?.indexOf(setChanKey(e, ch, S.t - e.t, chanNow(e, ch))); setSel(i ?? -1); changed(); }}
        title="Guarda el valor de ahora en el cursor"><Icon n="keyframe" s={12} />Clave en el cursor</button>
      {K.length > 0 && (<button onClick={() => { pushUndo(); delete e.keys[ch]; if (!Object.keys(e.keys).length) delete e.keys; setSel(-1); changed(); }}>Quitar claves</button>)}
    </div>
    {k && (<div className="row small">
      <span className="mono" onClick={() => seek(e.t + k.t)} title="Ir a la clave">{fmt(e.t + k.t).slice(0, -4)}</span>
      <input type="number" step={step} value={k.v} onChange={ev => { pushUndo(); k.v = +ev.target.value; changed(); }} />
      {sel < K.length - 1 && (<Select value={k.ease || 'smooth'} options={FX_EASES} onChange={v => { pushUndo(); k.ease = v; changed(); }} />)}
      <button className="icon" title="Borrar el nodo" onClick={() => { pushUndo(); dropChanKey(e, ch, sel); setSel(-1); changed(); }}><Icon n="trash" s={12} /></button>
    </div>)}
    <p className="muted small">Clic en la curva: nodo nuevo. Arrastra un nodo para cambiar cuando y cuanto; doble clic lo borra.
      Con nodos en un canal, sus deslizadores escriben en el nodo del cursor.</p>
  </div>);
}

// Mezclador: todos los filtros que suenan en el cursor, cada uno con su intensidad; dos marcados = fundido cruzado
export function FxMixer() {
  const [pick, setPick] = useState([]);
  if (!S.proj) return null;
  const now = (S.proj.effects || []).filter(e => S.t >= e.t && S.t < e.t + e.dur && e.type !== 'split' && trackActive(ownTrack(e, 'fx')));
  const chosen = now.filter(e => pick.includes(e.id));
  const toggle = id => setPick(pick.includes(id) ? pick.filter(x => x !== id) : [...pick, id].slice(-2));
  return (<Card title={`Mezclador (${now.length} en el cursor)`} icon="sliders">
    {now.length ? (<ul className="list mixer">{now.map(e => {
      const v = chanNow(e, 'amount'), keyed = e.keys?.amount?.length;
      return (<li key={e.id} className={S.sel?.type === 'fx' && S.sel.id === e.id ? 'on' : ''}>
        <input type="checkbox" checked={pick.includes(e.id)} onChange={() => toggle(e.id)} title="Marca dos para el fundido cruzado" />
        <b><FxGlyph k={e.type} s={16} /></b>
        <span onClick={() => { S.sel = { type: 'fx', id: e.id }; emit('inspector'); emit('timeline'); }}>{EFFECTS[e.type]?.label || e.type}</span>
        <input type="range" min={0} max={1} step={0.01} value={v} onPointerDown={() => pushUndo()}
          onInput={ev => { writeChan(e, 'amount', +ev.target.value); changed(); }} />
        <output className="mono">{Math.round(v * 100)}%</output>
        <button className={'icon' + (keyed ? ' on' : '')} title="Clave de intensidad en el cursor"
          onClick={() => { pushUndo(); setChanKey(e, 'amount', S.t - e.t, v); changed(); }}><Icon n="keyframe" s={12} /></button>
      </li>);
    })}</ul>) : (<p className="muted small">No hay filtros en el cursor. Anade varios que se solapen (B/N, aberracion, sepia...) y se mezclan.</p>)}
    {now.length > 1 && (<div className="row"><button disabled={chosen.length !== 2} onClick={() => { pushUndo(); if (crossfade(chosen[0], chosen[1])) changed(); }}
      title="El primero baja a 0 mientras el segundo sube, en el tramo en que se solapan"><Icon n="fade" s={14} />
      {chosen.length === 2 ? 'Fundido cruzado entre los dos' : 'Marca dos para un fundido cruzado'}</button></div>)}
    <Note>Los filtros que suenan a la vez se suman (cada uno con su intensidad). Con claves, la intensidad cambia con el tiempo
      igual en el juego: re-wor interpola las mismas curvas.</Note>
  </Card>);
}
