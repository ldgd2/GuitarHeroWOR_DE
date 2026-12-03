// Pestana "Objetos 3D": anadir, importar (cualquier formato 3D comun), animar con claves y colocar camaras.
import * as THREE from 'three';
import { api, emit, fmt, S } from '../../core/state.js';
import { EASES_PROP, fitDur, inGameMode, isAnimated, MESH_KINDS, propPose, propStart, setKey, syncRest } from '../../viewport/propanim.js';
import { IMPORT_ACCEPT, IMPORT_FORMATS, importModel } from '../../viewport/import3d.js';
import { cameraFromView, CUT_TRANSITIONS, cutTo, viewPose } from '../../camera/direction.js';
import { seek } from '../playback.js';
import { addProp, NATIVE_PROPS, PROP_KINDS, setGizmoMode } from '../../viewport/props.js';
import { GAME_MODELS, HOUSINGS, PFX_ALL, PFX_FAV } from '../../camera/native_catalog.js';
import { deleteSel } from '../../timeline/edit.js';
import { Icon, useRef, useState } from '../react.jsx';
import { Card, Check, edit, Field, Note, Num, Select, Slider, Text } from '../components/fields.jsx';
import { toast } from '../overlay.js';

const ICON = { box: 'box', sphere: 'sphere', cylinder: 'cylinder', plane: 'plane', screen: 'screen', text: 'text', spot: 'spotlight', pyro: 'fire', glb: 'package', particles: 'particles', gamemodel: 'model', camera: 'cam' };
const favIds = new Set(PFX_FAV.map(x => x.id));
const Vec = ({ label, v, onCommit, step = 0.1 }) => (<Field label={label}><div className="vec">
  {[0, 1, 2].map(i => (<Num key={i} value={v[i]} step={step} onCommit={x => { const n = [...v]; n[i] = x; onCommit(n); }} />))}</div></Field>);

const R2D = THREE.MathUtils.radToDeg;
// pose que se ve en el cursor (con animacion, la interpolada)
function poseNow(p) {
  const P = propPose(p, S.t), e = new THREE.Euler().setFromQuaternion(P.q, 'XYZ');
  return { pos: P.pos.toArray().map(v => +v.toFixed(3)), rot: [e.x, e.y, e.z].map(v => +R2D(v).toFixed(1)), scale: P.scale.toArray().map(v => +v.toFixed(3)) };
}
// pose escrita en el panel: sin animacion cambia el objeto; con animacion, la clave del cursor (la crea si no hay)
const poseEdit = (p, field) => edit(v => {
  if (!p.keys?.length) { p[field] = v; return; }
  const cur = poseNow(p);
  cur[field] = v;
  setKey(p, S.t - propStart(p), cur.pos, cur.rot, cur.scale); fitDur(p); syncRest(p);
});

// Animacion por claves: cada clave guarda posicion, giro y escala en un instante; entre claves se interpola
function AnimSection({ p }) {
  const keys = p.keys || [], t0 = propStart(p), rt = S.t - t0;
  const addKey = edit(() => { const P = poseNow(p); setKey(p, rt, P.pos, P.rot, P.scale); fitDur(p); syncRest(p); });
  const moves = inGameMode(p) === 'real' || ['spot', 'gamemodel', 'camera'].includes(p.kind);
  return (<div className="animBox">
    <h4 className="withIco"><Icon n="keyframe" s={14} />Animacion {keys.length > 0 && (<span className="muted small">{keys.length} clave(s)</span>)}</h4>
    <div className="row">
      <button className="primary" onClick={addKey} title="Guarda la pose actual en el instante del cursor"><Icon n="keyframe" s={12} />Clave en el cursor</button>
      {keys.length > 0 && (<button onClick={edit(() => { syncRest(p); delete p.keys; })} title="Quita las claves (el objeto se queda en la pose de la primera)">Quitar animacion</button>)}
    </div>
    {keys.length > 0 && (<ul className="list keys">{keys.map((k, i) => (<li key={i} className={Math.abs(k.t - rt) < 17 ? 'on' : ''}>
      <span className="mono" onClick={() => seek(t0 + k.t)} title="Ir a la clave">{fmt(t0 + k.t).slice(0, -4)}</span>
      {i < keys.length - 1 ? (<select value={k.ease || 'smooth'} onChange={edit(e => { k.ease = e.target.value; })} title="Como llega a la siguiente clave">
        {EASES_PROP.map(([v, l]) => (<option key={v} value={v}>{l}</option>))}</select>) : (<span className="muted small">ultima</span>)}
      <button className="icon" title="Borrar la clave" onClick={edit(() => { p.keys.splice(i, 1); if (!p.keys.length) delete p.keys; else syncRest(p); })}><Icon n="trash" s={12} /></button>
    </li>))}</ul>)}
    <p className="muted small">{keys.length
      ? 'Con animacion, mover el objeto (flechas o valores) crea o corrige la clave del cursor.'
      : 'Pon el cursor, coloca el objeto y pulsa "Clave en el cursor"; repite en otro instante y el objeto ira de una pose a otra.'}
      {isAnimated(p) && !moves && p.kind !== 'particles' && ' En el juego este objeto no se mueve (se dibuja encima, quieto en su primera pose): ponlo en "Modelo real" para que se mueva.'}
      {isAnimated(p) && p.kind === 'particles' && ' Las particulas del juego no se pueden mover: salen en su primera posicion.'}</p>
  </div>);
}

