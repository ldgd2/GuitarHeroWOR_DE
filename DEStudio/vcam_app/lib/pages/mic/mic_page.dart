// Modo microfono: usa el giroscopio y acelerometro del telefono como microfono fisico del cantante.
//   1) Calibracion en el piso: deja el telefono boca arriba y quieto 2 s en el suelo para medir la gravedad,
//      el sesgo del giroscopio y fijar el plano del piso en el servidor.
//   2) Al alzarlo: detecta automaticamente que salio del piso y le entrega el microfono al cantante en su mano,
//      transmitiendo la orientacion 3D del giroscopio a 50 Hz incluso mientras la camara del PC captura el cuerpo.
import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:sensors_plus/sensors_plus.dart';

import '../../app/theme.dart';
import '../../core/format.dart';
import '../../core/quat.dart';
import '../../net/editor_link.dart';
import '../../widgets/record_button.dart';
import '../../widgets/status.dart';

enum _MicStage { waitingFlat, calibrating, ready }

class MicPage extends StatefulWidget {
  const MicPage({super.key, required this.link});
  final EditorLink link;
  @override
  State<MicPage> createState() => _MicPageState();
}

class _MicPageState extends State<MicPage> {
  static const double _calDuration = 2.0;
  // Mapeo telefono -> hueso 125 del microfono en WoR (+X capsula = +Y arriba del telefono, +Y = +Z pantalla, +Z = +X derecha)
  static final Quat _phoneToMic = Quat(0.5, 0.5, 0.5, 0.5);

  EditorLink get link => widget.link;

  _MicStage stage = _MicStage.waitingFlat;
  String hand = 'auto'; // 'auto' | 'R' | 'L'
  bool held = false;
  bool? manualHold; // null = deteccion automatica desde el piso; true/false = forzado manual
  bool wasRec = false;

  // sensores en vivo
  double gx = 0, gy = 0, gz = 0;
  double ax = 0, ay = 0, az = 9.81;
  double ux = 0, uy = 0, uz = 0;
  double gyroMag = 0, linMag = 0;
  bool isFlatNow = false, isStillNow = false;

  // calibracion del piso
  double calElapsed = 0;
  int calSamples = 0;
  double sumGx = 0, sumGy = 0, sumGz = 0;
  double sumAx = 0, sumAy = 0, sumAz = 0;
  double biasX = 0, biasY = 0, biasZ = 0;
  double gMag = 9.81;
  List<double> floorNormal = [0, 0, 1];

  // seguimiento 3D tras calibrar
  Quat qWorld = Quat();
  double yawOffset = 0;
  double heightM = 0;
  double velY = 0;
  double tiltDeg = 0;
  double flatStillSec = 0;
  double tiltedSec = 0;
  List<double> capDir = [0, 1, 0];

  DateTime? _lastGyroAt;
  DateTime? _lastLinAt;
  DateTime _lastUiAt = DateTime.fromMillisecondsSinceEpoch(0);
  DateTime _lastCalMsgAt = DateTime.fromMillisecondsSinceEpoch(0);

  final _subs = <StreamSubscription>[];
  Timer? _tick;

  @override
  void initState() {
    super.initState();
    link.addListener(_onLink);
    link.send({'type': 'micmode', 'on': true});
    link.send({'type': 'miccal', 'state': 'waiting', 'prog': 0.0});
    _subs.add(gyroscopeEventStream(samplingPeriod: SensorInterval.gameInterval).listen(_onGyro));
    _subs.add(accelerometerEventStream(samplingPeriod: SensorInterval.gameInterval).listen(_onAccel));
    _subs.add(userAccelerometerEventStream(samplingPeriod: SensorInterval.gameInterval).listen(_onUserAccel));
    _tick = Timer.periodic(const Duration(milliseconds: 20), (_) => _onTick());
  }

  @override
  void dispose() {
    link.removeListener(_onLink);
    for (final s in _subs) {
      s.cancel();
    }
    _tick?.cancel();
    link.send({'type': 'micmode', 'on': false});
    super.dispose();
  }

  void _onLink() {
    if (link.capRec != wasRec) {
      wasRec = link.capRec;
      HapticFeedback.heavyImpact();
    }
    if (mounted) setState(() {});
  }

