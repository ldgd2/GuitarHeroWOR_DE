// Animacion de desbloqueo de logros estilo Xbox One (ver achievement_fx.hpp).
// Se dibuja con ImDrawList dentro de una ventana ImGui sin adornos, anclada
// abajo centrada/derecha (10.5s como el CSS oficial de Xbox One):
//   0.00-0.11  circulo verde (#39960C) aparece en el centro con anillos pulso
//   0.11-0.24  circulo se desliza a la izquierda mientras el banner crece (75->W)
//   0.20-0.25  logo Xbox se desvanece; entra icono del logro (o brilliant rare) + texto
//   0.25-0.79  muestra tipo de logro, XP (G), nombre y descripcion (idioma actual)
//   0.79-0.89  texto sube y desaparece; banner se repliega y circulo vuelve al centro
//   0.90-1.00  logo Xbox reaparece, anillos pulso finales, circulo se encoge y sale
#include "de/achievement_fx.hpp"

#include <imgui.h>

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <fstream>
#include <mutex>

#ifdef _WIN32
#include <windows.h>
#include <mmsystem.h>
#endif

#include <toml++/toml.hpp>

#include <rex/runtime.h>
#include <rex/system/kernel_state.h>
#include <rex/system/util/xdbf_utils.h>
#include <rex/ui/image_decode.h>
#include <rex/ui/immediate_drawer.h>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"
#include "de/de_config.hpp"

