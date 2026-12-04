// Modal de Auto-Chart: Transcripción de notas desde pistas separadas de audio (Moises, etc.)
import { api, emit, S } from '../../core/state.js';
import { toast } from '../overlay.js';
import { Icon, useEffect, useState } from '../react.jsx';

export function AutoChartModal({ onClose }) {
  const P = S.proj;
  const [folderPath, setFolderPath] = useState('');
  const [inspecting, setInspecting] = useState(false);
  const [stems, setStems] = useState({});
  const [allDiffs, setAllDiffs] = useState(true);
  const [snapFretbars, setSnapFretbars] = useState(true);
  const [applyToGame, setApplyToGame] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [progressMsg, setProgressMsg] = useState('');
  const [result, setResult] = useState(null);

  // Intentar sugerir carpeta de pistas (junto al pak o, en los mods antiguos, en data/music)
  useEffect(() => {
    if (P?.song?.file) {
      const p = P.song.file;
      const songsDir = p.substring(0, Math.max(p.lastIndexOf('\\'), p.lastIndexOf('/')));
      const modDir = songsDir.substring(0, Math.max(songsDir.lastIndexOf('\\'), songsDir.lastIndexOf('/')));
      const musicDir = /[\\/]songs$/i.test(songsDir) ? modDir + (p.includes('/') ? '/music' : '\\music') : songsDir;
      
      setFolderPath(musicDir);
      api('/api/chart/inspect_stems', { path: musicDir })
        .then(res => {
          if (res.stems && Object.keys(res.stems).length > 0) {
            setStems(res.stems);
          } else {
            setFolderPath(songsDir);
          }
        })
        .catch(() => {
          setFolderPath(songsDir);
        });
    }
  }, [P]);

  const handleInspect = async () => {
    const cleanPath = folderPath.trim().replace(/^["'](.*)["']$/, '$1').trim();
    if (!cleanPath) {
      toast('Escribe la ruta de la carpeta con las pistas (guitar, bass, drums, vocal)', 'warn');
      return;
    }
    setInspecting(true);
    setResult(null);
    try {
      const res = await api('/api/chart/inspect_stems', { path: cleanPath });
      if (res.error) {
        toast(res.error, 'err');
      } else {
        setStems(res.stems || {});
        const count = res.count || Object.keys(res.stems || {}).length;
        if (count > 0) {
          toast(`Se detectaron ${count} pista(s) de audio válidas.`, 'ok');
        } else {
          toast('No se encontraron pistas con nombres reconocibles (guitar, bass, drums, vocal)', 'warn');
        }
      }
    } catch (err) {
      toast('Error al escanear carpeta: ' + err.message, 'err');
    } finally {
      setInspecting(false);
    }
  };

  const handleGenerate = async () => {
    if (!P?.song?.id) {
      toast('No hay ninguna canción abierta en el editor', 'err');
      return;
    }
    const count = Object.keys(stems).length;
    if (count === 0) {
      toast('Primero detecta al menos una pista de audio (guitar, bass, drums o vocal)', 'warn');
      return;
    }

    const cleanPath = folderPath.trim().replace(/^["'](.*)["']$/, '$1').trim();
    setProcessing(true);
    setProgressMsg('Iniciando análisis espectral y detección de notas...');
    try {
      setProgressMsg('Analizando pistas y calculando tonos/transitorios con IA...');
      const res = await api('/api/chart/autochart', {
        song_id: P.song.id,
        path: cleanPath,
        folder: cleanPath,
        apply_to_game: applyToGame,
        snap_fretbars: snapFretbars,
        generate_all_diffs: allDiffs,
      });

      if (res.error) {
        toast(res.error, 'err');
        setProcessing(false);
        return;
      }

      setResult(res);
      toast('¡Chart generado y aplicado satisfactoriamente!', 'ok');

      // Actualizar gemas en el proyecto actual y notificar a la linea de tiempo
      if (res.gems && res.gems.length > 0) {
        P.gems = res.gems;
      }

      // Cargar chart completo actualizado para el modo Highway
      api(`/api/chart/full?id=${encodeURIComponent(P.song.id)}`)
        .then(c => {
          P.chart = c;
          emit('song');
          emit('highway');
        })
        .catch(() => {});

      emit('song');
      emit('timeline');
      emit('changed');
    } catch (err) {
      toast('Error al generar notas: ' + err.message, 'err');
    } finally {
      setProcessing(false);
    }
  };

  const stemKeys = [
    { k: 'guitar', icon: 'music', label: 'Guitarra (guitar)', sub: 'G, R, Y, B, O, acordes y HOPOs' },
    { k: 'bass', icon: 'music', label: 'Bajo (bass)', sub: 'Groove, notas abiertas y pulso' },
    { k: 'drums', icon: 'wave', label: 'Batería (drums)', sub: 'Bombo, caja, hi-hat, toms y crash' },
    { k: 'vocal', icon: 'mic', label: 'Voz (vocal / vocals)', sub: 'Tono MIDI fundamental y frases' },
  ];

  return (
    <div className="backdrop" onMouseDown={e => e.target === e.currentTarget && !processing && onClose()}>
      <div className="modal autochart-modal" style={{ maxWidth: '640px', width: '92%' }}>
        <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ color: '#5ec492' }}><Icon n="music" s={22} /></span>
            <h3 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 600 }}>Auto-Chart: Notas desde Pistas de Audio</h3>
          </div>
          <button className="ghost" disabled={processing} onClick={onClose} style={{ padding: '4px 8px' }}>✕</button>
        </header>

        <p className="muted small" style={{ margin: '0 0 16px 0', lineHeight: 1.45 }}>
          Separa tu canción en pistas con <b>Moises</b> u otra herramienta y guárdalas como <code>guitar</code>, <code>bass</code>, <code>drums</code>, <code>vocal</code> (en .mp3, .wav u .ogg). El sistema generará el chart en <b>Experto jugable</b> y derivará automáticamente <b>Beginner, Easy, Medium y Hard</b>.
        </p>

        {/* Input de carpeta */}
        <div style={{ display: 'flex', gap: '8px', marginBottom: '16px' }}>
          <input
            style={{ flex: 1, padding: '8px 12px', fontSize: '13px', borderRadius: '4px', border: '1px solid #3a3e47', background: '#1c1f26', color: '#fff' }}
            placeholder="Ruta de la carpeta con las pistas (ej: C:\Musica\Stems\VivaLaVida)"
            value={folderPath}
            onChange={e => setFolderPath(e.target.value)}
            disabled={processing}
            onKeyDown={e => e.key === 'Enter' && handleInspect()}
          />
          <button className="primary" disabled={inspecting || processing} onClick={handleInspect}>
            {inspecting ? 'Buscando...' : 'Detectar Pistas'}
          </button>
        </div>

        {/* Rejilla de estado de Pistas */}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '10px', marginBottom: '18px' }}>
          {stemKeys.map(({ k, icon, label, sub }) => {
            const found = stems[k] || (k === 'vocal' && stems['vocals']);
            return (
              <div
                key={k}
                style={{
                  padding: '10px 12px',
                  borderRadius: '6px',
                  background: found ? 'rgba(40, 167, 69, 0.12)' : 'rgba(255, 255, 255, 0.04)',
                  border: found ? '1px solid rgba(40, 167, 69, 0.35)' : '1px solid #2a2e38',
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '10px',
                }}
              >
                <span style={{ color: found ? '#4cd964' : '#6c757d', marginTop: '2px' }}>
                  <Icon n={icon} s={18} />
                </span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <strong style={{ fontSize: '13px', color: found ? '#fff' : '#888' }}>{label}</strong>
                    <span
                      style={{
                        fontSize: '11px',
                        padding: '1px 6px',
                        borderRadius: '10px',
                        background: found ? '#28a745' : '#495057',
                        color: '#fff',
                        fontWeight: 600,
                      }}
                    >
                      {found ? 'Detectada' : 'No hallada'}
                    </span>
                  </div>
                  {found ? (
                    <div style={{ fontSize: '11px', color: '#9be7a6', marginTop: '4px', textOverflow: 'ellipsis', overflow: 'hidden', whiteSpace: 'nowrap' }}>
                      {found.name} ({found.size_mb || 0} MB)
                    </div>
                  ) : (
                    <div style={{ fontSize: '11px', color: '#666', marginTop: '4px' }}>{sub}</div>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {/* Opciones */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', padding: '12px', background: 'rgba(0,0,0,0.2)', borderRadius: '6px', marginBottom: '18px' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', cursor: 'pointer' }}>
            <input type="checkbox" checked={allDiffs} onChange={e => setAllDiffs(e.target.checked)} disabled={processing} />
            <span>Generar todas las dificultades (Beginner, Easy, Medium, Hard, Expert)</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', cursor: 'pointer' }}>
            <input type="checkbox" checked={snapFretbars} onChange={e => setSnapFretbars(e.target.checked)} disabled={processing} />
            <span>Ajustar al compás musical (Fretbars de la canción)</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', cursor: 'pointer' }}>
            <input type="checkbox" checked={applyToGame} onChange={e => setApplyToGame(e.target.checked)} disabled={processing} />
            <span>Escribir chart directamente en el juego (.note en PAK con copia de seguridad)</span>
          </label>
        </div>

        {/* Mensaje de proceso */}
        {processing && (
          <div style={{ padding: '12px', background: 'rgba(0,123,255,0.15)', border: '1px solid rgba(0,123,255,0.3)', borderRadius: '6px', marginBottom: '16px', textAlign: 'center', color: '#64b5f6', fontSize: '13px' }}>
            <span style={{ display: 'inline-block', animation: 'spin 1s infinite linear', marginRight: '8px' }}>⏳</span>
            {progressMsg}
          </div>
        )}

        {/* Resumen de resultados */}
        {result && (
          <div style={{ padding: '14px', background: 'rgba(40,167,69,0.15)', border: '1px solid rgba(40,167,69,0.35)', borderRadius: '6px', marginBottom: '16px' }}>
            <h4 style={{ margin: '0 0 8px 0', color: '#4cd964', fontSize: '14px' }}>✅ ¡Notas generadas con éxito!</h4>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '6px', fontSize: '12px', color: '#eee' }}>
              {result.summary?.guitar && (
                <div>🎸 <b>Guitarra:</b> {result.summary.guitar.expert} notas (Expert), {result.summary.guitar.hard} (Hard), {result.summary.guitar.medium} (Med), {result.summary.guitar.easy} (Easy)</div>
              )}
              {result.summary?.drums && (
                <div>🥁 <b>Batería:</b> {result.summary.drums.expert} notas (Expert), {result.summary.drums.hard} (Hard), {result.summary.drums.medium} (Med)</div>
              )}
              {result.summary?.bass && (
                <div>🎸 <b>Bajo:</b> {result.summary.bass.expert} notas (Expert), {result.summary.bass.hard} (Hard), {result.summary.bass.medium} (Med)</div>
              )}
              {result.summary?.vocals && (
                <div>🎤 <b>Voz:</b> {result.summary.vocals.notes} notas melódicas en {result.summary.vocals.phrases} frases</div>
              )}
              {result.chart_file && (
                <div style={{ gridColumn: 'span 2', marginTop: '6px', fontSize: '11.5px', color: '#90cdf4' }}>
                  📄 <b>Archivo Moonscraper:</b> {result.chart_file}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Botones de acción */}
        <menu style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', margin: 0, padding: 0 }}>
          <button className="ghost" disabled={processing} onClick={onClose}>
            {result ? 'Cerrar' : 'Cancelar'}
          </button>
          {result && (
            <button
              className="primary"
              style={{ background: '#3498db', borderColor: '#2980b9', display: 'inline-flex', alignItems: 'center', gap: '6px' }}
              onClick={() => {
                S.showHighway = true;
                emit('highway');
                onClose();
              }}
            >
              <Icon n="gamepad" /> Ver Gameplay / Highway (Full Song)
            </button>
          )}
          <button
            className="primary"
            disabled={processing || Object.keys(stems).length === 0}
            onClick={handleGenerate}
            style={{ background: '#28a745', borderColor: '#28a745' }}
          >
            {processing ? 'Generando...' : 'Generar Chart y Guardar'}
          </button>
        </menu>
      </div>
    </div>
  );
}
