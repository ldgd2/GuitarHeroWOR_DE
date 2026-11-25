// DE Studio - Modo Gameplay Highway Full Song (Simulación de Juego y Autoplay de Banda Completa)
import { api, emit, S } from '../../core/state.js';
import { setPlaying, seek } from '../playback.js';
import { Icon, useEffect, useRef, useState, useBus } from '../react.jsx';

const DIFF_COLORS = {
  expert: '#9b59b6',
  hard: '#e74c3c',
  medium: '#f39c12',
  easy: '#2ecc71',
  beginner: '#3498db',
};

const DIFF_ORDER = ['expert', 'hard', 'medium', 'easy', 'beginner'];

// Trastes estándar de Guitarra y Bajo (G, R, Y, B, O)
const GUITAR_LANES = [
  { bit: 0, name: 'green', color: '#2ecc71', glow: 'rgba(46, 204, 113, 0.8)', label: 'G' },
  { bit: 1, name: 'red', color: '#e74c3c', glow: 'rgba(231, 76, 60, 0.8)', label: 'R' },
  { bit: 2, name: 'yellow', color: '#f1c40f', glow: 'rgba(241, 196, 15, 0.8)', label: 'Y' },
  { bit: 3, name: 'blue', color: '#3498db', glow: 'rgba(52, 152, 219, 0.8)', label: 'B' },
  { bit: 4, name: 'orange', color: '#e67e22', glow: 'rgba(230, 126, 34, 0.8)', label: 'O' },
];

// Carriles oficiales de Batería de Guitar Hero (Rojo=Snare, Amarillo=HiHat, Azul=Tom1, Naranja=Crash, Verde=Tom2 + Pedal)
const DRUM_LANES = [
  { bit: 1, name: 'red', color: '#e74c3c', glow: 'rgba(231, 76, 60, 0.85)', label: 'SNARE' },
  { bit: 2, name: 'yellow', color: '#f1c40f', glow: 'rgba(241, 196, 15, 0.85)', label: 'HI-HAT' },
  { bit: 3, name: 'blue', color: '#3498db', glow: 'rgba(52, 152, 219, 0.85)', label: 'TOM 1' },
  { bit: 4, name: 'orange', color: '#e67e22', glow: 'rgba(230, 126, 34, 0.85)', label: 'CRASH' },
  { bit: 0, name: 'green', color: '#2ecc71', glow: 'rgba(46, 204, 113, 0.85)', label: 'TOM 2' },
];

const FRETS = GUITAR_LANES;