namespace re_wor::de::achievementfx {
namespace {

std::mutex g_fx_mutex;
std::unordered_map<uint32_t, FxInfo> g_fx;
bool g_fx_loaded = false;

void LoadFx(rex::Runtime* runtime) {
  std::lock_guard<std::mutex> lock(g_fx_mutex);
  if (g_fx_loaded) {
    return;
  }
  g_fx_loaded = true;
  if (!runtime) {
    return;
  }
  auto path = runtime->FindMetadataPath("achievement_fx.toml");
  if (!path) {
    return;
  }
  try {
    auto table = toml::parse_file(path->string());
    if (const auto* entries = table["achievements"].as_array()) {
      for (const auto& node : *entries) {
        const auto* el = node.as_table();
        if (!el) {
          continue;
        }
        const auto id = static_cast<uint32_t>((*el)["id"].value_or<int64_t>(0));
        if (!id) {
          continue;
        }
        FxInfo fx;
        fx.rare = (*el)["type"].value_or<std::string>("") == "rare";
        fx.gamerscore = static_cast<uint32_t>((*el)["gamerscore"].value_or<int64_t>(0));
        if (const auto* names = (*el)["names"].as_table()) {
          for (auto&& [k, v] : *names) {
            fx.names[std::string(k.str())] = v.value_or<std::string>("");
          }
        }
        if (const auto* descs = (*el)["descriptions"].as_table()) {
          for (auto&& [k, v] : *descs) {
            fx.descriptions[std::string(k.str())] = v.value_or<std::string>("");
          }
        }
        g_fx[id] = std::move(fx);
      }
      TRACE("[Logros] achievement_fx.toml: " << g_fx.size() << " entradas");
    }
  } catch (const toml::parse_error& e) {
    TRACE("[Logros] Error parseando achievement_fx.toml: " << e.description());
  }
}

float Clamp01(float x) { return std::max(0.0f, std::min(1.0f, x)); }
float Smooth(float x) {
  x = Clamp01(x);
  return x * x * (3.0f - 2.0f * x);
}
// Progreso entre a y b (0..1 normalizado), lineal o suavizado.
float Lin(float t, float a, float b) { return Clamp01((t - a) / (b - a)); }
float Seg(float t, float a, float b) { return Smooth((t - a) / (b - a)); }
float Lerp(float a, float b, float u) { return a + (b - a) * u; }
ImVec4 LerpColor(const ImVec4& a, const ImVec4& b, float u) {
  return ImVec4(Lerp(a.x, b.x, u), Lerp(a.y, b.y, u), Lerp(a.z, b.z, u), Lerp(a.w, b.w, u));
}

rex::system::XLanguage CurrentXLanguage() {
  const std::string& lang = re_wor::de::Get().game.language;
  const int id = lang == "es" ? 5 : lang == "fr" ? 4 : lang == "de" ? 3 : lang == "it" ? 6 : 1;
  return static_cast<rex::system::XLanguage>(id);
}

const char* LocalizedUnlockTitle(bool rare) {
  const std::string& lang = re_wor::de::Get().game.language;
  if (lang == "es") {
    return rare ? "Logro raro desbloqueado" : "Logro desbloqueado";
  }
  if (lang == "fr") {
    return rare ? "Succes rare debloque" : "Succes debloque";
  }
  if (lang == "de") {
    return rare ? "Seltenen Erfolg freigeschaltet" : "Erfolg freigeschaltet";
  }
  if (lang == "it") {
    return rare ? "Obiettivo raro sbloccato" : "Obiettivo sbloccato";
  }
  return rare ? "Rare achievement unlocked" : "Achievement unlocked";
}

std::string QueryXdbfString(rex::Runtime* runtime, uint32_t ach_id, bool want_description) {
  if (!runtime || !runtime->kernel_state() || ach_id == 0) {
    return {};
  }
  const auto db = runtime->kernel_state()->title_xdbf();
  if (!db.is_valid()) {
    return {};
  }
  const auto xlang = db.GetExistingLanguage(CurrentXLanguage());
  for (const auto& entry : db.GetAchievements()) {
    if (entry.id != ach_id) {
      continue;
    }
    if (!want_description) {
      return db.GetStringTableEntry(xlang, entry.label_id);
    }
    std::string desc = db.GetStringTableEntry(xlang, entry.description_id);
    if (desc.empty()) {
      desc = db.GetStringTableEntry(xlang, entry.unachieved_id);
    }
    return desc;
  }
  return {};
}

std::unique_ptr<rex::ui::ImmediateTexture> LoadAssetPng(rex::ui::ImmediateDrawer* drawer,
                                                        const char* filename) {
  if (!drawer) {
    return nullptr;
  }
  const auto png = re_wor::core::get_assets_directory() / "achievement_fx" / filename;
  std::ifstream f(png, std::ios::binary);
  if (!f) {
    return nullptr;
  }
  const std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(f)),
                                   std::istreambuf_iterator<char>());
  int w = 0, h = 0;
  const auto px = rex::ui::DecodeImageRGBA(bytes.data(), bytes.size(), w, h);
  if (px.empty() || w <= 0 || h <= 0) {
    TRACE("[Logros] no se pudo decodificar " << png.string());
    return nullptr;
  }
  return drawer->CreateTexture(static_cast<uint32_t>(w), static_cast<uint32_t>(h),
                               rex::ui::ImmediateTextureFilter::kLinear, false, px.data());
}

std::string FitEllipsis(ImFont* font, float size, float max_w, const std::string& text) {
  if (!font || text.empty()) {
    return text;
  }
  if (font->CalcTextSizeA(size, FLT_MAX, 0.0f, text.c_str()).x <= max_w) {
    return text;
  }
  std::string cut = text;
  while (!cut.empty() &&
         font->CalcTextSizeA(size, FLT_MAX, 0.0f, (cut + "...").c_str()).x > max_w) {
    // Evitar cortar en medio de un caracter UTF-8 multibyte.
    cut.pop_back();
    while (!cut.empty() && (static_cast<unsigned char>(cut.back()) & 0xC0) == 0x80) {
      cut.pop_back();
    }
  }
  return cut.empty() ? "..." : (cut + "...");
}

}  // namespace

const FxInfo* Find(uint32_t id) {
  std::lock_guard<std::mutex> lock(g_fx_mutex);
  auto it = g_fx.find(id);
  return it == g_fx.end() ? nullptr : &it->second;
}

bool IsRare(const rex::system::AchievementInfo& info) {
  if (const FxInfo* fx = Find(info.id); fx && fx->rare) {
    return true;
  }
  return (info.flags & 1u) != 0;
}

