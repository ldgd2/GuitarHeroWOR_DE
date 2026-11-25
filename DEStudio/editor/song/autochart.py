"""Generador de notas (Auto-Chart) profesional para Guitar Hero: Warriors of Rock DE.

Arquitectura Rítmica Anclada a Grilla (Grid-First):
  1. Detección de BPM real y Offset (t0):
     - Extrae BPM exacto del nombre de carpeta/archivos (p. ej. Moises: "85bpm") o metadatos.
     - Detecta el primer golpe/ataque musical real (t0) para sincronización milimétrica.
     - Genera la grilla de compases (fretbars) y subdivisiones (negras, corcheas 1/8, semicorcheas 1/16).
  2. Batería (Distribución canónica de Guitar Hero):
     - Bombo Pedal (Barra naranja = bit 5 / 32)
     - Caja / Snare (Rojo = bit 1 / 2)
     - Charles / Hi-Hat (Amarillo = bit 2 / 4)
     - Tom 1 / Ride (Azul = bit 3 / 8)
     - Crash Cymbal (Naranja = bit 4 / 16)
     - Tom 2 / Floor (Verde = bit 0 / 1)
     - Groove rítmico auténtico: Bombo+HiHat (36), Caja+HiHat (6), Bombo+Crash (48).
     - Límite de extremidades humanas: máximo 2 pads superiores + 1 bombo pedal.
  3. Bajo:
     - Detección de notas en corcheas (1/8) y negras sin colas infinitas pegadas.
     - Pitch tracking melódico mapeado naturalmente a los 5 trastes (G, R, Y, B, O).
  4. Guitarra (4 reglas obligatorias):
     - Acordes jugables de 2 notas estrictas (tónica + quinta / power chords: G+Y, R+B, Y+O).
     - Riffs y punteos limpios de una sola nota.
     - Sin spam de notas fantasma: ritmo adaptado a corcheas y semicorcheas musicales.
     - HOPOs automáticos (bit 6 / 64) en notas rápidas contiguas.
  5. Vocales:
     - Notas melódicas continuas con tono MIDI redondeado y duraciones naturales.
     - Segmentación de frases vocales por pausas de respiración (>400 ms).
  6. Derivación oficial de 5 dificultades (Expert, Hard, Medium, Easy, Beginner).
  7. Exportación dual (.note para el motor de WoR y .chart para Moonscraper).
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import miniaudio
import numpy as np
import scipy.signal as sig

from ..core import paths
from .library import song_path
from wor_note import chart_to_note
from wor_pak import PakEntry, chnk, dechnk, read_pak, write_pak
from wt_chart import Chart, Note, qbkey

TARGET_SR = 22050
BS = "\\"
DIFFS_ALL = ("beginner", "easy", "medium", "hard", "expert")


# ==============================================================================
# 1. Detección y Carga de Pistas de Audio (Stems)
# ==============================================================================

STEM_PATTERNS = {
    "guitar": re.compile(r"(guitar|gtr|lead|rhythm|acoust|guitarra)", re.I),
    "bass": re.compile(r"(bass|bajo)", re.I),
    "drums": re.compile(r"(drum|drums|bater|percus|bateria)", re.I),
    "vocal": re.compile(r"(vocal|vocals|voice|voz|vox|cant|acapella)", re.I),
}
FALLBACK_GUITAR = re.compile(r"(other|otro|resto|piano|keys|teclado|synth)", re.I)


def extract_bpm_from_string(text: str) -> float | None:
    """Extrae el BPM si está presente en el nombre de archivo o carpeta (ej: '85bpm' -> 85.0)."""
    if not text:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*bpm", text, re.I)
    if m:
        try:
            val = float(m.group(1))
            if 40.0 <= val <= 280.0:
                return round(val, 2)
        except ValueError:
            pass
    return None


def discover_stems(folder_or_files: str | Path | list[str | Path] | dict[str, str | Path]) -> dict[str, Path]:
    """Descubre archivos de pistas para guitar, bass, drums y vocal."""
    out: dict[str, Path] = {}
    valid_exts = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac"}

    if isinstance(folder_or_files, dict):
        for k, v in folder_or_files.items():
            if v and Path(str(v).strip().strip('"').strip("'")).is_file():
                out[k.lower()] = Path(str(v).strip().strip('"').strip("'"))
        return out

    candidates: list[Path] = []
    if isinstance(folder_or_files, (str, Path)):
        clean = str(folder_or_files).strip().strip('"').strip("'")
        p = Path(clean)
        if p.is_dir():
            candidates = [f for f in p.iterdir() if f.is_file() and f.suffix.lower() in valid_exts]
            if not candidates:
                candidates = [f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in valid_exts]
        elif p.is_file():
            candidates = [p]
    elif isinstance(folder_or_files, (list, tuple)):
        candidates = [Path(str(f).strip().strip('"').strip("'")) for f in folder_or_files if Path(str(f).strip().strip('"').strip("'")).is_file()]

    for f in candidates:
        stem_name = f.stem.lower()
        for key, pat in STEM_PATTERNS.items():
            if key not in out and pat.search(stem_name):
                out[key] = f
                break

    if "guitar" not in out:
        for f in candidates:
            if FALLBACK_GUITAR.search(f.stem.lower()):
                out["guitar"] = f
                break

    return out


def _find_ffmpeg() -> str | None:
    p = paths.ROOT / "tools" / "ghsdk" / "node_modules" / "ffmpeg-static" / "ffmpeg.exe"
    if p.is_file():
        return str(p)
    return shutil.which("ffmpeg")


def load_audio_mono(path: str | Path, target_sr: int = TARGET_SR) -> tuple[np.ndarray, int]:
    """Carga un archivo de audio (MP3, WAV, OGG, FLAC, M4A, AAC) y lo convierte a float32 mono."""
    p = Path(path)
    if p.suffix.lower() not in (".m4a", ".aac"):
        try:
            snd = miniaudio.decode_file(
                str(p),
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=1,
                sample_rate=target_sr,
            )
            raw = np.frombuffer(snd.samples, dtype=np.int16)
            return raw.astype(np.float32) / 32768.0, target_sr
        except Exception:
            pass

    # Fallback transparente con ffmpeg para M4A/AAC o si miniaudio no puede decodificarlo
    ff = _find_ffmpeg()
    if ff:
        try:
            cmd = [
                ff, "-y", "-i", str(p),
                "-ar", str(target_sr), "-ac", "1", "-f", "s16le", "-"
            ]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
            raw = np.frombuffer(proc.stdout, dtype=np.int16)
            return raw.astype(np.float32) / 32768.0, target_sr
        except Exception:
            pass

    snd = miniaudio.decode_file(
        str(p),
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=target_sr,
    )
    raw = np.frombuffer(snd.samples, dtype=np.int16)
    return raw.astype(np.float32) / 32768.0, target_sr


# ==============================================================================
# 2. Análisis Rítmico: BPM, Offset (t0) y Fretbars
# ==============================================================================

def detect_audio_start_offset(audio: np.ndarray, sr: int = TARGET_SR, max_search_sec: float = 12.0) -> float:
    """Encuentra el milisegundo exacto donde entra el primer sonido musical relevante."""
    search_samples = min(len(audio), int(max_search_sec * sr))
    win = int(0.04 * sr)  # ventana de 40 ms
    step = int(0.01 * sr) # paso de 10 ms
    
    for i in range(0, search_samples - win, step):
        chunk = audio[i : i + win]
        rms = float(np.sqrt(np.mean(chunk**2)))
        if rms > 0.035:
            return float((i / sr) * 1000.0)
            
    return 0.0


def build_accurate_tempo_grid(
    stems_dict: dict[str, Path],
    hint_bpm: float = 120.0,
    folder_hint: str = "",
) -> tuple[float, list[int], int]:
    """Establece el BPM real, el primer compás t0 y la lista de fretbars sincronizados."""
    # 1. Prioridad: ¿Viene el BPM explícito en la carpeta o archivos de Moises?
    found_bpm = extract_bpm_from_string(folder_hint)
    if not found_bpm:
        for p in stems_dict.values():
            found_bpm = extract_bpm_from_string(p.name)
            if found_bpm:
                break

    if found_bpm:
        final_bpm = found_bpm
    elif hint_bpm and hint_bpm > 40.0 and hint_bpm != 120.0:
        final_bpm = hint_bpm
    else:
        final_bpm = 120.0

    beat_ms = 60000.0 / final_bpm

    # 2. Buscar el primer ataque musical (t0) en guitarra, batería o bajo
    first_times: list[float] = []
    total_samples = 0
    sr = TARGET_SR

    for role, p in stems_dict.items():
        if role in ("guitar", "drums", "bass", "other", "keys", "piano", "metronome"):
            try:
                audio, sr = load_audio_mono(p)
                total_samples = max(total_samples, len(audio))
                t_start = detect_audio_start_offset(audio, sr)
                if t_start > 0:
                    first_times.append(t_start)
            except Exception:
                pass

    earliest = min(first_times) if first_times else 0.0

    # Alinear t0 al compás más cercano relativo al tempo
    t0_ms = int(round(earliest % beat_ms))
    duration_ms = int((total_samples / sr) * 1000.0) if total_samples > 0 else 240000

    fretbars: list[int] = []
    t = float(t0_ms)
    while t < duration_ms + beat_ms * 2:
        fretbars.append(int(round(t)))
        t += beat_ms

    return final_bpm, fretbars, duration_ms


# ==============================================================================
# 3. Transcripción de Batería con Análisis Acústico Multibanda
# ==============================================================================

def transcribe_drums_track(audio: np.ndarray, sr: int, fretbars: list[int], bpm: float) -> list[Note]:
    """Transcribe batería a la distribución oficial canónica de Guitar Hero:

    - ROJO (bit 1 = 2): Caja / Snare (Lane 0)
    - AMARILLO (bit 2 = 4): Charles / Hi-Hat (Lane 1)
    - AZUL (bit 3 = 8): Tom 1 / Ride (Lane 2)
    - NARANJA (bit 4 = 16): Platillo Crash (Lane 3)
    - VERDE (bit 0 = 1): Tom 2 / Floor Tom (Lane 4)
    - PEDAL (bit 5 = 32): Bombo / Kick (Barra ancha horizontal)
    """
    beat_ms = 60000.0 / bpm
    t0 = fretbars[0] if fretbars else 0
    total_dur_ms = (len(audio) / sr) * 1000.0
    num_beats = int((total_dur_ms - t0) / beat_ms)

    # 1. Filtros acústicos multibanda de fase lineal (orden 3)
    sos_k = sig.butter(3, [30.0, 115.0], btype="bandpass", fs=sr, output="sos")       # Bombo / Kick
    sos_sb = sig.butter(3, [160.0, 420.0], btype="bandpass", fs=sr, output="sos")     # Cuerpo Caja
    sos_sc = sig.butter(3, [1800.0, 4600.0], btype="bandpass", fs=sr, output="sos")   # Bordón / Crack Caja
    sos_t1 = sig.butter(3, [180.0, 320.0], btype="bandpass", fs=sr, output="sos")     # Tom 1 (Azul)
    sos_t2 = sig.butter(3, [85.0, 180.0], btype="bandpass", fs=sr, output="sos")      # Tom 2 / Floor (Verde)
    sos_cym = sig.butter(3, 4800.0, btype="highpass", fs=sr, output="sos")             # Platos (Crash / Hi-Hat)

    filt_k = sig.sosfilt(sos_k, audio)
    filt_sb = sig.sosfilt(sos_sb, audio)
    filt_sc = sig.sosfilt(sos_sc, audio)
    filt_t1 = sig.sosfilt(sos_t1, audio)
    filt_t2 = sig.sosfilt(sos_t2, audio)
    filt_cym = sig.sosfilt(sos_cym, audio)

    win_s = int(0.028 * sr)   # ventana de ataque de 28 ms
    pre_s = int(0.024 * sr)   # ventana previa para ratio transitorio de ataque
    slots_per_beat = 4        # semicorcheas (1/16) para detectar redobles y síncopas
    slot_ms = beat_ms / slots_per_beat

    notes: list[Note] = []
    last_crash_t = -9999.0
    last_snare_t = -9999.0

    for b in range(num_beats):
        beat_in_bar = b % 4
        is_bar_downbeat = (beat_in_bar == 0)

        for s in range(slots_per_beat):
            t_slot = t0 + b * beat_ms + s * slot_ms
            idx = int((t_slot / 1000.0) * sr)
            if idx + win_s >= len(audio):
                break
            if idx - pre_s < 0:
                continue

            # Medir ataque y energía en cada banda
            tot_chunk = audio[idx : idx + win_s]
            tot_rms = float(np.sqrt(np.mean(tot_chunk**2)))
            if tot_rms < 0.022:
                continue

            # 1. Bombo / Kick
            k_chunk = filt_k[idx : idx + win_s]
            k_rms = float(np.sqrt(np.mean(k_chunk**2)))
            k_pre = float(np.sqrt(np.mean(filt_k[idx - pre_s : idx]**2))) + 1e-5
            k_att = k_rms / k_pre

            # 2. Caja / Snare (cuerpo + bordón)
            sc_chunk = filt_sc[idx : idx + win_s]
            sc_rms = float(np.sqrt(np.mean(sc_chunk**2)))
            sc_pre = float(np.sqrt(np.mean(filt_sc[idx - pre_s : idx]**2))) + 1e-5
            sc_att = sc_rms / sc_pre

            sb_chunk = filt_sb[idx : idx + win_s]
            sb_rms = float(np.sqrt(np.mean(sb_chunk**2)))

            # 3. Toms
            t1_chunk = filt_t1[idx : idx + win_s]
            t1_rms = float(np.sqrt(np.mean(t1_chunk**2)))
            t2_chunk = filt_t2[idx : idx + win_s]
            t2_rms = float(np.sqrt(np.mean(t2_chunk**2)))

            # 4. Platos
            cym_chunk = filt_cym[idx : idx + win_s]
            cym_rms = float(np.sqrt(np.mean(cym_chunk**2)))
            cym_pre = float(np.sqrt(np.mean(filt_cym[idx - pre_s : idx]**2))) + 1e-5
            cym_att = cym_rms / cym_pre

            mask = 0

            # --- A. BOMBO (PEDAL = bit 5 = 32) ---
            if k_rms > 0.065 and k_att > 1.25:
                mask |= 32
            elif (beat_in_bar in (0, 2) and s == 0) and k_rms > 0.038 and k_att > 1.12:
                mask |= 32
            elif s == 2 and k_rms > 0.052 and k_att > 1.25: # bombo sincopado en corchea
                mask |= 32

            # --- B. CAJA / SNARE (ROJO = bit 1 = 2) ---
            is_snare = False
            if sc_rms > 0.045 and sc_att > 1.35 and (t_slot - last_snare_t > 110):
                is_snare = True
            elif (beat_in_bar in (1, 3) and s == 0) and sc_rms > 0.030 and sb_rms > 0.035:
                is_snare = True
            elif (s == 2) and sc_rms > 0.046 and sc_att > 1.5 and (t_slot - last_snare_t > 110):
                is_snare = True
            elif s in (1, 3) and sc_rms > 0.055 and sc_att > 1.6 and (t_slot - last_snare_t > 110): # redoble semicorchea
                is_snare = True

            if is_snare:
                mask |= 2
                last_snare_t = t_slot

            # --- C. TOMS (AZUL Tom 1 = bit 3 = 8, VERDE Floor Tom = bit 0 = 1) ---
            # Ocurren cuando hay ataque medio-grave resonante y poco brillo de caja
            is_tom = False
            if not is_snare and sc_rms < 0.036:
                if t1_rms > 0.068 and t1_rms > (sc_rms * 1.8):
                    mask |= 8   # Tom 1 Azul
                    is_tom = True
                elif t2_rms > 0.068 and t2_rms > (k_rms * 1.15):
                    mask |= 1   # Tom 2 Verde
                    is_tom = True

            # --- D. PLATOS: HI-HAT (AMARILLO = bit 2 = 4) vs CRASH (NARANJA = bit 4 = 16) ---
            # Si el baterista está en un redoble de toms, ambas manos están en los toms (sin plato)
            if not is_tom:
                is_crash = False
                # Crash: Ataque muy marcado de alta frecuencia (>4.8kHz) en tiempo fuerte o inicio de frase
                if cym_rms > 0.060 and cym_att > 1.95 and (t_slot - last_crash_t > 1400):
                    is_crash = True
                    last_crash_t = t_slot
                elif is_bar_downbeat and s == 0 and cym_rms > 0.040 and cym_att > 1.70 and (t_slot - last_crash_t > 2200):
                    is_crash = True
                    last_crash_t = t_slot

                if is_crash:
                    mask |= 16  # Crash Naranja
                else:
                    # Hi-Hat Amarillo en corcheas (s==0, s==2) durante el ritmo
                    if s in (0, 2):
                        if cym_rms > 0.016 or (mask & (32 | 2)):
                            mask |= 4  # Hi-Hat Amarillo
                    elif s in (1, 3) and cym_rms > 0.038 and cym_att > 1.55:
                        # Tap rápido de hi-hat en semicorchea
                        mask |= 4

            # --- E. ERGONOMÍA OFICIAL GUITAR HERO ---
            # Máximo 2 extremidades superiores (pads) + pedal bombo
            upper_pads = [p for p in (2, 4, 8, 16, 1) if (mask & p)]
            if len(upper_pads) > 2:
                to_keep = []
                if 2 in upper_pads: to_keep.append(2)             # Preservar Snare
                if 16 in upper_pads and len(to_keep) < 2: to_keep.append(16) # Preservar Crash
                if 4 in upper_pads and len(to_keep) < 2: to_keep.append(4)   # Preservar Hi-Hat
                for p in upper_pads:
                    if p not in to_keep and len(to_keep) < 2: to_keep.append(p)
                mask = (mask & 32)
                for p in to_keep: mask |= p

            if mask > 0:
                notes.append(Note(int(round(t_slot)), 63, mask, 0))

    return notes


# ==============================================================================
# 4. Transcripción de Bajo (Groove Monofónico y Rítmico)
# ==============================================================================

def transcribe_bass_track(audio: np.ndarray, sr: int, fretbars: list[int], bpm: float) -> list[Note]:
    """Transcribe bajo a notas rítmicas (corcheas y negras) con tono bien distribuido."""
    beat_ms = 60000.0 / bpm
    t0 = fretbars[0] if fretbars else 0
    total_dur_ms = (len(audio) / sr) * 1000.0
    num_beats = int((total_dur_ms - t0) / beat_ms)

    notes: list[Note] = []
    win_s = int(0.12 * sr)
    note_dur = int(beat_ms * 0.42)  # duración limpia de corchea (~200 a 300 ms)

    for b in range(num_beats):
        for sub in (0, 1):
            t_slot = t0 + b * beat_ms + sub * (beat_ms / 2.0)
            idx = int((t_slot / 1000.0) * sr)
            if idx + win_s >= len(audio):
                break

            chunk = audio[idx : idx + win_s]
            rms = float(np.sqrt(np.mean(chunk**2)))

            # Umbral de presencia del bajo
            if rms < 0.038:
                continue

            # Estimación de tono por autocorrelación (rango de bajo: 35Hz a 250Hz)
            corr = np.correlate(chunk, chunk, mode="full")
            corr = corr[len(corr) // 2 :]
            min_lag = max(2, int(sr / 250.0))
            max_lag = min(len(corr) - 1, int(sr / 35.0))
            peak_idx = min_lag + int(np.argmax(corr[min_lag:max_lag]))
            freq = sr / peak_idx if peak_idx > 0 else 0
            midi = int(round(69 + 12 * math.log2(freq / 440.0))) if freq > 30.0 else 36

            # Mapeo a los 5 trastes de Guitar Hero
            # 1=Verde (tónica grave C/D), 2=Rojo (E/F), 3=Amarillo (G/A), 4=Azul (B/C), 5=Naranja (registro agudo)
            if midi <= 37:
                fret = 1
            elif midi <= 40:
                fret = 2
            elif midi <= 44:
                fret = 3
            elif midi <= 47:
                fret = 4
            else:
                fret = 5

            mask = 1 << (fret - 1)
            notes.append(Note(int(round(t_slot)), note_dur, mask, 0x1F))

    return notes


# ==============================================================================
# 5. Transcripción de Guitarra (4 Reglas: Acordes de 2 Notas y Playability)
# ==============================================================================

def transcribe_guitar_track(audio: np.ndarray, sr: int, fretbars: list[int], bpm: float) -> list[Note]:
    """Transcribe guitarra aplicando las 4 reglas oficiales de Guitar Hero:

    1. Filtro de energía contra armónicos falsos.
    2. Acordes de exactamente 2 notas (power chords / tónica + quinta).
    3. Ventana dinámica para abarcar todos los trastes sin atascarse en Naranja.
    4. HOPOs limpios en notas contiguas y sin notas fantasma.
    """
    beat_ms = 60000.0 / bpm
    t0 = fretbars[0] if fretbars else 0
    total_dur_ms = (len(audio) / sr) * 1000.0
    num_beats = int((total_dur_ms - t0) / beat_ms)

    notes: list[Note] = []
    win_s = int(0.10 * sr)
    note_dur = int(beat_ms * 0.40)
    prev_fret = 1

    for b in range(num_beats):
        for sub in (0, 1):
            t_slot = t0 + b * beat_ms + sub * (beat_ms / 2.0)
            idx = int((t_slot / 1000.0) * sr)
            if idx + win_s >= len(audio):
                break

            chunk = audio[idx : idx + win_s]
            rms = float(np.sqrt(np.mean(chunk**2)))

            # Filtro 1: Descartar ruidos residuales débiles
            if rms < 0.038:
                continue

            # Estimación de tono (rango guitarra: 70Hz a 800Hz)
            corr = np.correlate(chunk, chunk, mode="full")
            corr = corr[len(corr) // 2 :]
            min_lag = max(2, int(sr / 800.0))
            max_lag = min(len(corr) - 1, int(sr / 70.0))
            peak_idx = min_lag + int(np.argmax(corr[min_lag:max_lag]))
            freq = sr / peak_idx if peak_idx > 0 else 0
            midi = int(round(69 + 12 * math.log2(freq / 440.0))) if freq > 60.0 else 48

            # Filtro 3: Mapeo de frecuencias a escala de 5 trastes
            if midi <= 49:
                fret = 1  # Verde
            elif midi <= 52:
                fret = 2  # Rojo
            elif midi <= 56:
                fret = 3  # Amarillo
            elif midi <= 59:
                fret = 4  # Azul
            else:
                fret = 5  # Naranja

            mask = 1 << (fret - 1)

            # Filtro 2: Acordes de 2 notas estrictos (power chords en tiempos fuertes)
            # Solo en el tiempo fuerte del compás (sub == 0) y cuando hay rasgueo enérgico (rms > 0.070)
            if rms > 0.070 and sub == 0:
                if fret <= 3:
                    mask |= (1 << (fret + 1))  # G+Y (5) o R+B (10) o Y+O (20)
                elif fret == 4:
                    mask |= (1 << 4)          # B+O (24)

            # Filtro 4: HOPOs en notas contiguas diferentes sin pausa larga
            if notes and (t_slot - notes[-1].time) <= (beat_ms * 0.55) and mask != notes[-1].mask and not (mask & (mask - 1)):
                mask |= 64  # bit 6 = HOPO

            prev_fret = fret
            notes.append(Note(int(round(t_slot)), note_dur, mask, 0x1F))

    return notes


# ==============================================================================
# 6. Transcripción de Vocales (Notas Melódicas y Frases Líricas)
# ==============================================================================

def transcribe_vocals_track(audio: np.ndarray, sr: int) -> tuple[list[tuple[int, int, int]], list[int]]:
    """Extrae notas vocales estables (time, length, pitch) y límites de frase lírica."""
    win_s = int(0.08 * sr)   # ventana de 80 ms
    step_ms = 50.0           # paso de 50 ms
    step_s = int(step_ms / 1000.0 * sr)

    raw_frames = []
    for i in range(0, len(audio) - win_s, step_s):
        chunk = audio[i : i + win_s]
        rms = float(np.sqrt(np.mean(chunk**2)))
        if rms > 0.040:
            corr = np.correlate(chunk, chunk, mode="full")
            corr = corr[len(corr) // 2 :]
            min_lag = max(2, int(sr / 650.0))
            max_lag = min(len(corr) - 1, int(sr / 80.0))
            peak_idx = min_lag + int(np.argmax(corr[min_lag:max_lag]))
            freq = sr / peak_idx if peak_idx > 0 else 0
            if 80.0 <= freq <= 650.0:
                midi = int(round(69 + 12 * math.log2(freq / 440.0)))
                t_ms = int(round((i / sr) * 1000.0))
                raw_frames.append((t_ms, midi))

    if not raw_frames:
        return [], []

    vocal_notes: list[tuple[int, int, int]] = []
    vocal_phrases: list[int] = []

    cur_start, cur_pitch = raw_frames[0]
    cur_end = cur_start + 50
    vocal_phrases.append(cur_start)

    for t_ms, p in raw_frames[1:]:
        gap = t_ms - cur_end
        if gap > 400:  # Pausa de respiración: nueva frase
            dur = cur_end - cur_start
            if dur >= 100:
                vocal_notes.append((cur_start, dur, cur_pitch))
            vocal_phrases.append(t_ms)
            cur_start = t_ms
            cur_pitch = p
            cur_end = t_ms + 50
        elif abs(p - cur_pitch) >= 2 or (t_ms - cur_start) > 1400:
            dur = cur_end - cur_start
            if dur >= 100:
                vocal_notes.append((cur_start, dur, cur_pitch))
            cur_start = t_ms
            cur_pitch = p
            cur_end = t_ms + 50
        else:
            cur_end = t_ms + 50

    if cur_end - cur_start >= 100:
        vocal_notes.append((cur_start, cur_end - cur_start, cur_pitch))

    return vocal_notes, vocal_phrases


# ==============================================================================
# 7. Derivación Oficial de Dificultades (Expert -> Hard, Medium, Easy, Beginner)
# ==============================================================================

def downscale_instrument_difficulty(expert_notes: list[Note], diff: str, is_drums: bool = False) -> list[Note]:
    """Deriva versiones jugables según las reglas canónicas de Guitar Hero."""
    if diff == "expert":
        return list(expert_notes)

    out: list[Note] = []

    if is_drums:
        for n in expert_notes:
            mask = n.mask & ~64

            if diff == "hard":
                # Quitar notas dobles ultra-rápidas si las hubiera
                if out and (n.time - out[-1].time) < 160:
                    continue
                out.append(Note(n.time, n.length, mask, 0))

            elif diff == "medium":
                # Ritmo base de negras y corcheas (mínimo 260 ms)
                if out and (n.time - out[-1].time) < 260:
                    continue
                # Simplificar a bombo, caja y charles básico
                sim_mask = 0
                if mask & 32: sim_mask |= 32
                if mask & 2:  sim_mask |= 2
                if mask & (4 | 8 | 16): sim_mask |= 4
                out.append(Note(n.time, n.length, sim_mask or 2, 0))

            elif diff == "easy":
                # Solo tiempos principales (mínimo 500 ms)
                if out and (n.time - out[-1].time) < 500:
                    continue
                # Bombo o caja por separado (sin impactos simultáneos)
                m = 2 if (mask & 2) else (32 if (mask & 32) else 4)
                out.append(Note(n.time, n.length, m, 0))

            elif diff == "beginner":
                # Un solo golpe en tiempos fuertes (~1000 ms)
                if out and (n.time - out[-1].time) < 1000:
                    continue
                out.append(Note(n.time, n.length, 2, 0))

    else:
        # Guitarra o Bajo
        for n in expert_notes:
            raw_mask = n.mask & 0x3F

            if diff == "hard":
                # Acordes de máximo 2 notas
                active = [i for i in range(5) if (raw_mask & (1 << i))]
                mask = raw_mask
                if len(active) > 2:
                    mask = (1 << active[0]) | (1 << active[1])
                out.append(Note(n.time, n.length, mask, 0x1F))

            elif diff == "medium":
                # Solo trastes Verde, Rojo, Amarillo y Azul (NO NARANJA)
                if raw_mask & 16:
                    raw_mask = (raw_mask & ~16) | 8
                # Sin notas pegadas a menos de 260 ms
                if out and (n.time - out[-1].time) < 260:
                    continue
                active = [i for i in range(4) if (raw_mask & (1 << i))]
                if len(active) > 2:
                    raw_mask = (1 << active[0]) | (1 << active[1])
                out.append(Note(n.time, n.length, raw_mask, 0x1F))

            elif diff == "easy":
                # Solo trastes Verde, Rojo y Amarillo. SIN ACORDES.
                if out and (n.time - out[-1].time) < 450:
                    continue
                active = [i for i in range(3) if (raw_mask & (1 << i))]
                if active:
                    m = 1 << active[0]
                elif raw_mask & (8 | 16):
                    m = 4  # Traste Amarillo
                else:
                    m = 1  # Traste Verde
                out.append(Note(n.time, max(0, n.length // 2), m, 0x1F))

            elif diff == "beginner":
                # Solo traste Verde en tiempos fuertes (~1000 ms)
                if out and (n.time - out[-1].time) < 1000:
                    continue
                out.append(Note(n.time, 0, 1, 0x1F))

    return out


# ==============================================================================
# 8. Star Power y Drum Fills
# ==============================================================================

def generate_star_power(notes: list[Note], fretbars: list[int]) -> list[tuple[int, int]]:
    """Genera frases de Star Power balanceadas cada ~8 compases."""
    if not notes or len(fretbars) < 8:
        return []

    stars: list[tuple[int, int]] = []
    step = 32  # 8 compases de 4 tiempos
    for bar_idx in range(4, len(fretbars) - 8, step):
        t_start = fretbars[bar_idx]
        t_end = fretbars[min(len(fretbars) - 1, bar_idx + 8)]
        has_notes = any(t_start <= n.time <= t_end for n in notes)
        if has_notes:
            stars.append((t_start, t_end - t_start))

    return stars


def generate_drum_fills(star_phrases: list[tuple[int, int]], fretbars: list[int]) -> list[tuple[int, int]]:
    """Inserta fills de batería justo antes de cada frase de Star Power."""
    fills: list[tuple[int, int]] = []
    for t_star, _ in star_phrases:
        idx = int(np.searchsorted(fretbars, t_star))
        if idx >= 4:
            fill_start = fretbars[idx - 4]
            fills.append((fill_start, t_star - fill_start))
    return fills


# ==============================================================================
# 9. Exportador Moonscraper .chart
# ==============================================================================

def export_to_chart_file(chart: Chart, song_name: str, out_path: str | Path, bpm: float = 120.0) -> Path:
    """Exporta el objeto Chart al formato estándar de Moonscraper (.chart en texto plano)."""
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)

    resolution = 192
    fretbars = chart.fretbars or [0, 500]
    t0 = fretbars[0] if fretbars else 0
    beat_ms = float(fretbars[1] - fretbars[0]) if len(fretbars) >= 2 else (60000.0 / bpm)
    bpm_raw = int(round(bpm * 1000))

    def ms_to_ticks(t_ms: int) -> int:
        return max(0, int(round(((t_ms - t0) / beat_ms) * resolution)))

    lines = [
        "[Song]",
        "{",
        f'  Name = "{song_name}"',
        f'  Artist = "DE Studio Auto-Chart"',
        f'  Charter = "Antigravity"',
        f"  Offset = 0",
        f"  Resolution = {resolution}",
        f"  Player2 = bass",
        f"  Difficulty = 0",
        f"  PreviewStart = 0",
        f"  PreviewEnd = 0",
        f'  Genre = "rock"',
        f'  MediaType = "cd"',
        "}",
        "[SyncTrack]",
        "{",
        f"  0 = TS 4",
        f"  0 = B {bpm_raw}",
        "}",
        "[Events]",
        "{",
        "}",
    ]

    diff_map = {
        "expert": "Expert",
        "hard": "Hard",
        "medium": "Medium",
        "easy": "Easy",
    }

    # 1. Guitarra
    for d_key, d_label in diff_map.items():
        g_notes = chart.notes.get(("guitar", d_key), [])
        if not g_notes:
            continue
        lines.append(f"[{d_label}Single]")
        lines.append("{")
        for n in g_notes:
            tick = ms_to_ticks(n.time)
            dur_tick = ms_to_ticks(n.length)
            mask = n.mask
            for f in range(5):
                if mask & (1 << f):
                    lines.append(f"  {tick} = N {f} {dur_tick}")
            if mask & 64:
                lines.append(f"  {tick} = N 5 0")
        lines.append("}")

    # 2. Bajo
    for d_key, d_label in diff_map.items():
        b_notes = chart.notes.get(("bass", d_key), [])
        if not b_notes:
            continue
        lines.append(f"[{d_label}DoubleBass]")
        lines.append("{")
        for n in b_notes:
            tick = ms_to_ticks(n.time)
            dur_tick = ms_to_ticks(n.length)
            mask = n.mask
            for f in range(5):
                if mask & (1 << f):
                    lines.append(f"  {tick} = N {f} {dur_tick}")
            if mask & 64:
                lines.append(f"  {tick} = N 5 0")
        lines.append("}")

    # 3. Batería
    for d_key, d_label in diff_map.items():
        dr_notes = chart.notes.get(("drums", d_key), [])
        if not dr_notes:
            continue
        lines.append(f"[{d_label}Drums]")
        lines.append("{")
        for n in dr_notes:
            tick = ms_to_ticks(n.time)
            mask = n.mask
            if mask & 32:
                lines.append(f"  {tick} = N 0 0")  # Kick pedal
            if mask & 2:
                lines.append(f"  {tick} = N 1 0")  # Red / Caja
            if mask & 4:
                lines.append(f"  {tick} = N 2 0")  # Yellow / Hi-hat
            if mask & 8:
                lines.append(f"  {tick} = N 3 0")  # Blue / Tom / Ride
            if mask & 16:
                lines.append(f"  {tick} = N 4 0")  # Orange / Crash
            if mask & 1:
                lines.append(f"  {tick} = N 5 0")  # Green / Tom suelo
        lines.append("}")

    # 4. Vocales
    if chart.vocals:
        lines.append("[ExpertVocals]")
        lines.append("{")
        for t_ms, l_ms, p in chart.vocals:
            tick = ms_to_ticks(t_ms)
            dur_tick = max(1, ms_to_ticks(l_ms))
            lines.append(f"  {tick} = N {p} {dur_tick}")
        lines.append("}")

    p.write_text("\n".join(lines), encoding="utf-8")
    return p


# ==============================================================================
# 10. Pipeline Principal de Auto-Chart
# ==============================================================================

def process_autochart(
    stems_dict: dict[str, str | Path],
    song_name: str,
    existing_fretbars: list[int] | None = None,
    bpm: float = 120.0,
    folder_hint: str = "",
) -> tuple[Chart, dict[str, Any]]:
    """Procesa los stems de audio y genera un objeto Chart completo con todas las dificultades."""
    ch = Chart(name=song_name.lower())
    stats: dict[str, Any] = {"instruments": {}, "vocals": 0, "phrases": 0, "bpm": bpm}

    # 1. Determinar Tempo Grid
    path_objs = {k: Path(str(v).strip().strip('"').strip("'")) for k, v in stems_dict.items() if v}
    if existing_fretbars and len(existing_fretbars) > 10:
        fretbars = existing_fretbars
        dt = (fretbars[10] - fretbars[0]) / 10.0
        final_bpm = round(60000.0 / dt, 2) if dt > 100 else bpm
    else:
        final_bpm, fretbars, _dur = build_accurate_tempo_grid(path_objs, hint_bpm=bpm, folder_hint=folder_hint)

    ch.fretbars = fretbars
    ch.timesig = [(0, 4, 4)]
    stats["bpm"] = final_bpm
    stats["fretbars_count"] = len(fretbars)

    # 2. Transcribir Batería
    if "drums" in path_objs:
        audio, sr = load_audio_mono(path_objs["drums"])
        expert_drums = transcribe_drums_track(audio, sr, fretbars, final_bpm)
        for diff in DIFFS_ALL:
            d_notes = downscale_instrument_difficulty(expert_drums, diff, is_drums=True)
            ch.notes[("drums", diff)] = d_notes
            ch.star[("drums", diff)] = generate_star_power(d_notes, fretbars)
        fills = generate_drum_fills(ch.star[("drums", "expert")], fretbars)
        for diff in DIFFS_ALL:
            ch.drumfill[diff] = fills
        stats["instruments"]["drums"] = len(expert_drums)

    # 3. Transcribir Guitarra
    if "guitar" in path_objs:
        audio, sr = load_audio_mono(path_objs["guitar"])
        expert_gtr = transcribe_guitar_track(audio, sr, fretbars, final_bpm)
        for diff in DIFFS_ALL:
            d_notes = downscale_instrument_difficulty(expert_gtr, diff, is_drums=False)
            ch.notes[("guitar", diff)] = d_notes
            ch.star[("guitar", diff)] = generate_star_power(d_notes, fretbars)
        stats["instruments"]["guitar"] = len(expert_gtr)

    # 4. Transcribir Bajo
    if "bass" in path_objs:
        audio, sr = load_audio_mono(path_objs["bass"])
        expert_bass = transcribe_bass_track(audio, sr, fretbars, final_bpm)
        for diff in DIFFS_ALL:
            d_notes = downscale_instrument_difficulty(expert_bass, diff, is_drums=False)
            ch.notes[("bass", diff)] = d_notes
            ch.star[("bass", diff)] = generate_star_power(d_notes, fretbars)
        stats["instruments"]["bass"] = len(expert_bass)

    # 5. Transcribir Vocales
    v_stem = path_objs.get("vocal") or path_objs.get("vocals")
    if v_stem:
        audio, sr = load_audio_mono(v_stem)
        vocals, phrases = transcribe_vocals_track(audio, sr)
        ch.vocals = vocals
        ch.vocal_phrases = phrases
        stats["vocals"] = len(vocals)
        stats["phrases"] = len(phrases)

    return ch, stats


def apply_chart_to_pak(song_id: str, chart: Chart) -> bytes:
    """Escribe el chart generado en formato .note dentro del PAK de la canción."""
    p = song_path(song_id)
    name = chart.name.lower()
    note_bytes = chart_to_note(chart)

    pak_bytes = p.read_bytes()
    ents, last, first = read_pak(dechnk(pak_bytes) if pak_bytes[:4] == b"CHNK" else pak_bytes)

    k_note = qbkey(f"songs{BS}{name}.note")
    found = False
    for e in ents:
        if e.fullname == k_note:
            e.data = note_bytes
            found = True
            break

    if not found and ents:
        ctx = ents[0].ctx
        ents.append(PakEntry(0, ctx, k_note, k_note, 0, 0, note_bytes, 128))

    # Guardar copia de seguridad
    backup_file = paths.BACKUPS / f"{p.stem}.autochart_backup"
    if not backup_file.exists():
        backup_file.write_bytes(pak_bytes)

    new_pak = write_pak(ents, header_area=first, last=last)
    if pak_bytes[:4] == b"CHNK":
        new_pak = chnk(new_pak)

    p.write_bytes(new_pak)
    return note_bytes
