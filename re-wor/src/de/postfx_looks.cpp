// Looks de post-proceso de otros juegos (mods/postfx/*.toml). Ver postfx_looks.hpp.
#include "de/postfx_looks.hpp"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <map>
#include <mutex>
#include <toml++/toml.hpp>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"
#include "de/edfx.hpp"
#include "de/qb_bridge.hpp"

namespace re_wor::de::postfx {
namespace fs = std::filesystem;
namespace {

std::mutex g_mx;
std::shared_ptr<const Looks> g_looks = std::make_shared<Looks>();
std::map<std::string, fs::file_time_type> g_stamp;   // archivo -> fecha con la que se cargo
std::chrono::steady_clock::time_point g_next_check{};
std::atomic<uint32_t> g_script{0};

fs::path Root() { return re_wor::core::get_mods_directory() / "postfx"; }

float Num(const toml::table& t, const char* k, float d) {
  if (auto v = t[k].value<double>()) return static_cast<float>(*v);
  return d;
}
std::vector<float> Arr(const toml::table& t, const char* k) {
  std::vector<float> out;
  if (auto a = t[k].as_array())
    for (const auto& e : *a)
      if (auto v = e.value<double>()) out.push_back(static_cast<float>(*v));
  return out;
}

// bloom2 colormodulate (rgb * a) de cada juego va de ~0.3 (Metallica) a 75 (World Tour): escala logaritmica. Se
// resta el de Warriors of Rock (0.47 * 0.5 -> 0.075), que el motor sigue dibujando: solo se anade lo que falta.
float BloomOf(const toml::table& b) {
  const auto cm = Arr(b, "colormodulate");
  if (cm.size() < 4) return 0;
  const float rgb = (cm[0] + cm[1] + cm[2]) / 3, e = rgb * std::max(cm[3], 0.f);
  return std::clamp(std::log2(1 + e) / 4 - 0.075f, 0.f, 1.f);
}

Look Parse(const std::string& name, const toml::table& t) {
  Look L;
  L.name = name;
  if (auto p = t["perfil"].value<std::string>()) L.profile = qb_bridge::CalculateQbKey(*p);
  if (auto bs = t["bright_sat"].as_table()) {
    L.bright_sat = true;
    L.brightness = Num(*bs, "brightness", 1);
    L.contrast = Num(*bs, "contrast", 1);
    L.saturation = Num(*bs, "saturation", 1);
    const char* rows[3] = {"red", "green", "blue"};
    const char* cols[3] = {"r", "g", "b"};
    for (int i = 0; i < 3; ++i)
      for (int j = 0; j < 3; ++j)
        L.mix[i][j] = Num(*bs, (std::string(rows[i]) + "_mix_" + cols[j]).c_str(), i == j ? 1.f : 0.f);
  }
  if (auto b = t["bloom2"].as_table()) L.bloom = BloomOf(*b);
  if (auto v = t["vignette"].as_table()) {
    L.vig_alpha = std::clamp(Num(*v, "alpha", 0), 0.f, 1.f);
    L.vig_inner = Num(*v, "inner_radius", 0.5f);
    L.vig_outer = std::max(L.vig_inner + 0.01f, Num(*v, "outer_radius", 1));
    const auto c = Arr(*v, "color");
    for (int i = 0; i < 3 && i < static_cast<int>(c.size()); ++i) L.vig_color[i] = c[i];
  }
  // grano: noise2 de los juegos va de 0.08 (el de siempre, como WoR) a 0.2; el noise antiguo de Metallica a 1
  if (auto n = t["noise2"].as_table()) L.grain = std::max(L.grain, std::clamp((Num(*n, "intensity", 0) - 0.08f) * 5, 0.f, 1.f));
  if (auto n = t["noise"].as_table()) L.grain = std::max(L.grain, std::clamp(0.8f * Num(*n, "intensity", 0), 0.f, 1.f));
  if (auto k = t["inkblotch"].as_table()) {
    L.ink = true;
    const auto s = Arr(*k, "scratchcolor"), b = Arr(*k, "blotchcolor");
    for (int i = 0; i < 4; ++i) {
      if (i < static_cast<int>(s.size())) L.scratch[i] = s[i];
      if (i < static_cast<int>(b.size())) L.blotch[i] = b[i];
    }
    const float a = Num(*k, "intervala", 0), bb = Num(*k, "intervalb", 0);
    L.ink_interval = (a + bb) > 0.001f ? (a + bb) / 2 : 0.08f;
    // la textura se repite xtiling x ytiling veces: mas repeticiones, mas rayas y manchas
    L.ink_scratches = std::clamp(std::round(Num(*k, "ytiling", 1) * 1.5f), 1.f, 8.f);
    L.ink_blotches = std::clamp(std::round(Num(*k, "xtiling", 1) * 2), 0.f, 6.f);
  }
  return L;
}

void Reload(bool force) {
  const auto now = std::chrono::steady_clock::now();
  if (!force && now < g_next_check) return;
  g_next_check = now + std::chrono::seconds(2);
  std::error_code ec;
  std::map<std::string, fs::file_time_type> stamp;
  if (fs::is_directory(Root(), ec))
    for (const auto& e : fs::directory_iterator(Root(), ec))
      if (e.is_regular_file(ec) && e.path().extension() == ".toml") stamp[e.path().string()] = e.last_write_time(ec);
  {
    std::lock_guard lock(g_mx);
    if (!force && stamp == g_stamp) return;
  }
  auto looks = std::make_shared<Looks>();
  for (const auto& [file, _] : stamp) {
    try {
      auto t = toml::parse_file(file);
      size_t n = 0;
      for (auto& [k, v] : t) {
        if (auto tab = v.as_table()) {
          std::string name(k.str());
          std::transform(name.begin(), name.end(), name.begin(), [](unsigned char c) { return std::tolower(c); });
          looks->push_back(Parse(name, *tab));
          ++n;
        }
      }
      TRACE("[PostFX] " << fs::path(file).filename().string() << ": " << n << " look(s)");
    } catch (const std::exception& e) {
      TRACE("[PostFX] " << fs::path(file).filename().string() << " no se pudo leer: " << e.what());
    }
  }
  std::lock_guard lock(g_mx);
  g_stamp = std::move(stamp);
  g_looks = std::move(looks);
}

}  // namespace

std::shared_ptr<const Looks> All() {
  static std::once_flag once;
  std::call_once(once, [] { Reload(true); });
  Reload(false);
  std::lock_guard lock(g_mx);
  return g_looks;
}

const Look* Find(const Looks& all, const std::string& name) {
  for (const auto& l : all)
    if (l.name == name) return &l;
  return nullptr;
}

const Look* FindProfile(const Looks& all, uint32_t key) {
  if (!key) return nullptr;
  for (const auto& l : all)
    if (l.profile == key) return &l;
  return nullptr;
}

void Tick(uint8_t* base) {
  static std::string song;
  const std::string now = edfx::LoadedSongName();
  if (now != song) {   // cada cancion empieza sin el filtro de la anterior
    song = now;
    qb_bridge::WriteNameGlobal("re_postfx_look", base, 0);
    g_script.store(0);
    return;
  }
  static const uint32_t kNone = qb_bridge::CalculateQbKey("none");
  uint32_t v = 0;
  if (qb_bridge::ReadNameGlobal("re_postfx_look", base, &v) && (v == kNone ? 0u : v) != g_script.load()) {
    if (v == kNone) v = 0;
    g_script.store(v);
    const auto all = All();
    const Look* l = FindProfile(*all, v);
    TRACE("[PostFX] la cancion pide el perfil 0x" << std::hex << v << std::dec << ": "
                                                   << (l ? l->name : std::string(v ? "no esta en mods/postfx" : "ninguno")));
  }
}

uint32_t ScriptProfile() { return g_script.load(); }

}  // namespace re_wor::de::postfx