std::string DisplayName(const rex::system::AchievementInfo& info, rex::Runtime* runtime) {
  if (const FxInfo* fx = Find(info.id); fx) {
    const std::string lang = re_wor::de::Get().game.language;
    auto it = fx->names.find(lang);
    if (it != fx->names.end() && !it->second.empty()) {
      return it->second;
    }
    if (auto en = fx->names.find("en"); en != fx->names.end() && !en->second.empty()) {
      return en->second;
    }
  }
  if (std::string xdbf_name = QueryXdbfString(runtime, info.id, false); !xdbf_name.empty()) {
    return xdbf_name;
  }
  return info.label;
}

std::string DisplayDescription(const rex::system::AchievementInfo& info, rex::Runtime* runtime) {
  if (const FxInfo* fx = Find(info.id); fx) {
    const std::string lang = re_wor::de::Get().game.language;
    auto it = fx->descriptions.find(lang);
    if (it != fx->descriptions.end() && !it->second.empty()) {
      return it->second;
    }
    if (auto en = fx->descriptions.find("en"); en != fx->descriptions.end() && !en->second.empty()) {
      return en->second;
    }
  }
  if (std::string xdbf_desc = QueryXdbfString(runtime, info.id, true); !xdbf_desc.empty()) {
    return xdbf_desc;
  }
  return !info.description.empty() ? info.description : info.unachieved_description;
}

uint32_t DisplayScore(const rex::system::AchievementInfo& info) {
  if (const FxInfo* fx = Find(info.id); fx && fx->gamerscore) {
    return fx->gamerscore;
  }
  return info.gamerscore;
}

void TriggerTest(rex::Runtime* runtime, bool rare) {
  if (!runtime || !runtime->kernel_state()) {
    return;
  }
  auto& am = runtime->kernel_state()->achievements();
  const auto existing = am.ListAchievements();
  static size_t test_cursor = 0;

  rex::system::AchievementInfo info;
  info.id = rare ? 0xFFFFF002u : 0xFFFFF001u;
  if (!existing.empty()) {
    // Usar un logro real del XDBF del juego para probar su icono, nombre, descripcion y XP reales.
    const auto& src = existing[test_cursor % existing.size()];
    ++test_cursor;
    info.image_id = src.image_id;
    info.icon_path = src.icon_path;
    info.gamerscore = src.gamerscore ? src.gamerscore : 50;
    info.label = DisplayName(src, runtime);
    info.description = DisplayDescription(src, runtime);
    info.flags = rare ? (src.flags | 1u) : (src.flags & ~1u);
  } else {
    const bool es = re_wor::de::Get().game.language == "es";
    info.label = rare ? (es ? "Logro raro de prueba" : "Rare Test Achievement")
                      : (es ? "Logro de prueba" : "Test Achievement");
    info.description = rare ? (es ? "Completa una cancion en Experto al 100%" : "Complete a song on Expert 100%")
                            : (es ? "Desbloquea tu primer logro en Warriors of Rock" : "Unlock your first achievement in Warriors of Rock");
    info.gamerscore = 50;
    info.flags = rare ? 1u : 0u;
    info.icon_path = (re_wor::core::get_assets_directory() / "achievement_fx" / "trophy.png").string();
  }
  am.RegisterAchievement(info);
  am.ShowAchievementNotification(info.id);
}

namespace {

// Sonido de desbloqueo (WAV en assets/achievement_fx).
bool IsXbox360Style() { return re_wor::de::Get().visual.achievements == "xbox360"; }

#ifdef _WIN32
void PlayUnlockSound(bool rare, bool x360) {
  const auto base = re_wor::core::get_assets_directory() / "achievement_fx";
  const auto path = x360 ? (base / "x360" / "AchievementSound.wav")
                         : (base / (rare ? "XboxOneRareAchievement.wav" : "XboxAchievement.wav"));
  PlaySoundW(path.wstring().c_str(), nullptr, SND_FILENAME | SND_ASYNC | SND_NODEFAULT);
}
#else
void PlayUnlockSound(bool, bool) {}
#endif

}  // namespace