export function FullSongHighway({ onClose }) {
  useBus('timeline', 'play', 'song');
  const P = S.proj;

  // Dificultad por defecto: EXPERTO, cambiable en tiempo real a Hard, Medium, Easy, Beginner
  const [diff, setDiff] = useState('expert');
  const [diffNotice, setDiffNotice] = useState(null);
  const [speedMult, setSpeedMult] = useState(1.25);
  const [showVocals, setShowVocals] = useState(true);
  const [showGuitar, setShowGuitar] = useState(true);
  const [showBass, setShowBass] = useState(true);
  const [showDrums, setShowDrums] = useState(true);
  const [darkBg, setDarkBg] = useState(false);
  const [autoPlay, setAutoPlay] = useState(true);

  const containerRef = useRef(null);
  const vocalsCanvasRef = useRef(null);
  const highwayCanvasRef = useRef(null);
  const animFrameRef = useRef(null);

  const [chart, setChart] = useState(P?.chart || {});
  const fretbars = chart?.fretbars || P?.fretbars || [];

  // Hit flame particles animation state
  const particlesRef = useRef([]);

  // Auto-cargar notas completas de todas las dificultades si no están ya en memoria
  useEffect(() => {
    if (P?.chart && P.chart.guitar && Object.keys(P.chart.guitar).length > 0) {
      setChart(P.chart);
    } else if (P?.song?.id) {
      api(`/api/chart/full?id=${encodeURIComponent(P.song.id)}`)
        .then(c => {
          if (c && c.guitar) {
            P.chart = c;
            setChart(c);
          }
        })
        .catch(() => {});
    }
  }, [P?.song?.id, P?.chart]);

  const switchDiff = newDiff => {
    setDiff(newDiff);
    setDiffNotice(newDiff.toUpperCase());
    clearTimeout(switchDiff.timer);
    switchDiff.timer = setTimeout(() => setDiffNotice(null), 1400);
  };

  // Atajos de teclado: 1=Expert, 2=Hard, 3=Medium, 4=Easy, 5=Beginner, D=Rotar dificultad, Espacio=Play
  useEffect(() => {
    const handleKey = e => {
      if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
      if (e.key === 'Escape') onClose();
      if (e.code === 'Space') {
        e.preventDefault();
        setPlaying(!S.playing);
      }
      if (e.key === '1') switchDiff('expert');
      if (e.key === '2') switchDiff('hard');
      if (e.key === '3') switchDiff('medium');
      if (e.key === '4') switchDiff('easy');
      if (e.key === '5') switchDiff('beginner');
      if (e.key === 'd' || e.key === 'D') {
        const nextIdx = (DIFF_ORDER.indexOf(diff) + 1) % DIFF_ORDER.length;
        switchDiff(DIFF_ORDER[nextIdx]);
      }
    };
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [onClose, diff]);

  // Recuento de notas de cada dificultad
  const hwNotesCount = d => {
    const g = chart?.guitar?.[d]?.length || 0;
    const b = chart?.bass?.[d]?.length || 0;
    const dr = chart?.drums?.[d]?.length || 0;
    return g + b + dr;
  };

  // Main Render Loop (60 FPS)
  useEffect(() => {
    const vCanvas = vocalsCanvasRef.current;
    const hCanvas = highwayCanvasRef.current;
    if (!vCanvas || !hCanvas) return;

    const vCtx = vCanvas.getContext('2d');
    const hCtx = hCanvas.getContext('2d');

    const render = () => {
      const now = S.t || 0;

      // Resize if needed
      if (vCanvas.width !== vCanvas.clientWidth || vCanvas.height !== vCanvas.clientHeight) {
        vCanvas.width = vCanvas.clientWidth;
        vCanvas.height = vCanvas.clientHeight;
      }
      if (hCanvas.width !== hCanvas.clientWidth || hCanvas.height !== hCanvas.clientHeight) {
        hCanvas.width = hCanvas.clientWidth;
        hCanvas.height = hCanvas.clientHeight;
      }

      // 1. Render Vocals
      if (showVocals) {
        renderVocals(vCtx, vCanvas.width, vCanvas.height, now);
      } else {
        vCtx.clearRect(0, 0, vCanvas.width, vCanvas.height);
      }

      // 2. Render Highways (Guitar, Bass, Drums)
      renderHighways(hCtx, hCanvas.width, hCanvas.height, now);

      animFrameRef.current = requestAnimationFrame(render);
    };

    animFrameRef.current = requestAnimationFrame(render);
    return () => cancelAnimationFrame(animFrameRef.current);
  }, [showVocals, showGuitar, showBass, showDrums, diff, speedMult, darkBg, autoPlay, chart, fretbars]);

  // ==========================================
  // Render: Vocals Highway (Top)
  // ==========================================
  const renderVocals = (ctx, w, h, tNow) => {
    ctx.clearRect(0, 0, w, h);

    // Vocal background
    ctx.fillStyle = 'rgba(12, 16, 24, 0.75)';
    ctx.fillRect(0, 0, w, h);

    // Pitch guide grid (semitones MIDI 48 C3 to 72 C5)
    const pMin = 48, pMax = 74;
    const needleX = w * 0.22;
    const timeWindow = 3200 / speedMult; // ms visible to the right
    const pxPerMs = (w - needleX) / timeWindow;

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.07)';
    ctx.lineWidth = 1;
    for (let p = pMin; p <= pMax; p += 2) {
      const y = h - ((p - pMin) / (pMax - pMin)) * (h - 24) - 12;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }

    // Vocal Phrases breath lines
    const phrases = chart?.vocal_phrases || [];
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.25)';
    ctx.setLineDash([4, 4]);
    phrases.forEach(pt => {
      const dt = pt - tNow;
      const x = needleX + dt * pxPerMs;
      if (x >= 0 && x <= w) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
    });
    ctx.setLineDash([]);

    // Vocal Notes
    const vNotes = chart?.vocals || [];
    let currentVocalPitch = null;

    vNotes.forEach(vn => {
      const dt = vn.t - tNow;
      const x0 = needleX + dt * pxPerMs;
      const nw = Math.max(8, vn.len * pxPerMs);
      const x1 = x0 + nw;

      if (x1 < 0 || x0 > w) return;

      const pNorm = Math.max(0, Math.min(1, (vn.p - pMin) / (pMax - pMin)));
      const y = h - pNorm * (h - 28) - 14;

      const isHit = autoPlay && tNow >= vn.t && tNow <= vn.t + vn.len;
      if (isHit) {
        currentVocalPitch = y;
      }

      // Pill note
      ctx.save();
      ctx.beginPath();
      ctx.roundRect(x0, y - 6, nw, 12, 6);

      if (isHit) {
        ctx.fillStyle = '#f1c40f';
        ctx.shadowColor = '#f39c12';
        ctx.shadowBlur = 12;
      } else {
        ctx.fillStyle = '#00c3ff';
        ctx.shadowColor = '#0077ff';
        ctx.shadowBlur = 6;
      }
      ctx.fill();

      // Pitch note name text
      if (nw > 24) {
        ctx.fillStyle = '#0a0d14';
        ctx.font = 'bold 9px monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(vn.name || `${vn.p}`, x0 + nw / 2, y);
      }
      ctx.restore();
    });

    // Pitch Needle (Now cursor)
    ctx.strokeStyle = '#f1c40f';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(needleX, 0);
    ctx.lineTo(needleX, h);
    ctx.stroke();

    // Singer pitch arrow / cursor
    if (currentVocalPitch !== null) {
      ctx.fillStyle = '#f1c40f';
      ctx.beginPath();
      ctx.arc(needleX, currentVocalPitch, 7, 0, Math.PI * 2);
      ctx.fill();

      // Singer spark glow
      ctx.fillStyle = 'rgba(241, 196, 15, 0.4)';
      ctx.beginPath();
      ctx.arc(needleX, currentVocalPitch, 14, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = '#2ecc71';
      ctx.font = 'bold 11px sans-serif';
      ctx.textAlign = 'left';
      ctx.fillText('EXCELLENT!', needleX + 16, currentVocalPitch + 4);
    }
  };

  // ==========================================
  // Render: Instrument Highways (Guitar, Bass, Drums)
  // ==========================================
  const renderHighways = (ctx, w, h, tNow) => {
    ctx.clearRect(0, 0, w, h);

    if (darkBg) {
      ctx.fillStyle = 'rgba(5, 7, 12, 0.95)';
      ctx.fillRect(0, 0, w, h);
    }

    const activeHws = [];
    if (showBass) activeHws.push({ id: 'bass', title: 'BAJO', notes: chart?.bass?.[diff] || [] });
    if (showGuitar) activeHws.push({ id: 'guitar', title: 'GUITARRA', notes: chart?.guitar?.[diff] || [] });
    if (showDrums) activeHws.push({ id: 'drums', title: 'BATERÍA', notes: chart?.drums?.[diff] || [] });

    if (!activeHws.length) return;

    const count = activeHws.length;
    const spacing = w / count;

    activeHws.forEach((hw, idx) => {
      const cx = (idx + 0.5) * spacing;
      drawSingleHighway(ctx, cx, h, tNow, hw);
    });

    // Update and draw hit particles
    updateAndDrawParticles(ctx);
  };

  // Single Highway Drawing with 3D Perspective Projection
  const drawSingleHighway = (ctx, cx, totalH, tNow, hw) => {
    const topY = totalH * 0.28;
    const bottomY = totalH * 0.96;
    const strikeY = totalH * 0.90;

    const topWidth = Math.min(180, totalH * 0.25);
    const bottomWidth = Math.min(380, totalH * 0.55);

    const timeWindow = 1400 / speedMult; // ms visible on highway

    // Helper: Perspective projection from time to (x, y, width)
    const project = dt => {
      const p = 1.0 - dt / timeWindow;
      if (p < -0.1 || p > 1.25) return null;
      // Exponential perspective factor
      const k = Math.pow(Math.max(0, p), 1.55);
      const y = topY + (strikeY - topY) * k;
      const w = topWidth + (bottomWidth - topWidth) * k;
      return { y, w, p: k };
    };

    // 1. Highway Surface
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(cx - topWidth / 2, topY);
    ctx.lineTo(cx + topWidth / 2, topY);
    ctx.lineTo(cx + bottomWidth / 2, bottomY);
    ctx.lineTo(cx - bottomWidth / 2, bottomY);
    ctx.closePath();

    const grad = ctx.createLinearGradient(0, topY, 0, bottomY);
    grad.addColorStop(0, 'rgba(12, 14, 20, 0.4)');
    grad.addColorStop(0.3, 'rgba(16, 20, 28, 0.7)');
    grad.addColorStop(1, 'rgba(22, 28, 38, 0.9)');
    ctx.fillStyle = grad;
    ctx.fill();

    // Side Borders (Metal glow rails)
    ctx.strokeStyle = hw.id === 'bass' ? '#8e44ad' : hw.id === 'drums' ? '#27ae60' : '#2980b9';
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(cx - topWidth / 2, topY);
    ctx.lineTo(cx - bottomWidth / 2, bottomY);
    ctx.moveTo(cx + topWidth / 2, topY);
    ctx.lineTo(cx + bottomWidth / 2, bottomY);
    ctx.stroke();

    // Lane divider lines
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.12)';
    ctx.lineWidth = 1;
    for (let l = 1; l < 5; l++) {
      const topLx = cx - topWidth / 2 + (l / 5) * topWidth;
      const botLx = cx - bottomWidth / 2 + (l / 5) * bottomWidth;
      ctx.beginPath();
      ctx.moveTo(topLx, topY);
      ctx.lineTo(botLx, bottomY);
      ctx.stroke();
    }
    ctx.restore();

    // 2. Fretbars (Beats)
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.35)';
    ctx.lineWidth = 1.5;
    fretbars.forEach(fb => {
      const dt = fb - tNow;
      if (dt < -100 || dt > timeWindow) return;
      const pt = project(dt);
      if (!pt) return;
      ctx.beginPath();
      ctx.moveTo(cx - pt.w / 2, pt.y);
      ctx.lineTo(cx + pt.w / 2, pt.y);
      ctx.stroke();
    });
    ctx.restore();

    // 3. Notes & Sustains
    const notes = hw.notes || [];
    notes.forEach(note => {
      const dt = note.t - tNow;
      if (dt < -500 || dt > timeWindow + (note.len || 0)) return;

      const isDrums = hw.id === 'drums';
      const isOpen = note.open;

      // Handle sustains
      if (note.len > 80) {
        drawSustain(ctx, cx, tNow, note, project, isDrums, isOpen);
      }

      // Draw Gem
      const pt = project(dt);
      if (!pt) return;

      if (isDrums && (note.open || (note.mask & 32))) {
        // Drum Bass Kick Pedal (barra naranja horizontal)
        ctx.save();
        ctx.fillStyle = '#e67e22';
        ctx.shadowColor = '#f39c12';
        ctx.shadowBlur = 8;
        ctx.fillRect(cx - pt.w * 0.48, pt.y - 3 * pt.p, pt.w * 0.96, 7 * pt.p);
        ctx.restore();
      } else if (isOpen) {
        // Open bass note (purple laser bar)
        ctx.save();
        ctx.fillStyle = '#9b59b6';
        ctx.shadowColor = '#d2527f';
        ctx.shadowBlur = 10;
        ctx.fillRect(cx - pt.w * 0.46, pt.y - 4 * pt.p, pt.w * 0.92, 8 * pt.p);
        ctx.restore();
      }

      // Carriles del instrumento: Batería (R, Y, B, O, G) o Guitarra/Bajo (G, R, Y, B, O)
      const lanes = isDrums ? DRUM_LANES : GUITAR_LANES;

      lanes.forEach((lane, laneIdx) => {
        if (!(note.mask & (1 << lane.bit))) return;

        const laneW = pt.w / 5;
        const laneX = cx - pt.w / 2 + (laneIdx + 0.5) * laneW;
        const r = Math.max(4, 14 * pt.p);

        ctx.save();
        ctx.beginPath();
        ctx.arc(laneX, pt.y, r, 0, Math.PI * 2);
        ctx.fillStyle = lane.color;
        ctx.shadowColor = lane.glow;
        ctx.shadowBlur = 10 * pt.p;
        ctx.fill();

        // HOPO or Drum Cymbal indicator
        if (note.hopo) {
          ctx.beginPath();
          ctx.arc(laneX, pt.y, r * 0.45, 0, Math.PI * 2);
          ctx.fillStyle = '#ffffff';
          ctx.fill();
        } else {
          // Regular gem center bevel
          ctx.beginPath();
          ctx.arc(laneX, pt.y - r * 0.25, r * 0.5, 0, Math.PI * 2);
          ctx.fillStyle = 'rgba(255, 255, 255, 0.55)';
          ctx.fill();
        }
        ctx.restore();
      });
    });

    // 4. Strike Line & Receptors
    const strikePt = project(0);
    if (strikePt) {
      const isDrums = hw.id === 'drums';
      const lanes = isDrums ? DRUM_LANES : GUITAR_LANES;

      // Check current notes for Autoplay hits
      const activeHitLanes = new Set();
      notes.forEach(note => {
        const dt = note.t - tNow;
        const isSustaining = tNow >= note.t && tNow <= note.t + note.len;
        if (Math.abs(dt) < 35 || isSustaining) {
          lanes.forEach((lane, laneIdx) => {
            if (note.mask & (1 << lane.bit)) activeHitLanes.add(laneIdx);
          });
          if (note.open || (isDrums && (note.mask & 32))) activeHitLanes.add('kick');

          // Trigger hit particle flames
          if (Math.abs(dt) < 25 && autoPlay) {
            spawnHitParticles(cx, strikePt, note, lanes, isDrums);
          }
        }
      });

      // Strike Bar (glowing if kick is pressed)
      const isKickHit = activeHitLanes.has('kick');
      ctx.strokeStyle = isKickHit ? '#e67e22' : 'rgba(255, 255, 255, 0.85)';
      ctx.lineWidth = isKickHit ? 4.5 : 2.5;
      ctx.beginPath();
      ctx.moveTo(cx - strikePt.w / 2, strikePt.y);
      ctx.lineTo(cx + strikePt.w / 2, strikePt.y);
      ctx.stroke();

      // Receptors (colores canónicos de los 5 carriles)
      lanes.forEach((lane, laneIdx) => {
        const laneW = strikePt.w / 5;
        const rx = cx - strikePt.w / 2 + (laneIdx + 0.5) * laneW;
        const ry = strikePt.y;
        const isPressed = activeHitLanes.has(laneIdx);

        ctx.save();
        ctx.beginPath();
        ctx.arc(rx, ry, isPressed ? 17 : 14, 0, Math.PI * 2);
        ctx.fillStyle = isPressed ? lane.glow : 'rgba(20, 24, 32, 0.8)';
        ctx.strokeStyle = lane.color;
        ctx.lineWidth = isPressed ? 4 : 2;
        ctx.stroke();
        ctx.fill();

        if (isPressed) {
          // Receptor Hit Burst
          ctx.fillStyle = '#ffffff';
          ctx.beginPath();
          ctx.arc(rx, ry, 6, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      });
    }

    // Highway Title Badge
    ctx.fillStyle = 'rgba(255, 255, 255, 0.95)';
    ctx.font = 'bold 12.5px sans-serif';
    ctx.textAlign = 'center';
    const noteCount = hw.notes?.length || 0;
    const diffDesc = diff === 'medium' ? ' (Sin naranja)' : diff === 'easy' ? ' (Sin acordes)' : diff === 'beginner' ? ' (Tiempos fuertes)' : '';
    ctx.fillText(`${hw.title} • ${diff.toUpperCase()} (${noteCount} notas)${diffDesc}`, cx, bottomY + 22);
  };

  // Helper: Draw Sustain Lines
  const drawSustain = (ctx, cx, tNow, note, project, isDrums, isOpen) => {
    const endT = note.t + note.len;
    const dtStart = Math.max(0, note.t - tNow);
    const dtEnd = Math.max(0, endT - tNow);

    const ptStart = project(dtStart);
    const ptEnd = project(dtEnd);
    if (!ptStart || !ptEnd) return;

    const lanes = isDrums ? DRUM_LANES : GUITAR_LANES;

    lanes.forEach((lane, laneIdx) => {
      if (!(note.mask & (1 << lane.bit)) && !isOpen) return;

      const laneWStart = ptStart.w / 5;
      const x0 = isOpen ? cx : cx - ptStart.w / 2 + (laneIdx + 0.5) * laneWStart;
      const laneWEnd = ptEnd.w / 5;
      const x1 = isOpen ? cx : cx - ptEnd.w / 2 + (laneIdx + 0.5) * laneWEnd;

      ctx.save();
      ctx.strokeStyle = isOpen ? '#9b59b6' : lane.color;
      ctx.lineWidth = isOpen ? 8 : 4;
      ctx.lineCap = 'round';
      ctx.shadowColor = isOpen ? '#9b59b6' : lane.glow;
      ctx.shadowBlur = 8;

      ctx.beginPath();
      ctx.moveTo(x0, ptStart.y);
      ctx.lineTo(x1, ptEnd.y);
      ctx.stroke();
      ctx.restore();
    });
  };

  // Hit Particle Spawner
  const spawnHitParticles = (cx, strikePt, note, lanes, isDrums) => {
    lanes.forEach((lane, laneIdx) => {
      if (note.mask & (1 << lane.bit)) {
        const laneW = strikePt.w / 5;
        const rx = cx - strikePt.w / 2 + (laneIdx + 0.5) * laneW;
        for (let i = 0; i < 4; i++) {
          particlesRef.current.push({
            x: rx + (Math.random() - 0.5) * 12,
            y: strikePt.y - Math.random() * 8,
            vx: (Math.random() - 0.5) * 3,
            vy: -Math.random() * 4 - 2,
            color: lane.color,
            life: 1.0,
            decay: 0.08 + Math.random() * 0.06,
          });
        }
      }
    });

    if (isDrums && (note.mask & 32)) {
      for (let i = 0; i < 6; i++) {
        const rx = cx - strikePt.w * 0.4 + Math.random() * strikePt.w * 0.8;
        particlesRef.current.push({
          x: rx,
          y: strikePt.y,
          vx: (Math.random() - 0.5) * 4,
          vy: -Math.random() * 5 - 2,
          color: '#e67e22',
          life: 1.0,
          decay: 0.07 + Math.random() * 0.05,
        });
      }
    }
  };

  const updateAndDrawParticles = ctx => {
    const arr = particlesRef.current;
    for (let i = arr.length - 1; i >= 0; i--) {
      const p = arr[i];
      p.x += p.vx;
      p.y += p.vy;
      p.life -= p.decay;

      if (p.life <= 0) {
        arr.splice(i, 1);
        continue;
      }

      ctx.save();
      ctx.fillStyle = p.color;
      ctx.globalAlpha = p.life;
      ctx.beginPath();
      ctx.arc(p.x, p.y, 3 * p.life, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  };

  const formatTime = ms => {
    const s = Math.floor((ms || 0) / 1000);
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return `${m}:${rem.toString().padStart(2, '0')}`;
  };

  return (
    <div className="full-highway-overlay" ref={containerRef}>
      {/* Top Bar HUD & Metadata */}
      <header className="hw-header">
        <div className="hw-song-info">
          <Icon n="gamepad" s={20} />
          <div>
            <b>{P?.song?.title || P?.song?.name}</b>
            <span>{P?.song?.artist ? `${P.song.artist} (${P.song.year || '2024'})` : P?.song?.mod}</span>
          </div>
        </div>

        {/* Rock Meter & Band Multiplier */}
        <div className="hw-band-hud">
          <div className="hw-rockmeter">
            <span className="hw-rock-label">ROCK METER</span>
            <div className="hw-rock-bar">
              <div className="hw-rock-fill" style={{ width: '92%' }}></div>
            </div>
          </div>
          <div className="hw-multiplier">
            <b>4X</b>
            <small>FULL COMBO</small>
          </div>
        </div>

        {/* Difficulty Selector */}
        <div className="hw-diff-tabs" title="Cambiar dificultad en tiempo real (Teclas 1 a 5 o tecla D)">
          {DIFF_ORDER.map((d, idx) => (
            <button
              key={d}
              className={'hw-diff-btn ' + (diff === d ? 'on' : '')}
              style={{ '--dc': DIFF_COLORS[d] }}
              onClick={() => switchDiff(d)}
            >
              <b>{d.toUpperCase()}</b>
              <span className="hw-diff-count">{hwNotesCount(d)}</span>
            </button>
          ))}
        </div>

        {/* Speed / Hyperspeed */}
        <div className="hw-speed-select">
          <label>Velocidad:</label>
          <select value={speedMult} onChange={e => setSpeedMult(Number(e.target.value))}>
            <option value={1.0}>1.0x (Normal)</option>
            <option value={1.25}>1.25x (Rápido)</option>
            <option value={1.5}>1.5x (Hyperspeed)</option>
            <option value={2.0}>2.0x (Extremo)</option>
          </select>
        </div>

        {/* View mode & Close */}
        <div className="hw-top-actions">
          <button
            className={'hw-btn-toggle ' + (darkBg ? 'on' : '')}
            onClick={() => setDarkBg(!darkBg)}
            title="Alternar entre ver sobre el escenario 3D o fondo oscuro de concierto"
          >
            <Icon n="sun" s={16} />
            <span>{darkBg ? 'Fondo Oscuro' : 'Superpuesto 3D'}</span>
          </button>
          <button className="hw-close-btn" onClick={onClose} title="Cerrar vista Gameplay (Esc)">
            <Icon n="x" s={18} />
          </button>
        </div>
      </header>

      {/* Dynamic Difficulty Announcement */}
      {diffNotice && (
        <div className="hw-diff-alert" style={{ '--dc': DIFF_COLORS[diff] }}>
          <Icon n="gamepad" s={22} />
          <div>
            <b>DIFICULTAD: {diffNotice}</b>
            <span>Notas adaptadas en tiempo real para todos los instrumentos</span>
          </div>
        </div>
      )}

      {/* Vocals Highway Canvas */}
      {showVocals && (
        <div className="hw-vocals-wrap">
          <div className="hw-vocals-label">
            <Icon n="music" s={14} />
            <span>VOZ & TONO MIDI</span>
          </div>
          <canvas ref={vocalsCanvasRef} className="hw-vocals-canvas" />
        </div>
      )}

      {/* Main 3D Instrument Highways Canvas */}
      <div className="hw-canvas-container">
        <canvas ref={highwayCanvasRef} className="hw-main-canvas" />
      </div>

      {/* Bottom Floating Transport & Track Controls */}
      <footer className="hw-footer">
        <div className="hw-track-toggles">
          <label className={'hw-trk-chk ' + (showVocals ? 'on' : '')}>
            <input type="checkbox" checked={showVocals} onChange={e => setShowVocals(e.target.checked)} />
            <span>Voz</span>
          </label>
          <label className={'hw-trk-chk ' + (showGuitar ? 'on' : '')}>
            <input type="checkbox" checked={showGuitar} onChange={e => setShowGuitar(e.target.checked)} />
            <span>Guitarra</span>
          </label>
          <label className={'hw-trk-chk ' + (showBass ? 'on' : '')}>
            <input type="checkbox" checked={showBass} onChange={e => setShowBass(e.target.checked)} />
            <span>Bajo</span>
          </label>
          <label className={'hw-trk-chk ' + (showDrums ? 'on' : '')}>
            <input type="checkbox" checked={showDrums} onChange={e => setShowDrums(e.target.checked)} />
            <span>Batería</span>
          </label>
        </div>

        {/* Playback Transport */}
        <div className="hw-playback-bar">
          <button className="hw-transport-btn" onClick={() => seek(0)} title="Volver al inicio">
            <Icon n="start" s={16} />
          </button>
          <button className="hw-transport-btn primary" onClick={() => setPlaying(!S.playing)}>
            <Icon n={S.playing ? 'pause' : 'play'} s={20} />
          </button>
          <span className="hw-time">
            {formatTime(S.t)} / {formatTime(P?.length || 180000)}
          </span>
          <input
            type="range"
            min="0"
            max={P?.length || 180000}
            value={S.t || 0}
            onChange={e => seek(Number(e.target.value))}
            className="hw-seeker"
          />
        </div>

        <div className="hw-autoplay-badge">
          <Icon n="check" s={14} />
          <span>AUTOPLAY ACTIVO (BOT 100%)</span>
        </div>
      </footer>
    </div>
  );
}