// Camara colocada: lente, hacerla principal y traerla a la vista del editor
function CameraSection({ p }) {
  const [trans, setTrans] = useState(S.camTrans || 'none');
  const toView = edit(() => {
    const V = viewPose();
    if (p.keys?.length) { setKey(p, S.t - propStart(p), V.pos, V.rot, poseNow(p).scale); fitDur(p); syncRest(p); } else { p.pos = V.pos; p.rot = V.rot; }
    p.fov = V.fov;
  });
  return (<div className="animBox">
    <Slider label="Lente (FOV horizontal)" value={p.fov ?? 60} min={10} max={120} step={1} unit="°" digits={0} onChange={v => { p.fov = v; }}
      hint="Pequeno = teleobjetivo; grande = gran angular" />
    <Field label="Transicion"><Select value={trans} options={CUT_TRANSITIONS} onChange={v => { S.camTrans = v; setTrans(v); }} /></Field>
    <div className="row">
      <button className="primary" onClick={() => cutTo(p, S.t, trans)} title="Desde el cursor, la imagen es la de esta camara (hasta el siguiente corte)">
        <Icon n="cam" s={12} />Principal desde el cursor</button>
      <button onClick={toView} title="Pone la camara donde esta ahora la vista del editor (con animacion: en la clave del cursor)"><Icon n="view" s={12} />Traer a la vista</button>
    </div>
  </div>);
}

function PropEditor({ p }) {
  const [mode, setMode] = useState('translate');
  const m = k => { setMode(k); setGizmoMode(k); };
  const shown = poseNow(p);
  return (<div className="fade">
    <h3 className="withIco"><Icon n={ICON[p.kind]} s={18} />{p.name}</h3>
    <div className="seg">{[['translate', 'Mover'], ['rotate', 'Girar'], ['scale', 'Escalar']].map(([k, l]) =>
      (<button key={k} className={mode === k ? 'on' : ''} onClick={() => m(k)}>{l}</button>))}</div>
    <p className="muted small">Arrastra las flechas del objeto en la vista 3D, o escribe los valores.</p>
    <Field label="Nombre"><Text value={p.name} onCommit={edit(v => { p.name = v; })} /></Field>
    {NATIVE_PROPS.has(p.kind) && (<p className="okc small">Nativo: lo crea el propio motor del juego.</p>)}
    {p.kind === 'text' && (<Field label="Texto"><Text value={p.text} onCommit={edit(v => { p.text = v; })} /></Field>)}
    {p.kind === 'particles' && (<Field label="Efecto"><select value={p.pfx} onChange={edit(e => { p.pfx = e.target.value; })}>
      <optgroup label="Destacados">{PFX_FAV.map(x => (<option key={x.id} value={x.id}>{x.label}</option>))}</optgroup>
      <optgroup label="Todos los del juego">{PFX_ALL.filter(x => !favIds.has(x)).map(x => (<option key={x} value={x}>{x.replace(/^gp_(fx_)?/, '')}</option>))}</optgroup>
    </select></Field>)}
    {p.kind === 'spot' && (<>
      <Field label="Tipo de foco"><select value={p.housing ?? 0} onChange={edit(e => { p.housing = +e.target.value; })}>
        {HOUSINGS.map((l, i) => (<option key={i} value={i}>{l}</option>))}</select></Field>
      <Field label="Alcance (m)"><Num value={p.range ?? 8} step={0.5} onCommit={edit(v => { p.range = v; })} /></Field>
      <Field label="Apertura del haz (m)"><Num value={p.radius ?? 1.2} step={0.1} onCommit={edit(v => { p.radius = v; })} /></Field>
    </>)}
    {p.kind === 'gamemodel' && (<>
      <Field label="Modelo"><select value={GAME_MODELS.some(m => m.path === p.model) ? p.model : ''} onChange={edit(e => { if (e.target.value) p.model = e.target.value; })}>
        <option value="">(ruta propia)</option>{GAME_MODELS.map(m => (<option key={m.path} value={m.path}>{m.label}</option>))}</select></Field>
      <Field label="Ruta"><Text value={p.model || ''} onCommit={edit(v => { p.model = v; })} /></Field>
      <p className="muted small">Ruta dentro de data/models. Para un modelo de un escenario escribe <span className="mono">zona:ruta</span>
        (p. ej. <span className="mono">z_barbarian:Venues/Barbarian/Skin_Flesh_Pieces.skin</span>): solo aparece si ese escenario esta cargado.</p>
    </>)}
    {MESH_KINDS.has(p.kind) && (<Field label="En el juego"><Select value={inGameMode(p)}
      options={[['real', 'Modelo real del motor (se mueve)'], ['overlay', 'Dibujado encima (quieto)']]} onChange={edit(v => { p.ingame = v; })} /></Field>)}
    {inGameMode(p) === 'real' && (<Slider label="Luz horneada" value={p.shade ?? 1} min={0} max={1} step={0.05} onChange={v => { p.shade = v; }}
      hint="El modelo del juego no recibe luz: se pinta el sombreado en sus colores (0 = plano, como sin luz)" />)}
    {p.kind === 'camera' && (<CameraSection p={p} />)}
    {p.kind !== 'glb' && (<Field label="Color"><input type="color" value={p.color} onChange={edit(e => { p.color = e.target.value; })} /></Field>)}
    <Vec label="Posicion (m)" v={shown.pos} onCommit={poseEdit(p, 'pos')} />
    <Vec label="Giro (grados)" v={shown.rot} step={5} onCommit={poseEdit(p, 'rot')} />
    {p.kind !== 'camera' && (<Vec label="Escala" v={shown.scale} onCommit={poseEdit(p, 'scale')} />)}
    <AnimSection p={p} />
    <Check checked={p.visible !== false} onChange={edit(v => { p.visible = v; })}>Visible</Check>
    <div className="row"><button onClick={() => addProp(p.kind, { ...JSON.parse(JSON.stringify(p)), id: undefined, name: p.name + ' (copia)', pos: [p.pos[0] + 1, p.pos[1], p.pos[2]] })}>Duplicar</button>
      <span className="sep"></span><button className="danger" onClick={deleteSel}>Borrar</button></div>
  </div>);
}

