#pragma once
// Asistente inicial de controles (Jugador 1): aparece al arrancar si el Jugador 1 no tiene
// ningun teclado o mando configurado y conectado en este PC (p. ej. primer inicio tras descargar
// un release). Permite identificar el dispositivo pulsando una tecla o boton, elegir instrumento
// y mapear las teclas usando la misma logica que Opciones > Controls.

#include <rex/ui/imgui_dialog.h>

#include <chrono>
#include <functional>
#include <string>
#include <vector>

#include "de/de_config.hpp"
#include "input/devices.hpp"

namespace rex {
class Runtime;
}

namespace re_wor::de {

class StartupControlsDialog final : public rex::ui::ImGuiDialog {
 public:
  StartupControlsDialog(rex::ui::ImGuiDrawer* drawer, rex::Runtime* runtime,
                        std::function<void()> on_done = {});
  ~StartupControlsDialog() override;

  // true si el Jugador 1 no tiene ningun teclado ni mando valido conectado (o REWOR_SETUP_CONTROLS=1).
  static bool NeedsSetup();
  // Abre el asistente (si se pasa on_done, se ejecuta justo al guardar para lanzar el juego).
  static void Open(rex::ui::ImGuiDrawer* drawer, rex::Runtime* runtime,
                   std::function<void()> on_done = {});
  static void CloseIfOpen();
  static bool IsOpen();
  static bool IsBlockingLaunch();

 protected:
  void OnDraw(ImGuiIO& io) override;

 private:
  using Clock = std::chrono::steady_clock;

  void RefreshDevices(bool force);
  void CancelAllWaits();
  void BeginIdentify();
  void BeginCapture(int action, bool append, bool guided);
  void PollWaits();
  void ApplyAndClose();
  void CancelAndClose();

  rex::Runtime* runtime_ = nullptr;
  std::function<void()> on_done_;
  bool blocking_input_ = false;
  bool es_ = true;

  PlayerSlotConfig draft_{};
  Instrument inst_ = Instrument::kGuitar;

  std::vector<re_wor::input::KeyboardInfo> keyboards_;
  std::vector<re_wor::input::PadInfo> pads_;
  std::vector<re_wor::input::MicInfo> mics_;
  double devices_listed_at_ = -100.0;

  bool identifying_ = false;
  int capturing_action_ = -1;
  bool capture_append_ = false;
  bool guided_mapping_ = false;
  Clock::time_point wait_until_{};

  std::string notice_;
  bool notice_is_warn_ = false;
};

}  // namespace re_wor::de
