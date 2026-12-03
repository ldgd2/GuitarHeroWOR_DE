// Mando en el modo batalla (qb/battle.q): lo que el motor de WoR no tiene y GH3 hacia con broken_string_mask.
//
// Cada frame logico con re_battle_active = 1, para los jugadores 1 y 2:
//  - re_battle_mask_pN (bits 0..4 = verde, rojo, amarillo, azul, naranja): trastes que el juego no ve
//    (Cuerda rota, Whammy). Se quitan del estado que lee el juego con InputSystem::SetGuestButtonMask.
//  - re_battle_frets_pN / re_battle_whammy_pN: trastes pulsados y palanca (0..100) del mando sin mascara,
//    para que el script cuente las pulsaciones que reparan la cuerda o los golpes de whammy.
//  - re_battle_star_pN: boton de Star Power (BACK) o guitarra inclinada (stick derecho Y). En batalla no hay
//    Star Power y el motor no llama a star_power_activate con la barra vacia: el script lanza la carta con esto.
// El mando de cada jugador lo pone el script en re_battle_ctrl_pN (GetPlayerInfo controller).
#include "de/battle_input.hpp"

#include <rex/input/input_system.h>
#include <rex/runtime.h>

#include "de/qb_bridge.hpp"

namespace re_wor::de::battle_input {
namespace {
rex::Runtime* g_runtime = nullptr;
bool g_masked = false;

using namespace rex::input;
using rex::X_RESULT;
constexpr uint16_t kFretBits[5] = {X_INPUT_GAMEPAD_A, X_INPUT_GAMEPAD_B, X_INPUT_GAMEPAD_Y, X_INPUT_GAMEPAD_X,
                                   X_INPUT_GAMEPAD_LEFT_SHOULDER};

InputSystem* System() {
  return g_runtime ? dynamic_cast<InputSystem*>(g_runtime->input_system()) : nullptr;
}

void ClearMasks(InputSystem* sys) {
  for (uint32_t u = 0; u < kMaxGuestUsers; ++u) sys->SetGuestButtonMask(u, 0);
  g_masked = false;
}
}  // namespace

void SetRuntime(rex::Runtime* runtime) { g_runtime = runtime; }

void OnLogicFrame(uint8_t* base) {
  if (!qb_bridge::ScriptsLoaded()) return;
  auto* sys = System();
  if (!sys) return;
  int active = 0;
  if (!qb_bridge::ReadIntGlobal("re_battle_active", base, &active) || active != 1) {
    if (g_masked) ClearMasks(sys);
    return;
  }
  uint16_t masks[kMaxGuestUsers] = {};
  for (int p = 1; p <= 2; ++p) {
    const std::string n = std::to_string(p);
    int ctrl = -1;
    if (!qb_bridge::ReadIntGlobal("re_battle_ctrl_p" + n, base, &ctrl) || ctrl < 0 ||
        ctrl >= static_cast<int>(kMaxGuestUsers))
      continue;
    X_INPUT_STATE st{};
    if (sys->GetStateForUI(static_cast<uint32_t>(ctrl), &st) != X_ERROR_SUCCESS) continue;
    int frets = 0;
    for (int i = 0; i < 5; ++i)
      if (st.gamepad.buttons & kFretBits[i]) frets |= 1 << i;
    // guitarra de X360: la palanca es el stick derecho X, en reposo -32768
    const int whammy = (static_cast<int>(st.gamepad.thumb_rx) + 32768) * 100 / 65535;
    qb_bridge::WriteIntGlobal("re_battle_frets_p" + n, base, frets);
    qb_bridge::WriteIntGlobal("re_battle_whammy_p" + n, base, whammy);
    const bool star = (st.gamepad.buttons & X_INPUT_GAMEPAD_BACK) || st.gamepad.thumb_ry > 16000;
    qb_bridge::WriteIntGlobal("re_battle_star_p" + n, base, star ? 1 : 0);
    int mask = 0;
    qb_bridge::ReadIntGlobal("re_battle_mask_p" + n, base, &mask);
    for (int i = 0; i < 5; ++i)
      if (mask & (1 << i)) masks[ctrl] |= kFretBits[i];
  }
  bool any = false;
  for (uint32_t u = 0; u < kMaxGuestUsers; ++u) {
    sys->SetGuestButtonMask(u, masks[u]);
    any = any || masks[u];
  }
  g_masked = any;
}
}  // namespace re_wor::de::battle_input
