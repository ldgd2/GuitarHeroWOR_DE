#pragma once

// Animacion de desbloqueo de logros estilo Xbox One, dibujada dentro del juego
// con ImGui (sin servidor ni HTML aparte). Sustituye al toast por defecto del
// SDK mediante ReXApp::CreateAchievementNotificationDialog().
//
// Metadatos extra por logro en metadata/achievement_fx.toml:
//   [[achievements]]
//   id = 12345
//   type = "rare"                 # "normal" (defecto) | "rare"
//   gamerscore = 50               # XP; 0 = usar el del juego
//   names = { en = "...", es = "...", fr = "...", de = "...", it = "..." }
//   descriptions = { en = "...", es = "...", fr = "...", de = "...", it = "..." }
// El nombre y descripcion se eligen por el idioma del juego; si falta, se usa
// el texto localizado del xdbf. Un logro con flags bit0 = 1 tambien cuenta como rare.

#include <chrono>
#include <deque>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <unordered_map>

#include <rex/system/achievement_manager.h>
#include <rex/ui/immediate_drawer.h>
#include <rex/ui/overlay/achievement_icon_cache.h>
#include <rex/ui/overlay/achievement_notification.h>

namespace rex {
class Runtime;
}  // namespace rex

namespace rex::ui {
class ImmediateDrawer;
}  // namespace rex::ui

namespace re_wor::de::achievementfx {

struct FxInfo {
  bool rare = false;
  uint32_t gamerscore = 0;  // 0 = usar el del juego
  std::unordered_map<std::string, std::string> names;
  std::unordered_map<std::string, std::string> descriptions;
};

const FxInfo* Find(uint32_t id);
bool IsRare(const rex::system::AchievementInfo& info);
std::string DisplayName(const rex::system::AchievementInfo& info, rex::Runtime* runtime = nullptr);
std::string DisplayDescription(const rex::system::AchievementInfo& info,
                               rex::Runtime* runtime = nullptr);
uint32_t DisplayScore(const rex::system::AchievementInfo& info);

// Muestra la animacion con un logro de prueba (id ficticio, no desbloquea nada).
void TriggerTest(rex::Runtime* runtime, bool rare);

class XboxToastDialog : public rex::ui::AchievementNotificationDialog {
 public:
  XboxToastDialog(rex::ui::ImGuiDrawer* drawer, rex::ui::ImmediateDrawer* immediate_drawer,
                  rex::Runtime* runtime);
  ~XboxToastDialog() override;

  // Thread-safe: seguro llamarlo desde hilos guest.
  void Push(const rex::system::AchievementEvent& event) override;

 protected:
  void OnDraw(ImGuiIO& io) override;

 private:
  static constexpr float kDisplaySecondsOne = 10.5f;
  static constexpr float kDisplaySeconds360 = 184.0f / 30.0f;

  struct PendingToast {
    rex::system::AchievementEvent event;
    std::chrono::steady_clock::time_point arrived;
    std::optional<std::chrono::steady_clock::time_point> visible_since;
  };

  void EnsureAssetsLoaded();
  rex::ui::ImmediateTexture* GetX360Frame(int idx);
  void DrawXboxOne(ImGuiIO& io, const rex::system::AchievementInfo& info, float age);
  void DrawXbox360(ImGuiIO& io, const rex::system::AchievementInfo& info, float age);

  rex::ui::AchievementIconCache icon_cache_;
  rex::ui::ImmediateDrawer* immediate_drawer_ = nullptr;
  rex::Runtime* runtime_ = nullptr;
  std::unique_ptr<rex::ui::ImmediateTexture> brilliant_tex_;
  std::unique_ptr<rex::ui::ImmediateTexture> xbox_tex_;
  std::unique_ptr<rex::ui::ImmediateTexture> g_tex_;
  std::unique_ptr<rex::ui::ImmediateTexture> trophy_tex_;
  std::vector<std::unique_ptr<rex::ui::ImmediateTexture>> x360_frames_;
  std::vector<bool> x360_tried_;
  bool assets_tried_ = false;
  std::mutex mutex_;
  std::deque<PendingToast> queue_;
};

}  // namespace re_wor::de::achievementfx