  void _resetCalibration() {
    HapticFeedback.selectionClick();
    setState(() {
      stage = _MicStage.waitingFlat;
      calElapsed = 0;
      calSamples = 0;
      sumGx = sumGy = sumGz = 0;
      sumAx = sumAy = sumAz = 0;
      held = false;
      manualHold = null;
      heightM = 0;
      velY = 0;
      tiltDeg = 0;
      flatStillSec = 0;
      tiltedSec = 0;
      yawOffset = 0;
    });
    link.send({'type': 'miccal', 'state': 'waiting', 'prog': 0.0});
  }

  void _centerForward() {
    if (stage != _MicStage.ready) return;
    HapticFeedback.selectionClick();
    final qMicRaw = qWorld.mul(_phoneToMic);
    final capW = qMicRaw.rotate(1, 0, 0);
    // Alinea la capsula horizontalmente hacia la boca del cantante (-Z)
    final horiz = math.sqrt(capW[0] * capW[0] + capW[2] * capW[2]);
    if (horiz > 0.15) {
      setState(() {
        yawOffset = math.atan2(capW[0], -capW[2]);
      });
    }
  }

  // Cuaternion minimo que gira el vector unitario a hacia b
  static Quat _quatFromTo(List<double> a, List<double> b) {
    final dot = (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]).clamp(-1.0, 1.0);
    if (dot > 0.99999) return Quat();
    if (dot < -0.99999) {
      return Quat(1, 0, 0, 0);
    }
    final cx = a[1] * b[2] - a[2] * b[1];
    final cy = a[2] * b[0] - a[0] * b[2];
    final cz = a[0] * b[1] - a[1] * b[0];
    final q = Quat(cx, cy, cz, 1.0 + dot);
    q.normalize();
    return q;
  }

  void _onAccel(AccelerometerEvent e) {
    ax = e.x;
    ay = e.y;
    az = e.z;
    final mag = math.sqrt(ax * ax + ay * ay + az * az);
    isFlatNow = mag > 7.5 && mag < 12.2 && (az.abs() / math.max(1e-3, mag)) > 0.90;

    if (stage == _MicStage.ready && (mag - gMag).abs() < 1.8 && mag > 1.0) {
      // Filtro complementario con gravedad: elimina la deriva en cabeceo y alabeo
      final upW = qWorld.rotate(ax / mag, ay / mag, az / mag);
      final qCorr = _quatFromTo(upW, [0, 1, 0]);
      final step = Quat().slerpTo(qCorr, 0.035);
      qWorld = step.mul(qWorld);
      qWorld.normalize();
    }
  }

  void _onUserAccel(UserAccelerometerEvent e) {
    final now = e.timestamp;
    final dt = _lastLinAt == null ? 0.0 : now.difference(_lastLinAt!).inMicroseconds / 1e6;
    _lastLinAt = now;
    ux = e.x;
    uy = e.y;
    uz = e.z;
    linMag = math.sqrt(ux * ux + uy * uy + uz * uz);
    isStillNow = gyroMag < 0.22 && linMag < 0.55;

    if (stage != _MicStage.ready || dt <= 0 || dt > 0.1) return;

    final linW = qWorld.rotate(ux, uy, uz);
    final ayW = linW[1];
    final effAy = ayW.abs() > 0.20 ? ayW : 0.0;
    velY += effAy * dt;
    velY *= math.exp(-dt / 0.40);
    if (effAy == 0 && velY.abs() < 0.03) velY = 0;

    heightM = (heightM + velY * dt).clamp(0.0, 2.2);

    // Deteccion de alzado / vuelta al piso con histeresis
    if (tiltDeg < 15.0 && isStillNow) {
      flatStillSec += dt;
      tiltedSec = 0;
      if (flatStillSec > 0.35) {
        heightM *= math.exp(-dt / 0.15);
        if (heightM < 0.01) heightM = 0;
        velY = 0;
      }
    } else {
      flatStillSec = 0;
      if (tiltDeg > 22.0) {
        tiltedSec += dt;
      } else {
        tiltedSec = 0;
      }
    }

    if (manualHold == null) {
      if (!held) {
        final lifted = heightM > 0.14 ||
            tiltedSec > 0.12 ||
            (tiltDeg > 16.0 && (gyroMag > 0.85 || ayW > 1.3));
        if (lifted) {
          held = true;
          final minH = 0.35 * math.sin((tiltDeg.clamp(0, 90)) * math.pi / 180.0);
          if (heightM < minH) heightM = minH;
          HapticFeedback.mediumImpact();
        }
      } else {
        // Solo vuelve al piso si se apoya plano y quieto durante 0.75 s
        if (flatStillSec > 0.75) {
          held = false;
          heightM = 0;
          velY = 0;
          HapticFeedback.lightImpact();
        } else if (tiltDeg > 22.0 && heightM < 0.25) {
          heightM = 0.25;
        }
      }
    }
  }

  void _onGyro(GyroscopeEvent e) {
    final now = e.timestamp;
    final dt = _lastGyroAt == null ? 0.0 : now.difference(_lastGyroAt!).inMicroseconds / 1e6;
    _lastGyroAt = now;
    gx = e.x;
    gy = e.y;
    gz = e.z;
    gyroMag = math.sqrt(gx * gx + gy * gy + gz * gz);
    isStillNow = gyroMag < 0.22 && linMag < 0.55;
    if (dt <= 0 || dt > 0.1) return;

    if (stage != _MicStage.ready) {
      if (isFlatNow && isStillNow) {
        stage = _MicStage.calibrating;
        calElapsed += dt;
        calSamples++;
        sumGx += gx;
        sumGy += gy;
        sumGz += gz;
        sumAx += ax;
        sumAy += ay;
        sumAz += az;
        final prog = (calElapsed / _calDuration).clamp(0.0, 1.0);
        if (DateTime.now().difference(_lastCalMsgAt).inMilliseconds > 100) {
          _lastCalMsgAt = DateTime.now();
          link.send({'type': 'miccal', 'state': 'calibrating', 'prog': double.parse(prog.toStringAsFixed(2))});
        }
        if (calElapsed >= _calDuration && calSamples >= 15) {
          _finishCalibration();
        }
      } else if (stage == _MicStage.calibrating) {
        // Si se movio antes de terminar, reinicia suave
        calElapsed = math.max(0, calElapsed - dt * 2.5);
        if (calElapsed <= 0.01) {
          stage = _MicStage.waitingFlat;
          calSamples = 0;
          sumGx = sumGy = sumGz = 0;
          sumAx = sumAy = sumAz = 0;
        }
      }
      return;
    }

    final wx = gx - biasX;
    final wy = gy - biasY;
    final wz = gz - biasZ;
    qWorld = qWorld.mul(Quat.fromRotVec(wx * dt, wy * dt, wz * dt));
    qWorld.normalize();

    final upW = qWorld.rotate(floorNormal[0], floorNormal[1], floorNormal[2]);
    tiltDeg = math.acos(upW[1].clamp(-1.0, 1.0)) * 180.0 / math.pi;
  }

  void _finishCalibration() {
    final n = math.max(1, calSamples).toDouble();
    biasX = sumGx / n;
    biasY = sumGy / n;
    biasZ = sumGz / n;
    final fgx = sumAx / n;
    final fgy = sumAy / n;
    final fgz = sumAz / n;
    gMag = math.sqrt(fgx * fgx + fgy * fgy + fgz * fgz);
    if (gMag < 1.0) gMag = 9.81;
    floorNormal = [fgx / gMag, fgy / gMag, fgz / gMag];

    // Base inicial en el piso: pantalla arriba (+Z_phone -> +Y_world, +Y_phone -> +Z_world)
    final qFloor0 = floorNormal[2] >= 0
        ? Quat(0.0, 0.70710678, 0.70710678, 0.0)
        : Quat(0.70710678, 0.0, 0.0, 0.70710678);
    final nW = qFloor0.rotate(floorNormal[0], floorNormal[1], floorNormal[2]);
    final qTilt = _quatFromTo(nW, [0, 1, 0]);
    qWorld = qTilt.mul(qFloor0);
    qWorld.normalize();

    yawOffset = 0;
    heightM = 0;
    velY = 0;
    tiltDeg = 0;
    flatStillSec = 0;
    tiltedSec = 0;
    held = false;
    manualHold = null;
    stage = _MicStage.ready;
    HapticFeedback.heavyImpact();

    link.send({
      'type': 'miccal',
      'state': 'done',
      'prog': 1.0,
      'floor': {
        'g': [fgx, fgy, fgz],
        'bias': [biasX, biasY, biasZ],
        'gMag': gMag,
      },
    });
    if (mounted) setState(() {});
  }

  Quat _currentMicQuat() {
    final q = Quat.yaw(yawOffset).mul(qWorld).mul(_phoneToMic);
    q.normalize();
    return q;
  }

  void _onTick() {
    final effectiveHeld = manualHold ?? held;
    if (stage == _MicStage.ready) {
      final qMic = _currentMicQuat();
      capDir = qMic.rotate(1, 0, 0);
      link.send({
        'type': 'mic',
        'cal': true,
        'held': effectiveHeld,
        'hand': hand,
        'h': double.parse(heightM.toStringAsFixed(3)),
        'tilt': double.parse(tiltDeg.toStringAsFixed(1)),
        'q': [
          double.parse(qMic.x.toStringAsFixed(5)),
          double.parse(qMic.y.toStringAsFixed(5)),
          double.parse(qMic.z.toStringAsFixed(5)),
          double.parse(qMic.w.toStringAsFixed(5)),
        ],
      });
    }
    final now = DateTime.now();
    if (mounted && now.difference(_lastUiAt).inMilliseconds >= 50) {
      _lastUiAt = now;
      setState(() {});
    }
  }

  void _toggleRec() {
    HapticFeedback.mediumImpact();
    link.send({'type': 'micrec', 'on': !link.capRec});
  }

  @override
  Widget build(BuildContext context) {
    final effectiveHeld = manualHold ?? held;
    final calProg = (calElapsed / _calDuration).clamp(0.0, 1.0);
    final stageColor = stage != _MicStage.ready
        ? kAccent
        : (effectiveHeld ? kOk : Colors.white70);

    return Row(children: [
      Expanded(
        child: Container(
          color: kBg,
          padding: const EdgeInsets.all(16),
          child: Column(children: [
            // Barra superior de estado
            Row(children: [
              StatusDot(link.editorOn ? kOk : kAccent),
              const SizedBox(width: 8),
              Text(
                link.editorOn ? 'Editor conectado' : 'Esperando al editor',
                style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
              ),
              const SizedBox(width: 10),
              InfoChip(
                stage != _MicStage.ready
                    ? 'Sin calibrar piso'
                    : (effectiveHeld ? 'En la mano' : 'En el piso (pie)'),
                stage != _MicStage.ready
                    ? Icons.layers_outlined
                    : (effectiveHeld ? Icons.mic : Icons.mic_none),
                color: stageColor,
              ),
              const Spacer(),
              if (stage == _MicStage.ready) ...[
                TextButton.icon(
                  onPressed: _centerForward,
                  icon: const Icon(Icons.my_location, size: 16),
                  label: const Text('Centrar frente'),
                ),
                const SizedBox(width: 6),
                OutlinedButton.icon(
                  onPressed: _resetCalibration,
                  icon: const Icon(Icons.restart_alt, size: 16),
                  label: const Text('Recalibrar piso'),
                ),
              ],
            ]),
            const SizedBox(height: 12),

            // Zona central: guia de calibracion o visualizador 3D en vivo
            Expanded(
              child: stage != _MicStage.ready
                  ? _buildCalibrationView(calProg)
                  : _buildLiveView(effectiveHeld),
            ),
          ]),
        ),
      ),

      // Barra lateral derecha: mano, forzar y grabar
      Container(
        width: 146,
        color: kPanel,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 14),
        child: Column(children: [
          Text(
            fmtTime(link.songT),
            style: const TextStyle(fontFamily: 'monospace', fontSize: 16, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 2),
          Text(
            link.capRec ? 'GRABANDO' : (link.playing ? 'REPRODUCIENDO' : 'LISTO'),
            style: TextStyle(
              fontSize: 10,
              fontWeight: FontWeight.w700,
              color: link.capRec ? kRec : kMuted,
            ),
          ),
          const SizedBox(height: 12),
          const Text('Mano', style: TextStyle(fontSize: 11, color: kMuted)),
          const SizedBox(height: 6),
          Row(children: [
            _handChip('Auto', 'auto'),
            const SizedBox(width: 4),
            _handChip('Izq', 'L'),
            const SizedBox(width: 4),
            _handChip('Der', 'R'),
          ]),
          const Spacer(),
          if (stage == _MicStage.ready) ...[
            SizedBox(
              width: double.infinity,
              child: OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                  foregroundColor: manualHold != null ? kAccent : Colors.white70,
                  side: BorderSide(color: manualHold != null ? kAccent : kLine),
                ),
                onPressed: () {
                  HapticFeedback.selectionClick();
                  setState(() {
                    if (manualHold == null) {
                      manualHold = !held;
                    } else if (manualHold == true) {
                      manualHold = false;
                    } else {
                      manualHold = null;
                    }
                  });
                },
                icon: Icon(
                  manualHold == null
                      ? Icons.auto_awesome
                      : (manualHold! ? Icons.pan_tool_alt : Icons.vertical_align_bottom),
                  size: 15,
                ),
                label: Text(
                  manualHold == null ? 'Auto piso' : (manualHold! ? 'Forzar mano' : 'Forzar pie'),
                  style: const TextStyle(fontSize: 11),
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],
          RecordButton(
            rec: link.capRec,
            size: 74,
            enabled: link.editorOn,
            onTap: _toggleRec,
          ),
          const SizedBox(height: 6),
          Text(
            link.capRec ? 'Parar toma' : 'Grabar cuerpo',
            style: const TextStyle(fontSize: 11, color: kMuted),
          ),
        ]),
      ),
    ]);
  }

  Widget _handChip(String label, String value) {
    final active = hand == value;
    return Expanded(
      child: GestureDetector(
        onTap: () {
          HapticFeedback.selectionClick();
          setState(() => hand = value);
        },
        child: Container(
          padding: const EdgeInsets.symmetric(vertical: 6),
          decoration: BoxDecoration(
            color: active ? kAccent : kPanel2,
            borderRadius: BorderRadius.circular(5),
            border: Border.all(color: active ? kAccent : kLine),
          ),
          alignment: Alignment.center,
          child: Text(
            label,
            style: TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w700,
              color: active ? Colors.black : Colors.white70,
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildCalibrationView(double prog) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: kPanel,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: kLine),
      ),
      padding: const EdgeInsets.all(20),
      child: Row(children: [
        SizedBox(
          width: 140,
          height: 140,
          child: Stack(alignment: Alignment.center, children: [
            SizedBox(
              width: 128,
              height: 128,
              child: CircularProgressIndicator(
                value: stage == _MicStage.calibrating ? prog : 0,
                strokeWidth: 8,
                backgroundColor: kLine,
                color: kAccent,
              ),
            ),
            Column(mainAxisSize: MainAxisSize.min, children: [
              Icon(
                stage == _MicStage.calibrating ? Icons.sensors : Icons.stay_current_landscape,
                size: 38,
                color: stage == _MicStage.calibrating ? kAccent : Colors.white70,
              ),
              const SizedBox(height: 4),
              Text(
                stage == _MicStage.calibrating ? '${(prog * 100).round()}%' : 'Piso',
                style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16),
              ),
            ]),
          ]),
        ),
        const SizedBox(width: 24),
        Expanded(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                stage == _MicStage.calibrating
                    ? 'Midiendo el piso... no lo muevas'
                    : 'Pon el telefono en el piso',
                style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              const Text(
                'Dejalo boca arriba y quieto 2 segundos sobre el suelo. El servidor guardara la altura del piso y la orientacion del espacio. Despues podras alzarlo y el artista tendra el microfono en la mano.',
                style: TextStyle(color: kMuted, fontSize: 13, height: 1.35),
              ),
              const SizedBox(height: 14),
              Wrap(spacing: 8, runSpacing: 8, children: [
                InfoChip(
                  isFlatNow ? 'Plano en el piso' : 'Apoyalo plano',
                  isFlatNow ? Icons.check_circle_outline : Icons.screen_rotation,
                  color: isFlatNow ? kOk : kAccent,
                ),
                InfoChip(
                  isStillNow ? 'Quieto' : 'Mantenlo quieto',
                  isStillNow ? Icons.check_circle_outline : Icons.vibration,
                  color: isStillNow ? kOk : kAccent,
                ),
              ]),
            ],
          ),
        ),
      ]),
    );
  }

  Widget _buildLiveView(bool effectiveHeld) {
    final cm = (heightM * 100).round();
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: kPanel,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: effectiveHeld ? kOk.withValues(alpha: 0.55) : kLine),
      ),
      padding: const EdgeInsets.all(16),
      child: Row(children: [
        Expanded(
          flex: 5,
          child: CustomPaint(
            painter: _MicGizmoPainter(
              held: effectiveHeld,
              capDir: capDir,
              heightM: heightM,
            ),
            child: const SizedBox.expand(),
          ),
        ),
        const SizedBox(width: 16),
        Expanded(
          flex: 6,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(children: [
                Icon(
                  effectiveHeld ? Icons.mic : Icons.mic_none,
                  size: 30,
                  color: effectiveHeld ? kOk : kAccent,
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    effectiveHeld ? 'Microfono en la mano' : 'En el piso (en el pie)',
                    style: TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.w700,
                      color: effectiveHeld ? kOk : Colors.white,
                    ),
                  ),
                ),
              ]),
              const SizedBox(height: 8),
              Text(
                effectiveHeld
                    ? 'El cantante tiene el microfono en la mano y sigue el giro del telefono en vivo. Apoyalo plano en el piso para devolverlo al pie.'
                    : 'Espacio del piso calibrado. Alza el telefono cuando quieras que el artista tome el microfono.',
                style: const TextStyle(color: kMuted, fontSize: 13, height: 1.35),
              ),
              const SizedBox(height: 14),
              Wrap(spacing: 8, runSpacing: 8, children: [
                InfoChip('Altura ~$cm cm', Icons.height, color: effectiveHeld ? kOk : Colors.white70),
                InfoChip('Inclinacion ${tiltDeg.round()}°', Icons.screen_rotation_alt, color: Colors.white70),
                InfoChip(
                  hand == 'auto' ? 'Mano auto' : (hand == 'R' ? 'Mano derecha' : 'Mano izquierda'),
                  Icons.front_hand_outlined,
                  color: kAccent,
                ),
              ]),
            ],
          ),
        ),
      ]),
    );
  }
}

