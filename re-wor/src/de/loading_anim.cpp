#include "de/loading_anim.hpp"

#include <imgui.h>

#include <atomic>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <memory>
#include <string>
#include <vector>

#include <rex/ui/image_decode.h>
#include <rex/ui/imgui_drawer.h>
#include <rex/ui/immediate_drawer.h>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"
#include "de/de_config.hpp"
#include "de/qb_bridge.hpp"

namespace re_wor::de::loading_anim {
namespace {

constexpr int64_t kStallMs = 120;   // sin frames del juego durante este tiempo: el video esta parado

struct Anim {
  std::string on, video, stop;   // globales del tema
  std::filesystem::path png;
  float x = 0, y = 0, w = 0, h = 0, fps = 10;
  int cols = 1, frames = 1;
  std::unique_ptr<rex::ui::ImmediateTexture> tex;   // solo el hilo de la ventana
  bool tried = false;
};

std::vector<Anim> g_anims;              // se llena una vez, antes de g_ready
std::atomic<bool> g_ready{false};
std::atomic<int> g_active{-1};          // tema con su video puesto
std::atomic<int64_t> g_start{0};        // cuando empezo ese video
std::atomic<int64_t> g_tick{0};         // ultimo frame del juego
std::atomic<bool> g_stop{false};        // los scripts han apagado el dibujado

int64_t Now() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch())
      .count();
}

void Scan() {
  std::error_code ec;
  for (const auto& theme : std::filesystem::directory_iterator(core::get_base_directory() / "mods" / "ui", ec)) {
    const auto dir = theme.path() / "carga";
    if (!std::filesystem::is_directory(dir, ec)) continue;
    for (const auto& f : std::filesystem::directory_iterator(dir, ec)) {
      if (f.path().extension() != ".txt") continue;
      Anim a;
      const std::string prefix = f.path().stem().string();
      std::ifstream in(f.path());
      if (!(in >> a.x >> a.y >> a.w >> a.h >> a.cols >> a.frames >> a.fps) || a.cols < 1 || a.frames < 1 ||
          a.fps <= 0) {
        TRACE("[Carga] " << prefix << ".txt no se entiende");
        continue;
      }
      a.on = "re_" + prefix + "_loading_on";
      a.video = "re_" + prefix + "_loading_video";
      a.stop = "re_" + prefix + "_loading_stop";
      a.png = std::filesystem::path(f.path()).replace_extension(".png");
      g_anims.push_back(std::move(a));
    }
  }
}

}  // namespace

void OnLogicFrame(uint8_t* base) {
  if (!qb_bridge::ScriptsLoaded()) return;
  if (!g_ready.load(std::memory_order_relaxed)) {
    Scan();
    g_ready.store(true, std::memory_order_release);
  }
  if (g_anims.empty()) return;
  const int64_t now = Now(), gap = now - g_tick.load(std::memory_order_relaxed);
  const int before = g_active.load(std::memory_order_relaxed);
  int active = -1;
  for (size_t i = 0; i < g_anims.size() && active < 0; ++i) {
    int on = 0, video = 0;
    if (qb_bridge::ReadIntGlobal(g_anims[i].on, base, &on) && on == 1 &&
        qb_bridge::ReadIntGlobal(g_anims[i].video, base, &video) && video == 1)
      active = static_cast<int>(i);
  }
  if (before >= 0 && gap > kStallMs) TRACE("[Carga] el juego estuvo parado " << gap << " ms con la pantalla de carga");
  g_tick.store(now, std::memory_order_relaxed);
  int stop = 0;
  if (active >= 0) qb_bridge::ReadIntGlobal(g_anims[active].stop, base, &stop);
  // si el video empezo con el dibujado ya apagado no llego a verse: no hay nada que continuar
  static bool unseen = false;
  if (active < 0) unseen = false;
  else if (before < 0 && !unseen) unseen = stop == 1;
  if (unseen) active = -1, stop = 0;
  if (g_stop.exchange(stop == 1) != (stop == 1)) TRACE("[Carga] dibujado " << (stop == 1 ? "apagado" : "encendido"));
  if (active != before) {
    if (active >= 0) g_start.store(now, std::memory_order_relaxed);
    g_active.store(active, std::memory_order_release);
    TRACE("[Carga] video " << (active >= 0 ? "puesto" : "quitado"));
  }
}

LoadingAnimOverlay::LoadingAnimOverlay(rex::ui::ImGuiDrawer* drawer) : ImGuiDialog(drawer) {}

void LoadingAnimOverlay::OnDraw(ImGuiIO& io) {
  static bool shown = false;   // una vez puesta se queda hasta el final: alternar con el video daria saltos
  const int i = g_active.load(std::memory_order_acquire);
  if (i < 0) {
    shown = false;
    return;
  }
  Anim& a = g_anims[i];
  if (!a.tried) {   // se prepara al empezar el video, antes del paron
    a.tried = true;
    std::ifstream f(a.png, std::ios::binary);
    const std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    int w = 0, h = 0;
    const auto px = rex::ui::DecodeImageRGBA(bytes.data(), bytes.size(), w, h);
    auto* drawer = imgui_drawer() ? imgui_drawer()->immediate_drawer() : nullptr;
    if (drawer && !px.empty() && w > 0 && h > 0)
      a.tex = drawer->CreateTexture(static_cast<uint32_t>(w), static_cast<uint32_t>(h),
                                    rex::ui::ImmediateTextureFilter::kLinear, false, px.data());
    if (!a.tex) TRACE("[Carga] no se pudo leer " << a.png.string());
  }
  const int64_t now = Now();
  if (!shown && !g_stop.load() && now - g_tick.load(std::memory_order_relaxed) < kStallMs) return;
  shown = true;
  if (!a.tex || io.DisplaySize.x <= 0 || io.DisplaySize.y <= 0) return;

  // sitio de la imagen del juego en la ventana
  float gw = io.DisplaySize.x, gh = io.DisplaySize.y;
  if (Get().graphics.letterbox) {
    if (gw / gh > 16.f / 9.f) gw = gh * 16.f / 9.f; else gh = gw * 9.f / 16.f;
  }
  const float ox = (io.DisplaySize.x - gw) / 2, oy = (io.DisplaySize.y - gh) / 2, sx = gw / 1280.f, sy = gh / 720.f;
  const int n = static_cast<int>((now - g_start.load(std::memory_order_relaxed)) * a.fps / 1000.f) % a.frames;
  const int rows = (a.frames + a.cols - 1) / a.cols;
  const ImVec2 uv0(float(n % a.cols) / a.cols, float(n / a.cols) / rows);
  ImGui::GetBackgroundDrawList()->AddImage(
      reinterpret_cast<ImTextureID>(a.tex.get()), ImVec2(ox + a.x * sx, oy + a.y * sy),
      ImVec2(ox + (a.x + a.w) * sx, oy + (a.y + a.h) * sy), uv0,
      ImVec2(uv0.x + 1.f / a.cols, uv0.y + 1.f / rows));
}

}  // namespace re_wor::de::loading_anim