export function PropsPanel() {
  const file = useRef();
  if (!S.proj) return (<div className="empty"><p>Abre una cancion para anadir objetos.</p></div>);
  const list = S.proj.props || [];
  const sel = S.sel?.type === 'prop' ? list.find(p => p.id === S.sel.id) : null;
  // cualquier formato 3D comun (con sus texturas si se eligen a la vez): se convierte a .glb y se guarda
  const upload = async files => {
    if (!files?.length) return;
    try {
      toast('Importando el modelo...');
      const m = await importModel(files);
      const name = m.name.replace(/[^A-Za-z0-9_.-]/g, '_') + '.glb';
      const r = await api('/api/props/upload?name=' + encodeURIComponent(name), { method: 'POST', body: m.glb });
      const p = addProp('glb', { url: r.url, name: m.name, scale: [m.scale, m.scale, m.scale] });
      if (p) { p.pos = [p.pos[0], 0, p.pos[2]]; emit('inspector'); }
      toast(m.info, 'ok', 6000);
    } catch (e) { toast(e.message, 'err', 8000); }
  };
  return (<div className="fade">
    {sel && (<Card><PropEditor key={sel.id} p={sel} /></Card>)}
    <Card title="Anadir objeto">
      <div className="presetGrid">{Object.entries(PROP_KINDS).map(([k, l]) => (<button key={k} className="preset"
        onClick={() => (k === 'glb' ? file.current.click() : k === 'camera' ? cameraFromView() : addProp(k))}><b><Icon n={ICON[k]} s={20} /></b><span>{l}</span></button>))}</div>
      <input ref={file} type="file" accept={IMPORT_ACCEPT} multiple hidden onChange={e => { const f = [...e.target.files]; e.target.value = ''; upload(f); }} />
      <p className="muted small">Modelo 3D: {IMPORT_FORMATS.map(([e]) => e.toUpperCase()).join(', ')}. Elige a la vez el modelo y sus texturas
        (o su .mtl / .bin) si van en archivos aparte.</p>
      <Note><b>Nativos</b> (los crea el motor del juego): foco de luz con haz volumetrico, columna de fuego, particulas del juego
        (292: chispas, fuego, humo, confeti, fuegos artificiales, electricidad...) y modelos del juego. Los modelos 3D importados van
        como <b>modelo real</b>: se convierten al formato de WoR al compilar, entran en el escenario y se mueven con su animacion.
        Cajas, esferas y paneles tambien van como modelo real (o dibujados encima, si lo eliges); los textos se dibujan encima.
        Las <b>camaras</b> no salen en la imagen: sirven para elegir desde donde se ve (pestana Camaras).</Note>
    </Card>
    <Card title={`Objetos (${list.length})`}>
      {list.length ? (<ul className="list">{list.map(p => (<li key={p.id} className={sel?.id === p.id ? 'on' : ''}
          onClick={() => { S.sel = { type: 'prop', id: p.id }; emit('inspector'); }}>
          <b><Icon n={ICON[p.kind]} s={16} /></b><span>{p.name}</span>{p.visible === false && (<span className="muted">oculto</span>)}</li>))}</ul>)
        : (<p className="muted small">Sin objetos todavia.</p>)}
    </Card>
  </div>);
}
