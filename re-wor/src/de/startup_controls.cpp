#include "de/startup_controls.hpp"

#include <imgui.h>
#include <rex/input/input_system.h>
#include <rex/runtime.h>

#include <algorithm>
#include <cstdlib>
#include <cstring>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include "core/crash_handler.hpp"
#include "de/de_panel.hpp"
#include "input/input_factory.hpp"
#include "input/key_names.hpp"
#include "input/keyboard_guitar_driver.hpp"
#include "input/mic_capture.hpp"

namespace re_wor::de {

namespace {

StartupControlsDialog* g_startup_dialog = nullptr;

const ImVec4 kFretColors[5] = {
    ImVec4(0.18f, 0.85f, 0.25f, 1.0f),  // Verde
    ImVec4(0.95f, 0.22f, 0.22f, 1.0f),  // Rojo
    ImVec4(0.95f, 0.85f, 0.15f, 1.0f),  // Amarillo
    ImVec4(0.22f, 0.55f, 1.00f, 1.0f),  // Azul
    ImVec4(1.00f, 0.52f, 0.12f, 1.0f),  // Naranja
};

const ImVec4 kDrumColors[6] = {
    ImVec4(0.95f, 0.22f, 0.22f, 1.0f),  // Pad rojo
    ImVec4(0.95f, 0.85f, 0.15f, 1.0f),  // Platillo amarillo
    ImVec4(0.22f, 0.55f, 1.00f, 1.0f),  // Pad azul
    ImVec4(1.00f, 0.52f, 0.12f, 1.0f),  // Platillo naranja
    ImVec4(0.18f, 0.85f, 0.25f, 1.0f),  // Pad verde
    ImVec4(0.75f, 0.55f, 1.00f, 1.0f),  // Pedal
};

struct ActionLabel {
  const char* es;
  const char* en;
};

const ActionLabel kGuitarLabels[] = {
    {"Traste verde", "Green fret"},       {"Traste rojo", "Red fret"},          {"Traste amarillo", "Yellow fret"},
    {"Traste azul", "Blue fret"},         {"Traste naranja", "Orange fret"},    {"Rasgueo arriba", "Strum up"},
    {"Rasgueo abajo", "Strum down"},      {"Start / Pausa", "Start / Pause"},   {"Star Power", "Star Power"},
    {"Palanca (whammy)", "Whammy"},       {"Inclinacion (tilt)", "Tilt"},       {"Menu izquierda", "Menu left"},
    {"Menu derecha", "Menu right"},
};
const ActionLabel kDrumLabels[] = {
    {"Pad rojo", "Red pad"},              {"Platillo amarillo", "Yellow cymbal"}, {"Pad azul", "Blue pad"},
    {"Platillo naranja", "Orange cymbal"}, {"Pad verde", "Green pad"},            {"Pedal (bombo)", "Kick pedal"},
    {"Start / Pausa", "Start / Pause"},   {"Star Power", "Star Power"},           {"Menu arriba", "Menu up"},
    {"Menu abajo", "Menu down"},          {"Menu izquierda", "Menu left"},        {"Menu derecha", "Menu right"},
};
const ActionLabel kPadLabels[] = {
    {"A (aceptar)", "A (accept)"}, {"B (atras)", "B (back)"}, {"X", "X"},          {"Y", "Y"},
    {"Start", "Start"},            {"Back", "Back"},          {"Arriba", "Up"},    {"Abajo", "Down"},
    {"Izquierda", "Left"},         {"Derecha", "Right"},      {"LB", "LB"},        {"RB", "RB"},
};
static_assert(sizeof(kGuitarLabels) / sizeof(kGuitarLabels[0]) == static_cast<size_t>(GuitarAction::kCount));
static_assert(sizeof(kDrumLabels) / sizeof(kDrumLabels[0]) == static_cast<size_t>(DrumAction::kCount));
static_assert(sizeof(kPadLabels) / sizeof(kPadLabels[0]) == static_cast<size_t>(PadAction::kCount));

std::string* KeysFor(PlayerSlotConfig& p, Instrument inst, int* count, const ActionLabel** labels) {
  if (inst == Instrument::kDrums) {
    *count = static_cast<int>(DrumAction::kCount);
    *labels = kDrumLabels;
    return p.drum_keys;
  }
  if (inst == Instrument::kVocals) {
    *count = static_cast<int>(PadAction::kCount);
    *labels = kPadLabels;
    return p.pad_keys;
  }
  *count = static_cast<int>(GuitarAction::kCount);
  *labels = kGuitarLabels;
  return p.guitar_keys;
}

std::vector<std::string> SplitKeys(const std::string& s) {
  std::vector<std::string> out;
  size_t a = 0;
  while (a <= s.size()) {
    const size_t b = s.find(',', a);
    std::string k = s.substr(a, b == std::string::npos ? std::string::npos : b - a);
    while (!k.empty() && k.front() == ' ') k.erase(k.begin());
    while (!k.empty() && k.back() == ' ') k.pop_back();
    if (!k.empty()) out.push_back(k);
    if (b == std::string::npos) break;
    a = b + 1;
  }
  return out;
}

std::string JoinKeys(const std::vector<std::string>& v) {
  std::string s;
  for (size_t i = 0; i < v.size(); i++) s += (i ? "," : "") + v[i];
  return s;
}

bool IsAnyKeyInListDown(const std::string& list) {
#ifdef _WIN32
  for (uint16_t vk : re_wor::input::ParseKeyList(list)) {
    if (vk > 0 && vk < 256 && (GetAsyncKeyState(vk) & 0x8000) != 0) return true;
  }
#else
  (void)list;
#endif
  return false;
}

bool PlayerOneKeyboardConnected(const PlayerSlotConfig& p, const std::vector<re_wor::input::KeyboardInfo>& kbs) {
  if (p.keyboard.empty() && p.keyboard_name.empty()) return false;
  if (p.keyboard == "*") return true;
  for (const auto& kb : kbs) {
    if (re_wor::input::KeyboardsMatch(p.keyboard, kb.path, p.keyboard_name)) return true;
  }
  return false;
}

bool PlayerOnePadConnected(const PlayerSlotConfig& p, const std::vector<re_wor::input::PadInfo>& pads) {
  if (p.pad.empty() && p.pad_name.empty()) return false;
  for (const auto& pad : pads) {
    if (!p.pad.empty() && (pad.guid == p.pad || pad.name == p.pad)) return true;
    if (!p.pad_name.empty() && pad.name == p.pad_name) return true;
  }
  return false;
}

void DrawPill(const char* label, bool on, const ImVec4& color) {
  ImVec4 bg = on ? color : ImVec4(color.x * 0.22f, color.y * 0.22f, color.z * 0.22f, 1.0f);
  ImGui::PushStyleColor(ImGuiCol_Button, bg);
  ImGui::PushStyleColor(ImGuiCol_ButtonHovered, bg);
  ImGui::PushStyleColor(ImGuiCol_ButtonActive, bg);
  ImGui::PushStyleColor(ImGuiCol_Text, on ? ImVec4(0.05f, 0.05f, 0.05f, 1.0f) : ImVec4(0.85f, 0.85f, 0.85f, 1.0f));
  ImGui::SmallButton(label);
  ImGui::PopStyleColor(4);
}

}  // namespace

bool StartupControlsDialog::NeedsSetup() {
  if (const char* env = std::getenv("REWOR_SETUP_CONTROLS")) {
    if (std::strcmp(env, "1") == 0 || std::strcmp(env, "true") == 0) return true;
    if (std::strcmp(env, "0") == 0 || std::strcmp(env, "false") == 0) return false;
  }
  PlayerSlotConfig p0;
  {
    std::lock_guard lock(Mutex());
    p0 = Get().input.players[0];
  }
  const auto kbs = re_wor::input::ListKeyboards();
  if (PlayerOneKeyboardConnected(p0, kbs)) return false;
  const auto pads = re_wor::input::ListPads();
  if (PlayerOnePadConnected(p0, pads)) return false;
  return true;
}

void StartupControlsDialog::Open(rex::ui::ImGuiDrawer* drawer, rex::Runtime* runtime,
                                 std::function<void()> on_done) {
  if (!drawer || g_startup_dialog) return;
  new StartupControlsDialog(drawer, runtime, std::move(on_done));
}

void StartupControlsDialog::CloseIfOpen() {
  if (g_startup_dialog) {
    delete g_startup_dialog;
  }
}

bool StartupControlsDialog::IsOpen() {
  return g_startup_dialog != nullptr;
}

bool StartupControlsDialog::IsBlockingLaunch() {
  return g_startup_dialog != nullptr && static_cast<bool>(g_startup_dialog->on_done_);
}

StartupControlsDialog::StartupControlsDialog(rex::ui::ImGuiDrawer* drawer, rex::Runtime* runtime,
                                             std::function<void()> on_done)
    : ImGuiDialog(drawer), runtime_(runtime), on_done_(std::move(on_done)) {
  g_startup_dialog = this;
  {
    std::lock_guard lock(Mutex());
    const auto& cfg = Get();
    es_ = cfg.game.language == "es";
    draft_ = cfg.input.players[0];
  }
  inst_ = InstrumentFromId(draft_.instrument);

  RefreshDevices(true);

  // Si la configuracion traia un teclado o mando de otro PC que ya no esta conectado, se limpia en el borrador
  // para que quede claro que falta elegir uno valido (conservando las teclas ya mapeadas).
  if (!PlayerOneKeyboardConnected(draft_, keyboards_)) {
    draft_.keyboard.clear();
    draft_.keyboard_name.clear();
  }
  if (!PlayerOnePadConnected(draft_, pads_)) {
    draft_.pad.clear();
    draft_.pad_name.clear();
  }

  re_wor::input::KeyboardGuitarDriver::SetSuppressed(true);
  if (runtime_) {
    if (auto* in = dynamic_cast<rex::input::InputSystem*>(runtime_->input_system())) {
      in->AddUIInputBlocker();
      blocking_input_ = true;
    }
  }
}

StartupControlsDialog::~StartupControlsDialog() {
  if (g_startup_dialog == this) g_startup_dialog = nullptr;
  CancelAllWaits();
  if (!DePanelDialog::IsOpen()) {
    re_wor::input::KeyboardGuitarDriver::SetSuppressed(false);
  }
  if (blocking_input_ && runtime_) {
    if (auto* in = dynamic_cast<rex::input::InputSystem*>(runtime_->input_system())) {
      in->RemoveUIInputBlocker();
    }
  }
}

void StartupControlsDialog::RefreshDevices(bool force) {
  const double now = ImGui::GetCurrentContext() ? ImGui::GetTime() : 0.0;
  if (!force && (now - devices_listed_at_) < 2.0) return;
  keyboards_ = re_wor::input::ListKeyboards();
  pads_ = re_wor::input::ListPads();
  mics_ = re_wor::input::ListMics();
  devices_listed_at_ = now;
}

void StartupControlsDialog::CancelAllWaits() {
  identifying_ = false;
  capturing_action_ = -1;
  capture_append_ = false;
  guided_mapping_ = false;
  if (auto* kb = re_wor::input::KeyboardGuitarDriver::Instance()) {
    kb->CancelKeyboardDetect();
    kb->CancelKeyCapture();
  }
}

void StartupControlsDialog::BeginIdentify() {
  CancelAllWaits();
  if (auto* kb = re_wor::input::KeyboardGuitarDriver::Instance()) {
    kb->BeginKeyboardDetect();
  }
  re_wor::input::BeginPadDetect();
  identifying_ = true;
  wait_until_ = Clock::now() + std::chrono::seconds(20);
  notice_.clear();
  notice_is_warn_ = false;
}

void StartupControlsDialog::BeginCapture(int action, bool append, bool guided) {
  CancelAllWaits();
  auto* kb = re_wor::input::KeyboardGuitarDriver::Instance();
  if (!kb) return;
  capturing_action_ = action;
  capture_append_ = append;
  guided_mapping_ = guided;
  wait_until_ = Clock::now() + std::chrono::seconds(15);
  kb->BeginKeyCapture();
  notice_.clear();
  notice_is_warn_ = false;
}

void StartupControlsDialog::PollWaits() {
  auto* kb = re_wor::input::KeyboardGuitarDriver::Instance();
  auto T = [this](const char* es, const char* en) { return es_ ? es : en; };

  if (identifying_) {
    if (kb) {
      const std::string path = kb->PollDetectedKeyboard();
      if (!path.empty()) {
        identifying_ = false;
        draft_.keyboard = path;
        draft_.keyboard_name = re_wor::input::KeyboardNameForPath(path);
        draft_.pad.clear();
        draft_.pad_name.clear();
        notice_ = std::string(T("Teclado identificado: ", "Keyboard identified: ")) + draft_.keyboard_name;
        notice_is_warn_ = false;
        RefreshDevices(true);
        return;
      }
    }
    re_wor::input::PadInfo pad;
    if (re_wor::input::PollPadDetect(&pad)) {
      identifying_ = false;
      if (kb) kb->CancelKeyboardDetect();
      draft_.pad = pad.guid;
      draft_.pad_name = pad.name;
      draft_.keyboard.clear();
      draft_.keyboard_name.clear();
      notice_ = std::string(T("Control identificado: ", "Controller identified: ")) + pad.name;
      notice_is_warn_ = false;
      RefreshDevices(true);
      return;
    }
    if (Clock::now() > wait_until_) {
      CancelAllWaits();
      notice_ = T("Tiempo agotado. Pulsa el boton de nuevo o elige un dispositivo de la lista.",
                  "Timed out. Click again or pick a device from the list.");
      notice_is_warn_ = true;
    }
    return;
  }

  if (capturing_action_ >= 0 && kb) {
    std::string path;
    const uint16_t vk = kb->PollCapturedKey(&path);
    if (!vk) {
      if (Clock::now() > wait_until_) {
        CancelAllWaits();
        notice_ = T("Captura cancelada por tiempo.", "Key capture timed out.");
        notice_is_warn_ = true;
      }
      return;
    }
    if (vk == 0x1B && !capture_append_) {  // Escape cancela (o termina el mapeo paso a paso)
      CancelAllWaits();
      return;
    }
    // Si hay un teclado fisico concreto elegido, comprobar que la tecla venga de ese mismo teclado
    if (!draft_.keyboard.empty() && draft_.keyboard != "*" && !path.empty() &&
        !re_wor::input::KeyboardsMatch(draft_.keyboard, path, draft_.keyboard_name)) {
      kb->BeginKeyCapture();
      wait_until_ = Clock::now() + std::chrono::seconds(15);
      const std::string want = draft_.keyboard_name.empty() ? re_wor::input::KeyboardNameForPath(draft_.keyboard)
                                                            : draft_.keyboard_name;
      notice_ = std::string(T("Pulsa la tecla en tu teclado seleccionado: ", "Press the key on your selected keyboard: ")) + want;
      notice_is_warn_ = true;
      return;
    }

    const int action = capturing_action_;
    const bool append = capture_append_;
    const bool guided = guided_mapping_;
    const std::string key = re_wor::input::VkToKeyName(vk);

    int count = 0;
    const ActionLabel* labels = nullptr;
    std::string* keys = KeysFor(draft_, inst_, &count, &labels);
    if (action >= 0 && action < count) {
      if (append && !keys[action].empty()) {
        auto list = SplitKeys(keys[action]);
        if (std::find(list.begin(), list.end(), key) == list.end()) {
          list.push_back(key);
          keys[action] = JoinKeys(list);
        }
      } else {
        keys[action] = key;
        // Quitar duplicados de esta tecla en otras acciones del mismo instrumento (igual que controls_menu.cpp)
        for (int a = 0; a < count; a++) {
          if (a == action) continue;
          auto other = SplitKeys(keys[a]);
          auto it = std::find(other.begin(), other.end(), key);
          if (it != other.end()) {
            other.erase(it);
            keys[a] = JoinKeys(other);
          }
        }
      }
    }

    if (guided && action + 1 < count) {
      BeginCapture(action + 1, false, true);
    } else {
      CancelAllWaits();
      if (guided) {
        notice_ = T("Mapeo completo. Pulsa 'Guardar y jugar' para empezar.",
                    "Mapping complete. Click 'Save and play' to start.");
        notice_is_warn_ = false;
      }
    }
  }
}

void StartupControlsDialog::ApplyAndClose() {
  CancelAllWaits();
  draft_.instrument = InstrumentId(inst_);
  {
    std::lock_guard lock(Mutex());
    auto& cfg = Get();
    cfg.input.players[0] = draft_;
    cfg.input.keyboard_guitar = !draft_.keyboard.empty();
    // Mantener tambien [input.keys] / [input.pad_keys] alineado con Jugador 1
    for (int i = 0; i < static_cast<int>(GuitarAction::kCount); i++) cfg.input.keys[i] = draft_.guitar_keys[i];
    for (int i = 0; i < static_cast<int>(PadAction::kCount); i++) cfg.input.pad_keys[i] = draft_.pad_keys[i];
  }
  Save();
  if (auto* kb = re_wor::input::KeyboardGuitarDriver::Instance()) {
    kb->ReloadBindings();
  }
  re_wor::input::ApplyMicConfig();
  re_wor::input::UpdatePlayerOneFallback(nullptr, true);
  TRACE("[StartupControls] Configuracion inicial guardada (teclado='" << draft_.keyboard_name << "', mando='"
                                                                     << draft_.pad_name << "', instrumento='"
                                                                     << draft_.instrument << "')");
  auto done = std::move(on_done_);
  Close();
  if (done) done();
}

void StartupControlsDialog::CancelAndClose() {
  CancelAllWaits();
  Close();
}

void StartupControlsDialog::OnDraw(ImGuiIO& io) {
  auto T = [this](const char* es, const char* en) { return es_ ? es : en; };

  RefreshDevices(false);
  PollWaits();

  // Fondo oscuro completo antes de lanzar el juego (o semitransparente si se abre desde F8)
  const ImU32 backdrop = on_done_ ? IM_COL32(10, 12, 16, 255) : IM_COL32(8, 10, 14, 195);
  ImGui::GetBackgroundDrawList()->AddRectFilled(ImVec2(0, 0), io.DisplaySize, backdrop);

  const float win_w = std::min(760.0f, std::max(460.0f, io.DisplaySize.x - 48.0f));
  const float win_h = std::min(640.0f, std::max(400.0f, io.DisplaySize.y - 48.0f));
  ImGui::SetNextWindowSize(ImVec2(win_w, win_h), ImGuiCond_Always);
  ImGui::SetNextWindowPos(ImVec2(io.DisplaySize.x * 0.5f, io.DisplaySize.y * 0.5f), ImGuiCond_Always,
                          ImVec2(0.5f, 0.5f));

  const char* title = T("Configuracion inicial de controles (Jugador 1)###startup_controls",
                        "Initial Controls Setup (Player 1)###startup_controls");
  const ImGuiWindowFlags flags = ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoMove;
  if (!ImGui::Begin(title, nullptr, flags)) {
    ImGui::End();
    return;
  }

  ImGui::TextWrapped(
      "%s", T("No hay ningun teclado o control configurado para el Jugador 1 en este PC. "
              "Identifica tu dispositivo pulsando una tecla o boton y ajusta las teclas antes de jugar "
              "(luego podras cambiar todo en Opciones > Controls o con F8).",
              "No keyboard or controller is configured for Player 1 on this PC. "
              "Identify your device by pressing a key or button and adjust your bindings before playing "
              "(you can always change everything later in Options > Controls or with F8)."));
  ImGui::Spacing();
  ImGui::Separator();

  // -------------------------------------------------------------------------
  // Paso 1: Instrumento
  // -------------------------------------------------------------------------
  ImGui::Spacing();
  ImGui::TextUnformatted(T("1. Instrumento del Jugador 1:", "1. Player 1 Instrument:"));
  const char* inst_labels[4] = {
      T("Guitarra", "Guitar"),
      T("Bajo", "Bass"),
      T("Bateria", "Drums"),
      T("Voz (Mando + Micro)", "Vocals (Pad + Mic)"),
  };
  for (int i = 0; i < 4; i++) {
    if (i > 0) ImGui::SameLine();
    const bool sel = static_cast<int>(inst_) == i;
    if (sel) {
      ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.20f, 0.52f, 0.85f, 1.0f));
      ImGui::PushStyleColor(ImGuiCol_ButtonHovered, ImVec4(0.26f, 0.58f, 0.92f, 1.0f));
    }
    if (ImGui::Button(inst_labels[i])) {
      if (capturing_action_ >= 0) CancelAllWaits();
      inst_ = static_cast<Instrument>(i);
      draft_.instrument = InstrumentId(inst_);
      if (inst_ == Instrument::kVocals && draft_.mic.empty()) {
        draft_.mic = "default";
        draft_.mic_name = T("Predeterminado de Windows", "Windows Default");
      }
    }
    if (sel) ImGui::PopStyleColor(2);
  }

  // -------------------------------------------------------------------------
  // Paso 2: Identificar o elegir teclado / control
  // -------------------------------------------------------------------------
  ImGui::Spacing();
  ImGui::Separator();
  ImGui::Spacing();
  ImGui::TextUnformatted(T("2. Dispositivo (control o teclado):", "2. Device (controller or keyboard):"));

  if (identifying_) {
    ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.85f, 0.58f, 0.12f, 1.0f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, ImVec4(0.90f, 0.65f, 0.18f, 1.0f));
    ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(0.05f, 0.05f, 0.05f, 1.0f));
    ImGui::Button(T("Esperando... pulsa una tecla en tu teclado o un boton en tu control",
                    "Listening... press a key on your keyboard or a button on your controller"),
                  ImVec2(win_w - 130.0f, 32.0f));
    ImGui::PopStyleColor(3);
    ImGui::SameLine();
    if (ImGui::Button(T("Cancelar", "Cancel"), ImVec2(95.0f, 32.0f))) {
      CancelAllWaits();
    }
  } else {
    ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.18f, 0.56f, 0.30f, 1.0f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered, ImVec4(0.24f, 0.66f, 0.36f, 1.0f));
    if (ImGui::Button(T("Identificar control / teclado (pulsa una tecla o boton)",
                        "Identify controller / keyboard (press a key or button)"),
                      ImVec2(win_w - 32.0f, 32.0f))) {
      BeginIdentify();
    }
    ImGui::PopStyleColor(2);
  }

  // Selector manual por si prefieren elegir con el raton
  const bool has_kb = !draft_.keyboard.empty();
  const bool has_pad = !draft_.pad.empty();
  std::string current_dev = T("(Ninguno seleccionado)", "(None selected)");
  if (has_kb) {
    current_dev = std::string(T("[Teclado] ", "[Keyboard] ")) +
                  (draft_.keyboard == "*"
                       ? T("Cualquier teclado", "Any keyboard")
                       : (draft_.keyboard_name.empty() ? re_wor::input::KeyboardNameForPath(draft_.keyboard)
                                                       : draft_.keyboard_name));
  } else if (has_pad) {
    current_dev = std::string(T("[Control] ", "[Controller] ")) +
                  (draft_.pad_name.empty() ? draft_.pad : draft_.pad_name);
  }

  ImGui::SetNextItemWidth(win_w - 165.0f);
  if (ImGui::BeginCombo(T("O elige manualmente", "Or pick manually"), current_dev.c_str())) {
    if (!pads_.empty()) {
      ImGui::TextDisabled("%s", T("-- Mandos / Guitarras detectados --", "-- Detected Controllers / Guitars --"));
      for (const auto& pad : pads_) {
        const std::string lbl = std::string(T("[Control] ", "[Controller] ")) + pad.name;
        const bool sel = has_pad && (draft_.pad == pad.guid);
        if (ImGui::Selectable(lbl.c_str(), sel)) {
          CancelAllWaits();
          draft_.pad = pad.guid;
          draft_.pad_name = pad.name;
          draft_.keyboard.clear();
          draft_.keyboard_name.clear();
          notice_.clear();
        }
      }
      ImGui::Separator();
    }
    ImGui::TextDisabled("%s", T("-- Teclados detectados --", "-- Detected Keyboards --"));
    if (ImGui::Selectable(T("[Teclado] Cualquier teclado (*)", "[Keyboard] Any keyboard (*)"),
                          draft_.keyboard == "*")) {
      CancelAllWaits();
      draft_.keyboard = "*";
      draft_.keyboard_name.clear();
      draft_.pad.clear();
      draft_.pad_name.clear();
      notice_.clear();
    }
    for (const auto& k : keyboards_) {
      const std::string lbl = std::string(T("[Teclado] ", "[Keyboard] ")) + k.name;
      const bool sel = has_kb && (draft_.keyboard == k.path);
      if (ImGui::Selectable(lbl.c_str(), sel)) {
        CancelAllWaits();
        draft_.keyboard = k.path;
        draft_.keyboard_name = k.name;
        draft_.pad.clear();
        draft_.pad_name.clear();
        notice_.clear();
      }
    }
    ImGui::EndCombo();
  }

  // Selector de microfono si elige Voz
  if (inst_ == Instrument::kVocals) {
    const std::string cur_mic = draft_.mic.empty()
                                    ? T("Ninguno", "None")
                                    : (draft_.mic == "default" ? T("Predeterminado de Windows", "Windows Default")
                                                               : draft_.mic_name);
    ImGui::SetNextItemWidth(win_w - 165.0f);
    if (ImGui::BeginCombo(T("Microfono", "Microphone"), cur_mic.c_str())) {
      if (ImGui::Selectable(T("Predeterminado de Windows", "Windows Default"), draft_.mic == "default")) {
        draft_.mic = "default";
        draft_.mic_name = T("Predeterminado de Windows", "Windows Default");
      }
      for (const auto& m : mics_) {
        if (ImGui::Selectable(m.name.c_str(), draft_.mic == m.id)) {
          draft_.mic = m.id;
          draft_.mic_name = m.name;
        }
      }
      ImGui::EndCombo();
    }
  }

  if (!notice_.empty()) {
    ImGui::TextColored(notice_is_warn_ ? ImVec4(1.0f, 0.78f, 0.25f, 1.0f) : ImVec4(0.45f, 0.95f, 0.50f, 1.0f),
                       "%s", notice_.c_str());
  }

  // -------------------------------------------------------------------------
  // Paso 3: Mapeo de teclas (si eligio teclado) o confirmacion de mando
  // -------------------------------------------------------------------------
  ImGui::Spacing();
  ImGui::Separator();
  ImGui::Spacing();

  const float footer_h = 46.0f;
  const float body_h = std::max(120.0f, ImGui::GetContentRegionAvail().y - footer_h);
  ImGui::BeginChild("##startup_controls_body", ImVec2(0, body_h), false);

  if (has_kb) {
    int count = 0;
    const ActionLabel* labels = nullptr;
    std::string* keys = KeysFor(draft_, inst_, &count, &labels);

    ImGui::TextUnformatted(T("3. Mapeo de teclas:", "3. Key bindings:"));
    ImGui::SameLine();
    if (guided_mapping_) {
      if (ImGui::SmallButton(T("Saltar esta accion", "Skip action"))) {
        if (capturing_action_ + 1 < count) BeginCapture(capturing_action_ + 1, false, true);
        else CancelAllWaits();
      }
      ImGui::SameLine();
      if (ImGui::SmallButton(T("Detener mapeo", "Stop mapping"))) CancelAllWaits();
    } else {
      if (ImGui::SmallButton(T("Mapear todo paso a paso", "Map all step-by-step"))) {
        BeginCapture(0, false, true);
      }
      ImGui::SameLine();
      if (ImGui::SmallButton(T("Restaurar por defecto", "Reset defaults"))) {
        CancelAllWaits();
        ResetPlayerKeys(draft_, inst_);
        notice_ = T("Teclas por defecto restauradas.", "Default keys restored.");
        notice_is_warn_ = false;
      }
    }

    if (guided_mapping_ && capturing_action_ >= 0 && capturing_action_ < count) {
      ImGui::TextColored(ImVec4(1.0f, 0.85f, 0.25f, 1.0f), "%s (%d/%d): %s  %s",
                         T("Pulsa la tecla para", "Press key for"), capturing_action_ + 1, count,
                         es_ ? labels[capturing_action_].es : labels[capturing_action_].en,
                         T("(Esc termina)", "(Esc finishes)"));
    }

    // Prueba rapida en vivo de las teclas configuradas
    if (!identifying_ && capturing_action_ < 0) {
      if (inst_ == Instrument::kGuitar || inst_ == Instrument::kBass) {
        ImGui::TextDisabled("%s", T("Prueba rapida:", "Quick test:"));
        const char* fret_short[5] = {"V", "R", "A", "Az", "N"};
        for (int i = 0; i < 5; i++) {
          ImGui::SameLine();
          ImGui::PushID(1000 + i);
          DrawPill(fret_short[i], IsAnyKeyInListDown(draft_.guitar_keys[i]), kFretColors[i]);
          ImGui::PopID();
        }
        ImGui::SameLine(0, 14);
        const bool strum = IsAnyKeyInListDown(draft_.guitar_keys[static_cast<int>(GuitarAction::kStrumUp)]) ||
                           IsAnyKeyInListDown(draft_.guitar_keys[static_cast<int>(GuitarAction::kStrumDown)]);
        DrawPill(T("Rasg", "Strum"), strum, ImVec4(0.92f, 0.92f, 0.92f, 1.0f));
        ImGui::SameLine();
        DrawPill("SP", IsAnyKeyInListDown(draft_.guitar_keys[static_cast<int>(GuitarAction::kStarPower)]),
                 ImVec4(0.4f, 0.9f, 1.0f, 1.0f));
      } else if (inst_ == Instrument::kDrums) {
        ImGui::TextDisabled("%s", T("Prueba rapida:", "Quick test:"));
        const char* drum_short[6] = {"R", "A", "Az", "N", "V", "Pedal"};
        for (int i = 0; i < 6; i++) {
          ImGui::SameLine();
          ImGui::PushID(2000 + i);
          DrawPill(drum_short[i], IsAnyKeyInListDown(draft_.drum_keys[i]), kDrumColors[i]);
          ImGui::PopID();
        }
      }
    }

    ImGui::Spacing();
    if (ImGui::BeginTable("##startup_binds", 3, ImGuiTableFlags_RowBg | ImGuiTableFlags_BordersInnerH)) {
      ImGui::TableSetupColumn(T("Accion", "Action"), ImGuiTableColumnFlags_WidthFixed, 185.0f);
      ImGui::TableSetupColumn(T("Teclas", "Keys"));
      ImGui::TableSetupColumn("", ImGuiTableColumnFlags_WidthFixed, 215.0f);
      ImGui::TableHeadersRow();

      for (int i = 0; i < count; i++) {
        ImGui::PushID(i);
        ImGui::TableNextRow();
        ImGui::TableNextColumn();
        const char* lbl = es_ ? labels[i].es : labels[i].en;
        if ((inst_ == Instrument::kGuitar || inst_ == Instrument::kBass) && i < 5) {
          ImGui::TextColored(kFretColors[i], "%s", lbl);
        } else if (inst_ == Instrument::kDrums && i < 6) {
          ImGui::TextColored(kDrumColors[i], "%s", lbl);
        } else {
          ImGui::TextUnformatted(lbl);
        }

        ImGui::TableNextColumn();
        if (capturing_action_ == i) {
          ImGui::TextColored(ImVec4(1.0f, 0.85f, 0.2f, 1.0f), "%s", T("Pulsa una tecla... (Esc cancela)", "Press a key... (Esc cancels)"));
        } else {
          ImGui::TextUnformatted(keys[i].empty() ? T("(sin asignar)", "(unassigned)") : keys[i].c_str());
        }

        ImGui::TableNextColumn();
        if (capturing_action_ == i) {
          if (ImGui::SmallButton(T("Cancelar", "Cancel"))) CancelAllWaits();
        } else {
          if (ImGui::SmallButton(T("Asignar", "Bind"))) BeginCapture(i, false, false);
          ImGui::SameLine();
          if (ImGui::SmallButton(T("+ Anadir", "+ Add"))) BeginCapture(i, true, false);
          ImGui::SameLine();
          if (ImGui::SmallButton(T("Borrar", "Clear"))) keys[i].clear();
        }
        ImGui::PopID();
      }
      ImGui::EndTable();
    }
  } else if (has_pad) {
    ImGui::Spacing();
    ImGui::TextColored(ImVec4(0.45f, 0.95f, 0.50f, 1.0f), "%s %s",
                       T("Control listo para jugar:", "Controller ready to play:"), draft_.pad_name.c_str());
    ImGui::Spacing();
    ImGui::TextWrapped("%s", T("Los mandos y guitarras USB/XInput/SDL funcionan con su mapeo nativo de Guitar Hero. "
                               "Pulsa 'Guardar y jugar' para empezar, o cambia a un teclado arriba si prefieres mapear teclas.",
                               "USB/XInput/SDL controllers and guitars use their native Guitar Hero mapping. "
                               "Click 'Save and play' to start, or pick a keyboard above if you want to bind keys."));
  } else {
    ImGui::Spacing();
    ImGui::TextColored(ImVec4(1.0f, 0.82f, 0.30f, 1.0f), "%s",
                       T("Paso siguiente: pulsa el boton verde de arriba y toca cualquier tecla de tu teclado o boton de tu control.",
                         "Next step: click the green button above and press any key on your keyboard or button on your controller."));
    ImGui::Spacing();
    ImGui::TextDisabled("%s", T("Si prefieres empezar ya sin elegir un teclado especifico, puedes seleccionar "
                                "'[Teclado] Cualquier teclado (*)' en la lista.",
                                "If you want to start right away without picking a specific keyboard, choose "
                                "'[Keyboard] Any keyboard (*)' from the list."));
  }

  ImGui::EndChild();

  // -------------------------------------------------------------------------
  // Botones inferiores
  // -------------------------------------------------------------------------
  ImGui::Separator();
  ImGui::Spacing();

  const bool can_save = has_kb || has_pad;
  if (!can_save) ImGui::BeginDisabled();
  ImGui::PushStyleColor(ImGuiCol_Button, ImVec4(0.18f, 0.58f, 0.30f, 1.0f));
  ImGui::PushStyleColor(ImGuiCol_ButtonHovered, ImVec4(0.24f, 0.68f, 0.36f, 1.0f));
  if (ImGui::Button(T("Guardar y jugar", "Save and play"), ImVec2(180.0f, 32.0f))) {
    ApplyAndClose();
    ImGui::PopStyleColor(2);
    if (!can_save) ImGui::EndDisabled();
    ImGui::End();
    return;
  }
  ImGui::PopStyleColor(2);
  if (!can_save) ImGui::EndDisabled();

  ImGui::SameLine();
  if (ImGui::Button(T("Usar cualquier teclado con teclas por defecto", "Use any keyboard with default keys"),
                    ImVec2(320.0f, 32.0f))) {
    draft_.keyboard = "*";
    draft_.keyboard_name.clear();
    draft_.pad.clear();
    draft_.pad_name.clear();
    ResetPlayerKeys(draft_, inst_);
    ApplyAndClose();
    ImGui::End();
    return;
  }

  if (!on_done_) {
    ImGui::SameLine();
    if (ImGui::Button(T("Cancelar", "Cancel"), ImVec2(130.0f, 32.0f))) {
      CancelAndClose();
      ImGui::End();
      return;
    }
  }

  ImGui::End();
}

}  // namespace re_wor::de