// Dibuja el plano del piso calibrado, la altura y la direccion actual de la capsula del microfono
class _MicGizmoPainter extends CustomPainter {
  _MicGizmoPainter({required this.held, required this.capDir, required this.heightM});
  final bool held;
  final List<double> capDir;
  final double heightM;

  @override
  void paint(Canvas canvas, Size size) {
    final cx = size.width * 0.5;
    final floorY = size.height * 0.80;
    final r = math.min(size.width, size.height) * 0.34;

    // Plano del piso (elipse en perspectiva)
    final floorPaint = Paint()
      ..color = kLine
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5;
    final floorRect = Rect.fromCenter(center: Offset(cx, floorY), width: r * 2.1, height: r * 0.62);
    canvas.drawOval(floorRect, floorPaint);
    canvas.drawLine(Offset(cx - r, floorY), Offset(cx + r, floorY), floorPaint..color = kLine.withValues(alpha: 0.5));

    // Altura desde el piso
    final liftPx = (held ? math.max(0.28, heightM) : 0.0).clamp(0.0, 1.4) / 1.4 * (size.height * 0.44);
    final micBase = Offset(cx, floorY - liftPx);

    if (liftPx > 4) {
      final stem = Paint()
        ..color = kOk.withValues(alpha: 0.45)
        ..strokeWidth = 2;
      canvas.drawLine(Offset(cx, floorY), micBase, stem);
      canvas.drawCircle(Offset(cx, floorY), 4, Paint()..color = kOk.withValues(alpha: 0.6));
    }

    // Direccion 3D de la capsula proyectada (x = izq/der, y = arriba, z = profundidad)
    final dx = -capDir[0] * r * 0.85;
    final dy = -capDir[1] * r * 0.85 + capDir[2] * r * 0.25;
    final tip = Offset(micBase.dx + dx, micBase.dy + dy);
    final tail = Offset(micBase.dx - dx * 0.45, micBase.dy - dy * 0.45);

    // Cuerpo del microfono
    final bodyPaint = Paint()
      ..color = held ? Colors.white : kMuted
      ..strokeWidth = 7
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(tail, tip, bodyPaint);

    // Capsula del microfono
    canvas.drawCircle(
      tip,
      10,
      Paint()..color = held ? kOk : kAccent,
    );
    canvas.drawCircle(
      tip,
      10,
      Paint()
        ..color = Colors.black45
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5,
    );
  }

  @override
  bool shouldRepaint(covariant _MicGizmoPainter old) =>
      old.held != held || old.heightM != heightM || old.capDir[0] != capDir[0] || old.capDir[1] != capDir[1] || old.capDir[2] != capDir[2];
}