XboxToastDialog::XboxToastDialog(rex::ui::ImGuiDrawer* drawer,
                                 rex::ui::ImmediateDrawer* immediate_drawer,
                                 rex::Runtime* runtime)
    : AchievementNotificationDialog(drawer),
      icon_cache_(immediate_drawer, runtime),
      immediate_drawer_(immediate_drawer),
      runtime_(runtime) {
  LoadFx(runtime);
}

XboxToastDialog::~XboxToastDialog() {}

void XboxToastDialog::EnsureAssetsLoaded() {
  if (assets_tried_ || !immediate_drawer_) {
    return;
  }
  assets_tried_ = true;
  brilliant_tex_ = LoadAssetPng(immediate_drawer_, "spritesheet.png");
  xbox_tex_ = LoadAssetPng(immediate_drawer_, "xbox.png");
  g_tex_ = LoadAssetPng(immediate_drawer_, "G.png");
  trophy_tex_ = LoadAssetPng(immediate_drawer_, "trophy.png");
}

rex::ui::ImmediateTexture* XboxToastDialog::GetX360Frame(int idx) {
  if (idx < 0 || idx >= 184 || !immediate_drawer_) {
    return nullptr;
  }
  if (x360_frames_.size() != 184) {
    x360_frames_.resize(184);
    x360_tried_.assign(184, false);
  }
  if (!x360_tried_[idx]) {
    x360_tried_[idx] = true;
    std::string num = std::to_string(idx + 1);
    while (num.size() < 3) num = "0" + num;
    const std::string rel = "x360/" + num + ".png";
    x360_frames_[idx] = LoadAssetPng(immediate_drawer_, rel.c_str());
  }
  return x360_frames_[idx].get();
}

void XboxToastDialog::Push(const rex::system::AchievementEvent& event) {
  PlayUnlockSound(IsRare(event.achievement), IsXbox360Style());
  std::lock_guard<std::mutex> lock(mutex_);
  queue_.push_back({event, std::chrono::steady_clock::now()});
}

void XboxToastDialog::OnDraw(ImGuiIO& io) {
  const bool x360 = IsXbox360Style();
  const float duration = x360 ? kDisplaySeconds360 : kDisplaySecondsOne;
  auto now = std::chrono::steady_clock::now();

  PendingToast toast;
  float age = 0.0f;
  {
    std::lock_guard<std::mutex> lock(mutex_);
    while (!queue_.empty()) {
      if (!queue_.front().visible_since) {
        queue_.front().visible_since = now;
      }
      age = std::chrono::duration<float>(now - *queue_.front().visible_since).count();
      if (age >= duration) {
        queue_.pop_front();
      } else {
        break;
      }
    }
    if (queue_.empty()) {
      return;
    }
    toast = queue_.front();
  }

  EnsureAssetsLoaded();
  if (x360) {
    DrawXbox360(io, toast.event.achievement, age);
  } else {
    DrawXboxOne(io, toast.event.achievement, age);
  }
}

