// Modal para crear un nuevo proyecto de Canción Custom en Warriors of Rock DE
import React, { useState, useEffect } from 'react';
import { Icon } from '../ui/icons.jsx';
import { api } from '../studio/files.js';

function slugify(text) {
  return text
    .toLowerCase()
    .replace(/[^\w\s-]/g, '')
    .trim()
    .replace(/[-\s]+/g, '_')
    .slice(0, 32);
}

export function CreateCustomSongModal({ onClose, onCreated }) {
  const [title, setTitle] = useState('');
  const [artist, setArtist] = useState('');
  const [year, setYear] = useState(new Date().getFullYear().toString());
  const [genre, setGenre] = useState('Rock');
  const [songId, setSongId] = useState('');
  const [idTouched, setIdTouched] = useState(false);
  const [bpm, setBpm] = useState(120);

  // Stems / pistas opcionales
  const [stemsFolder, setStemsFolder] = useState('');
  const [inspecting, setInspecting] = useState(false);
  const [stems, setStems] = useState({});
  const [autoChart, setAutoChart] = useState(true);

  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');

  // Auto-completar el slug al escribir el título si el usuario no lo editó a mano
  useEffect(() => {
    if (!idTouched) {
      setSongId(slugify(title));
    }
  }, [title, idTouched]);

  const handleInspect = async () => {
    if (!stemsFolder.trim()) return;
    setInspecting(true);
    setErr('');
    try {
      const res = await api('/api/chart/inspect_stems', { path: stemsFolder.trim() });
      if (res.error) {
        setErr(res.error);
        setStems({});
      } else {
        setStems(res.stems || {});
      }
    } catch (e) {
      setErr(e.message);
      setStems({});
    } finally {
      setInspecting(false);
    }
  };

  const handleCreate = async e => {
    e?.preventDefault();
    if (!title.trim()) {
      setErr('Escribe el nombre de la canción');
      return;
    }
    if (!artist.trim()) {
      setErr('Escribe el artista o banda');
      return;
    }
    const finalId = songId.trim() || slugify(title);
    if (!finalId) {
      setErr('El ID técnico de la canción no es válido');
      return;
    }

    setLoading(true);
    setErr('');
    try {
      const payload = {
        name: title.trim(),
        title: title.trim(),
        artist: artist.trim(),
        year: year.trim(),
        genre: genre.trim(),
        song_id: finalId,
        bpm: Number(bpm) || 120,
        stems_folder: stemsFolder.trim() || null,
        auto_chart: autoChart && Object.keys(stems).length > 0,
      };

      const res = await api('/api/song/create_custom', payload);
      if (res.ok) {
        if (onCreated) {
          onCreated(res);
        } else {
          // Entrar directamente a la interfaz del editor
          location.href = `cancion.html?song=${encodeURIComponent(res.id)}&new=1`;
        }
      } else {
        setErr(res.error || 'No se pudo crear la canción');
        setLoading(false);
      }
    } catch (e) {
      setErr(e.message || 'Error al crear el proyecto');
      setLoading(false);
    }
  };

  const stemKeys = ['guitar', 'bass', 'drums', 'vocal'];
  const stemLabels = { guitar: 'Guitarra', bass: 'Bajo', drums: 'Batería', vocal: 'Voz' };

  return (
    <div className="custom-modal-backdrop" onClick={onClose}>
      <div className="custom-modal-box" onClick={e => e.stopPropagation()}>
        <div className="custom-modal-header">
          <div className="custom-modal-title">
            <Icon n="music" s={22} />
            <div>
              <h3>Crear Proyecto de Canción Custom</h3>
              <p>Configura los metadatos de tu canción para Warriors of Rock y prepárala para el editor.</p>
            </div>
          </div>
          <button className="hub-icon custom-modal-close" onClick={onClose}>
            <Icon n="x" s={18} />
          </button>
        </div>

        <form onSubmit={handleCreate} className="custom-modal-body">
          {err && (
            <div className="custom-modal-alert">
              <Icon n="alert" s={16} />
              <span>{err}</span>
            </div>
          )}

          <div className="custom-form-grid">
            <div className="custom-field">
              <label>Nombre de la Canción *</label>
              <input
                type="text"
                value={title}
                onChange={e => setTitle(e.target.value)}
                placeholder="Ej: In The End"
                required
                autoFocus
              />
            </div>

            <div className="custom-field">
              <label>Artista / Banda *</label>
              <input
                type="text"
                value={artist}
                onChange={e => setArtist(e.target.value)}
                placeholder="Ej: Linkin Park"
                required
              />
            </div>

            <div className="custom-field">
              <label>Año de Lanzamiento</label>
              <input
                type="text"
                value={year}
                onChange={e => setYear(e.target.value)}
                placeholder="Ej: 2001"
              />
            </div>

            <div className="custom-field">
              <label>Género</label>
              <select value={genre} onChange={e => setGenre(e.target.value)}>
                <option value="Rock">Rock</option>
                <option value="Hard Rock">Hard Rock</option>
                <option value="Heavy Metal">Heavy Metal</option>
                <option value="Nu Metal">Nu Metal</option>
                <option value="Punk">Punk / Pop Punk</option>
                <option value="Alternative">Alternative</option>
                <option value="Indie">Indie Rock</option>
                <option value="Pop">Pop</option>
                <option value="Electronic">Electronic</option>
                <option value="Acoustic">Acoustic</option>
                <option value="Other">Otro</option>
              </select>
            </div>

            <div className="custom-field">
              <label>ID Técnico (Slug)</label>
              <input
                type="text"
                value={songId}
                onChange={e => {
                  setSongId(e.target.value);
                  setIdTouched(true);
                }}
                placeholder="ej: intheend"
              />
              <span className="custom-hint">Identificador interno para archivos .pak y .note</span>
            </div>

            <div className="custom-field">
              <label>Tempo Inicial (BPM Estimado)</label>
              <input
                type="number"
                min="40"
                max="300"
                value={bpm}
                onChange={e => setBpm(e.target.value)}
                placeholder="120"
              />
              <span className="custom-hint">Construye la grilla rítmica (fretbars) base</span>
            </div>
          </div>

          <div className="custom-stems-section">
            <div className="custom-stems-head">
              <Icon n="folder" s={18} />
              <div>
                <b>Pistas de Audio / Stems (Opcional)</b>
                <p>Carpeta con pistas separadas de Moises (guitar, bass, drums, vocal en mp3/wav/ogg).</p>
              </div>
            </div>

            <div className="custom-stems-row">
              <input
                type="text"
                value={stemsFolder}
                onChange={e => setStemsFolder(e.target.value)}
                placeholder="C:\Ruta\A\Tus\Pistas"
              />
              <button type="button" onClick={handleInspect} disabled={inspecting || !stemsFolder.trim()}>
                {inspecting ? 'Escaneando...' : 'Inspeccionar'}
              </button>
            </div>

            <div className="custom-stem-badges">
              {stemKeys.map(k => {
                const found = !!stems[k];
                return (
                  <div key={k} className={'custom-badge ' + (found ? 'on' : 'off')}>
                    <Icon n={found ? 'check' : 'x'} s={14} />
                    <span>{stemLabels[k]}</span>
                    {found && <small>{stems[k].format}</small>}
                  </div>
                );
              })}
            </div>

            {Object.keys(stems).length > 0 && (
              <label className="custom-check-row">
                <input
                  type="checkbox"
                  checked={autoChart}
                  onChange={e => setAutoChart(e.target.checked)}
                />
                <span>Generar Auto-Chart inmediatamente en Experto y convertir a todas las dificultades al crear</span>
              </label>
            )}

            <span className="custom-hint-info">
              * Si no tienes las pistas ahora, puedes entrar al editor y usar el botón <b>"Crear Chart"</b> en cualquier momento.
            </span>
          </div>

          <div className="custom-modal-footer">
            <button type="button" onClick={onClose} disabled={loading}>
              Cancelar
            </button>
            <button type="submit" className="hub-btn primary" disabled={loading}>
              <Icon n={loading ? 'dots' : 'plus'} />
              <span>{loading ? 'Creando proyecto...' : 'Crear Proyecto y Abrir Editor'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