void XboxToastDialog::DrawXbox360(ImGuiIO& io, const rex::system::AchievementInfo& info, float age) {
  const int fi = std::clamp(static_cast<int>(age * 30.0f), 0, 183);
  const float W = 620.0f, H = 120.0f, pad = 12.0f;
  ImGui::SetNextWindowPos(ImVec2((io.DisplaySize.x - W) * 0.5f, pad), ImGuiCond_Always);
  ImGui::SetNextWindowSize(ImVec2(W, H), ImGuiCond_Always);
  const ImGuiWindowFlags flags = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoNav |
                                 ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                                 ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoBackground;
  if (!ImGui::Begin("##ach_fx_360", nullptr, flags)) {
    ImGui::End();
    return;
  }
  ImDrawList* dl = ImGui::GetWindowDrawList();
  const ImVec2 o = ImGui::GetWindowPos();

  if (rex::ui::ImmediateTexture* bg = GetX360Frame(fi)) {
    dl->AddImage(reinterpret_cast<ImTextureID>(bg), o, ImVec2(o.x + W, o.y + H));
  }

  // Logo del logro en el hueco del circulo (41, 35, 49x49) con logoAlpha(fi) de index.html.
  auto logo_alpha = [](int f) -> float {
    if (f == 24 || f == 51 || f == 84 || f == 111 || f == 144 || f == 161) return 0.25f;
    if (f == 25 || f == 50 || f == 85 || f == 110 || f == 145 || f == 160) return 0.50f;
    if (f == 26 || f == 49 || f == 86 || f == 109 || f == 146 || f == 159) return 0.75f;
    if ((f >= 27 && f <= 48) || (f >= 87 && f <= 108) || (f >= 147 && f <= 158)) return 1.0f;
    return 0.0f;
  };
  const float la = logo_alpha(fi);
  rex::ui::ImmediateTexture* icon = icon_cache_.GetIcon(info);
  if (!icon) icon = trophy_tex_.get();
  if (icon && la > 0.01f) {
    const ImU32 icol = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, la));
    dl->AddImageRounded(reinterpret_cast<ImTextureID>(icon),
                        ImVec2(o.x + 41.0f, o.y + 35.0f),
                        ImVec2(o.x + 90.0f, o.y + 84.0f),
                        ImVec2(0, 0), ImVec2(1, 1), icol, 8.0f);
  }

  // Texto (modo 'once': titulo 10..96, descripcion 97..175).
  auto pick = [&](int a0, int a1, int b0, int b1, int c0, int c1, int lo, int hi) -> float {
    if (fi == a0 || fi == a1) return 64.0f / 255.0f;
    if (fi == b0 || fi == b1) return 128.0f / 255.0f;
    if (fi == c0 || fi == c1) return 192.0f / 255.0f;
    if (fi >= lo && fi <= hi) return 1.0f;
    return 0.0f;
  };
  const float ta = pick(10, 96, 11, 95, 12, 94, 13, 93);
  const float da = pick(97, 175, 98, 174, 99, 173, 100, 172);
  ImFont* font = ImGui::GetFont();
  const bool rare = IsRare(info);
  if (ta > 0.01f) {
    const ImU32 col = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, ta));
    dl->AddText(font, 24.0f, ImVec2(o.x + 120.0f, o.y + 28.0f), col, LocalizedUnlockTitle(rare));
    const std::string line2 =
        FitEllipsis(font, 24.0f, 460.0f,
                    std::to_string(DisplayScore(info)) + "G - " + DisplayName(info, runtime_));
    dl->AddText(font, 24.0f, ImVec2(o.x + 120.0f, o.y + 62.0f), col, line2.c_str());
  } else if (da > 0.01f) {
    const ImU32 col = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, da));
    std::string desc = DisplayDescription(info, runtime_);
    if (desc.empty()) desc = DisplayName(info, runtime_);
    const std::string line = FitEllipsis(font, 20.0f, 470.0f, desc);
    const ImVec2 ts = font->CalcTextSizeA(20.0f, FLT_MAX, 0.0f, line.c_str());
    dl->AddText(font, 20.0f, ImVec2(o.x + 335.0f - ts.x * 0.5f, o.y + 59.0f - ts.y * 0.5f),
                col, line.c_str());
  }

  ImGui::End();
}

void XboxToastDialog::DrawXboxOne(ImGuiIO& io, const rex::system::AchievementInfo& info, float age) {
  const bool rare = IsRare(info);
  const float t = Clamp01(age / kDisplaySecondsOne);

  // ---- Layout (estilo Xbox One CSS: 75px circulo, banner hasta 420px, ARRIBA centrado) ----
  const float W = 420.0f, H = 110.0f, pad = 18.0f;
  ImGui::SetNextWindowPos(ImVec2((io.DisplaySize.x - W) * 0.5f, pad), ImGuiCond_Always);
  ImGui::SetNextWindowSize(ImVec2(W, H), ImGuiCond_Always);
  const ImGuiWindowFlags flags = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_NoNav |
                                 ImGuiWindowFlags_NoMove | ImGuiWindowFlags_NoSavedSettings |
                                 ImGuiWindowFlags_NoInputs | ImGuiWindowFlags_NoBackground;
  if (!ImGui::Begin("##ach_fx", nullptr, flags)) {
    ImGui::End();
    return;
  }
  ImDrawList* dl = ImGui::GetWindowDrawList();
  const ImVec2 o = ImGui::GetWindowPos();

  // ---- Colores exactos del CSS (#39960C -> #42ae0e) ----
  const ImVec4 c_dark(0.2235f, 0.5882f, 0.0471f, 1.0f);   // #39960C
  const ImVec4 c_bright(0.2588f, 0.6824f, 0.0549f, 1.0f); // #42ae0e
  const ImVec4 c_ring1(0.2510f, 0.6627f, 0.0549f, 1.0f);  // #40a90e
  const ImVec4 c_ring2(0.1961f, 0.5137f, 0.0392f, 1.0f);  // #32830a

  const float expand_u = Seg(t, 0.11f, 0.24f);
  const float collapse_u = Seg(t, 0.85f, 0.89f);
  const float open_u = expand_u * (1.0f - collapse_u);
  const ImVec4 c_curr = LerpColor(c_dark, c_bright, open_u);

  // ---- Banner (capsula verde 75px -> W -> 75px) ----
  const float circle_d = 75.0f;
  const float r = circle_d * 0.5f;
  const float banner_y = (H - circle_d) * 0.5f;
  const float banner_w = Lerp(circle_d, W, open_u);
  float banner_alpha = 0.0f;
  if (t >= 0.02f && t < 0.89f) {
    banner_alpha = t < 0.04f ? Lin(t, 0.02f, 0.04f) : 1.0f;
  } else if (t >= 0.89f && t <= 0.90f) {
    banner_alpha = 1.0f - Lin(t, 0.89f, 0.90f);
  }
  const float bx = (W - banner_w) * 0.5f;
  if (banner_w > 1.0f && banner_alpha > 0.001f) {
    dl->AddRectFilled(
        ImVec2(o.x + bx, o.y + banner_y),
        ImVec2(o.x + bx + banner_w, o.y + banner_y + circle_d),
        ImGui::ColorConvertFloat4ToU32(ImVec4(c_curr.x, c_curr.y, c_curr.z, banner_alpha)),
        r);
  }

  // ---- Texto deslizable dentro del banner (textSlide: 20%-25% entra, 79%-84% sale) ----
  float text_alpha = 0.0f;
  float text_dy = 0.0f;
  if (t >= 0.20f && t < 0.25f) {
    const float u = Seg(t, 0.20f, 0.25f);
    text_alpha = u;
    text_dy = Lerp(85.0f, 0.0f, u);
  } else if (t >= 0.25f && t <= 0.79f) {
    text_alpha = 1.0f;
    text_dy = 0.0f;
  } else if (t > 0.79f && t <= 0.84f) {
    const float u = Seg(t, 0.79f, 0.84f);
    text_alpha = 1.0f - u;
    text_dy = Lerp(0.0f, -115.0f, u);
  }

  if (text_alpha > 0.01f && banner_w > circle_d + 16.0f) {
    dl->PushClipRect(ImVec2(o.x + bx + circle_d + 4.0f, o.y + banner_y),
                     ImVec2(o.x + bx + banner_w - 14.0f, o.y + banner_y + circle_d), true);

    ImFont* font = ImGui::GetFont();
    const float text_x = o.x + circle_d + 16.0f;
    const float max_w = W - (circle_d + 16.0f) - 18.0f;
    const ImU32 col_white = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, text_alpha));
    const ImU32 col_soft = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, text_alpha * 0.92f));
    const ImU32 col_desc = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, text_alpha * 0.82f));

    // Linea 1: Tipo de logro ("Achievement unlocked" / "Rare achievement unlocked", localizado)
    const char* title = LocalizedUnlockTitle(rare);
    dl->AddText(font, 13.0f, ImVec2(text_x, o.y + banner_y + 9.0f + text_dy), col_white, title);

    // Linea 2: Icono G + XP/Gamerscore - Nombre del logro
    const float row2_y = o.y + banner_y + 26.0f + text_dy;
    float x_cursor = text_x;
    if (g_tex_) {
      const float g_sz = 16.0f;
      dl->AddImage(reinterpret_cast<ImTextureID>(g_tex_.get()),
                   ImVec2(x_cursor, row2_y + 1.0f),
                   ImVec2(x_cursor + g_sz, row2_y + 1.0f + g_sz),
                   ImVec2(0, 0), ImVec2(1, 1), col_white);
      x_cursor += g_sz + 5.0f;
    }
    const std::string score_prefix =
        (g_tex_ ? "" : "G ") + std::to_string(DisplayScore(info)) + " - ";
    const std::string name = DisplayName(info, runtime_);
    const std::string line2 =
        FitEllipsis(font, 15.0f, std::max(40.0f, (o.x + W - 18.0f) - x_cursor), score_prefix + name);
    dl->AddText(font, 15.0f, ImVec2(x_cursor, row2_y), col_soft, line2.c_str());

    // Linea 3: Descripcion del logro
    std::string desc = DisplayDescription(info, runtime_);
    if (!desc.empty()) {
      const std::string line3 = FitEllipsis(font, 12.5f, max_w, desc);
      dl->AddText(font, 12.5f, ImVec2(text_x, o.y + banner_y + 47.0f + text_dy), col_desc, line3.c_str());
    }

    dl->PopClipRect();
  }

  // ---- Circulo (0%-11% crece en centro, 11%-24% va a la izquierda, 85%-89% vuelve, 89%-99% sale) ----
  float circle_scale = 0.0f;
  float circle_alpha = 1.0f;
  if (t < 0.01f) {
    circle_scale = 0.1f;
    circle_alpha = 0.0f;
  } else if (t < 0.04f) {
    const float u = Lin(t, 0.01f, 0.04f);
    circle_scale = Lerp(0.1f, 1.1f, u);
    circle_alpha = u;
  } else if (t < 0.05f) {
    circle_scale = Lerp(1.1f, 1.0f, Lin(t, 0.04f, 0.05f));
  } else if (t <= 0.94f) {
    circle_scale = 1.0f;
  } else if (t < 0.96f) {
    circle_scale = Lerp(1.0f, 1.1f, Lin(t, 0.94f, 0.96f));
  } else if (t < 0.98f) {
    circle_scale = Lerp(1.1f, 0.1f, Lin(t, 0.96f, 0.98f));
  } else if (t < 0.99f) {
    circle_scale = 0.1f;
    circle_alpha = 1.0f - Lin(t, 0.98f, 0.99f);
  } else {
    circle_scale = 0.0f;
    circle_alpha = 0.0f;
  }

  if (circle_scale > 0.01f && circle_alpha > 0.001f) {
    const float cx_center = o.x + W * 0.5f;
    const float cx_left = o.x + r;
    const float cx = Lerp(cx_center, cx_left, open_u);
    const float cy = o.y + H * 0.5f;
    const float cur_r = r * circle_scale;

    // Anillos de pulso (scale_circle_1: 0%-10% y 90%-100%)
    auto draw_pulse = [&](float local_t, const ImVec4& col) {
      if (local_t < 0.0f || local_t > 0.10f) return;
      float s = 0.0f, a = 0.0f;
      if (local_t < 0.05f) {
        s = Lin(local_t, 0.0f, 0.05f);
        a = local_t < 0.02f ? Lin(local_t, 0.0f, 0.02f) : Lerp(1.0f, 0.8f, Lin(local_t, 0.02f, 0.05f));
      } else if (local_t < 0.06f) {
        s = 1.0f;
        a = Lerp(0.8f, 0.0f, Lin(local_t, 0.05f, 0.06f));
      }
      if (a > 0.01f && s > 0.01f) {
        dl->AddCircleFilled(ImVec2(cx, cy), r * 1.25f * s,
                            ImGui::ColorConvertFloat4ToU32(ImVec4(col.x, col.y, col.z, a * circle_alpha)));
      }
    };
    draw_pulse(t, c_ring1);
    draw_pulse(t - (0.1f / kDisplaySecondsOne), c_ring2);
    draw_pulse(t - 0.90f, c_ring1);
    draw_pulse(t - 0.90f - (0.1f / kDisplaySecondsOne), c_ring2);

    // Circulo base
    dl->AddCircleFilled(ImVec2(cx, cy), cur_r,
                        ImGui::ColorConvertFloat4ToU32(ImVec4(c_curr.x, c_curr.y, c_curr.z, circle_alpha)));

    // Rare: spritesheet "brilliant" (22050x150, 147 frames, 2.0s..9.4s) recortado al circulo
    if (rare && brilliant_tex_) {
      float br_alpha = 0.0f;
      if (t >= 0.20f && t <= 0.90f) {
        br_alpha = 1.0f;
      } else if (t > 0.90f && t <= 0.95f) {
        br_alpha = 1.0f - Lin(t, 0.90f, 0.95f);
      }
      if (br_alpha > 0.01f) {
        const float br_t = Clamp01((age - 2.0f) / 7.4f);
        const int frame = std::clamp(static_cast<int>(br_t * 147.0f), 0, 146);
        const float u0 = frame / 147.0f, u1 = (frame + 1) / 147.0f;
        const ImU32 bcol = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, br_alpha * circle_alpha));
        dl->AddImageRounded(reinterpret_cast<ImTextureID>(brilliant_tex_.get()),
                            ImVec2(cx - cur_r, cy - cur_r), ImVec2(cx + cur_r, cy + cur_r),
                            ImVec2(u0, 0), ImVec2(u1, 1), bcol, cur_r);
      }
    }

    // Logo Xbox (0%-23% y 90%-100%)
    if (xbox_tex_) {
      float xbox_alpha = 0.0f;
      if (t <= 0.19f) {
        xbox_alpha = 1.0f;
      } else if (t < 0.23f) {
        xbox_alpha = 1.0f - Lin(t, 0.19f, 0.23f);
      } else if (t >= 0.90f && t < 0.95f) {
        xbox_alpha = Lin(t, 0.90f, 0.95f);
      } else if (t >= 0.95f) {
        xbox_alpha = 1.0f;
      }
      if (xbox_alpha > 0.01f) {
        const float half = cur_r * 0.50f;
        const ImU32 xcol = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, xbox_alpha * circle_alpha));
        dl->AddImage(reinterpret_cast<ImTextureID>(xbox_tex_.get()),
                     ImVec2(cx - half, cy - half), ImVec2(cx + half, cy + half),
                     ImVec2(0, 0), ImVec2(1, 1), xcol);
      }
    }

    // Icono real del logro (XDBF/archivo, fallback trofeo): visible 20%-95%
    float icon_alpha = 0.0f;
    if (t >= 0.20f && t < 0.24f) {
      icon_alpha = Lin(t, 0.20f, 0.24f);
    } else if (t >= 0.24f && t <= 0.90f) {
      icon_alpha = 1.0f;
    } else if (t > 0.90f && t <= 0.95f) {
      icon_alpha = 1.0f - Lin(t, 0.90f, 0.95f);
    }
    rex::ui::ImmediateTexture* icon = icon_cache_.GetIcon(info);
    if (!icon) {
      icon = trophy_tex_.get();
    }
    if (icon && icon_alpha > 0.01f) {
      const float half = cur_r * 0.56f;
      const ImU32 icol = ImGui::ColorConvertFloat4ToU32(ImVec4(1.0f, 1.0f, 1.0f, icon_alpha * circle_alpha));
      if (icon == trophy_tex_.get()) {
        // El trofeo gira en Y (como rotateY del CSS)
        const float cs = std::cos(age * 1.0471975f);
        const float hx = std::max(1.0f, std::abs(cs)) * half;
        dl->AddImage(reinterpret_cast<ImTextureID>(icon),
                     ImVec2(cx - hx, cy - half), ImVec2(cx + hx, cy + half),
                     ImVec2(0, 0), ImVec2(1, 1), icol);
      } else {
        // Icono del logro recortado con esquinas suaves dentro del circulo
        dl->AddImageRounded(reinterpret_cast<ImTextureID>(icon),
                            ImVec2(cx - half, cy - half), ImVec2(cx + half, cy + half),
                            ImVec2(0, 0), ImVec2(1, 1), icol, half * 0.35f);
      }
    }
  }

  ImGui::End();
}

}  // namespace re_wor::de::achievementfx
