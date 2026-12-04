#include <algorithm>
#include "de/de_config.hpp"
#include "de/qb_bridge.hpp"

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"

#include <fstream>
#include <sstream>

#include <rex/ui/keybinds.h>
#include <toml++/toml.hpp>

namespace re_wor::de {

namespace {

struct ActionInfo {
  const char* id;
  const char* label;
  const char* default_keys;
};

// Por defecto: estilo Clone Hero / GHWT:DE.
constexpr ActionInfo kActions[] = {
    // F1-F5 tambien son trastes (clasico de Guitar Hero en PC): por eso ningun atajo las usa.
    {"green", "Traste verde", "A,1,F1"},
    {"red", "Traste rojo", "S,2,F2,Escape"},
    {"yellow", "Traste amarillo", "J,3,F3"},
    {"blue", "Traste azul", "K,4,F4"},
    {"orange", "Traste naranja", "L,5,F5"},
    {"strum_up", "Rasgueo arriba", "Up"},
    {"strum_down", "Rasgueo abajo", "Down"},
    {"start", "Start / Pausa", "Return"},
    {"star_power", "Star Power (Select)", "Space,RShift"},
    {"whammy", "Palanca (whammy)", "RControl,Semicolon"},
    {"tilt", "Inclinacion (tilt)", "Backspace"},
    {"nav_left", "Menu izquierda", "Left"},
    {"nav_right", "Menu derecha", "Right"},
};
static_assert(sizeof(kActions) / sizeof(kActions[0]) == static_cast<int>(GuitarAction::kCount));

constexpr ActionInfo kPadActions[] = {
    {"a", "A (aceptar)", "Return"},
    {"b", "B (atras)", "Escape,Backspace"},
    {"x", "X", "X"},
    {"y", "Y", "Y"},
    {"start", "Start", "Space"},
    {"back", "Back", "Tab"},
    {"up", "Arriba", "Up"},
    {"down", "Abajo", "Down"},
    {"left", "Izquierda", "Left"},
    {"right", "Derecha", "Right"},
    {"lb", "LB", "Q"},
    {"rb", "RB", "E"},
};
static_assert(sizeof(kPadActions) / sizeof(kPadActions[0]) == static_cast<int>(PadAction::kCount));

// Bateria: pads en la fila de casa, pedal en la barra espaciadora (como GHWT:DE).
constexpr ActionInfo kDrumActions[] = {
    {"red", "Pad rojo", "S"},
    {"yellow", "Platillo amarillo", "D"},
    {"blue", "Pad azul", "J"},
    {"orange", "Platillo naranja", "K"},
    {"green", "Pad verde", "L"},
    {"kick", "Pedal (bombo)", "Space"},
    {"start", "Start / Pausa", "Return"},
    {"star_power", "Star Power", "Backspace"},
    {"up", "Menu arriba", "Up"},
    {"down", "Menu abajo", "Down"},
    {"left", "Menu izquierda", "Left"},
    {"right", "Menu derecha", "Right"},
};
static_assert(sizeof(kDrumActions) / sizeof(kDrumActions[0]) == static_cast<int>(DrumAction::kCount));

constexpr const char* kInstrumentIds[] = {"guitar", "bass", "drums", "vocals"};

Config g_config;
std::mutex g_mutex;
bool g_defaults_applied = false;

}  // namespace

void ResetKeysToDefaults(InputConfig& input) {
  for (int i = 0; i < static_cast<int>(GuitarAction::kCount); i++) {
    input.keys[i] = kActions[i].default_keys;
  }
  for (int i = 0; i < static_cast<int>(PadAction::kCount); i++) {
    input.pad_keys[i] = kPadActions[i].default_keys;
  }
}

void ResetPlayerKeys(PlayerSlotConfig& p, Instrument which) {
  if (which == Instrument::kGuitar || which == Instrument::kBass) {
    for (int i = 0; i < static_cast<int>(GuitarAction::kCount); i++) p.guitar_keys[i] = kActions[i].default_keys;
  } else if (which == Instrument::kDrums) {
    for (int i = 0; i < static_cast<int>(DrumAction::kCount); i++) p.drum_keys[i] = kDrumActions[i].default_keys;
  } else {
    for (int i = 0; i < static_cast<int>(PadAction::kCount); i++) p.pad_keys[i] = kPadActions[i].default_keys;
  }
}

const char* DefaultGuitarKeys(GuitarAction a) { return kActions[static_cast<int>(a)].default_keys; }
const char* DefaultDrumKeys(DrumAction a) { return kDrumActions[static_cast<int>(a)].default_keys; }
const char* DefaultPadKeys(PadAction a) { return kPadActions[static_cast<int>(a)].default_keys; }
const char* DrumActionId(DrumAction a) { return kDrumActions[static_cast<int>(a)].id; }
const char* DrumActionLabel(DrumAction a) { return kDrumActions[static_cast<int>(a)].label; }
const char* InstrumentId(Instrument i) {
  const int n = static_cast<int>(i);
  return n >= 0 && n < static_cast<int>(Instrument::kCount) ? kInstrumentIds[n] : "guitar";
}
Instrument InstrumentFromId(const std::string& id) {
  for (int i = 0; i < static_cast<int>(Instrument::kCount); i++) {
    if (id == kInstrumentIds[i]) return static_cast<Instrument>(i);
  }
  return Instrument::kGuitar;
}

const char* PadActionId(PadAction a) { return kPadActions[static_cast<int>(a)].id; }
const char* PadActionLabel(PadAction a) { return kPadActions[static_cast<int>(a)].label; }

const char* GuitarActionId(GuitarAction a) {
  return kActions[static_cast<int>(a)].id;
}

const char* GuitarActionLabel(GuitarAction a) {
  return kActions[static_cast<int>(a)].label;
}

Config& Get() {
  if (!g_defaults_applied) {
    g_defaults_applied = true;
    ResetKeysToDefaults(g_config.input);
    for (auto& pl : g_config.input.players) {
      for (int i = 0; i < static_cast<int>(Instrument::kCount); i++) ResetPlayerKeys(pl, static_cast<Instrument>(i));
    }
  }
  return g_config;
}

std::mutex& Mutex() {
  return g_mutex;
}

std::filesystem::path ConfigPath() {
  std::error_code ec;
  auto exe_cfg = re_wor::core::get_executable_directory() / "re_wor_de.toml";
  if (std::filesystem::exists(exe_cfg, ec)) {
    return exe_cfg;
  }
  auto base_cfg = re_wor::core::get_base_directory() / "re_wor_de.toml";
  if (std::filesystem::exists(base_cfg, ec)) {
    return base_cfg;
  }
  return exe_cfg;
}

void Load() {
  std::lock_guard lock(g_mutex);
  Config& c = Get();
  auto path = ConfigPath();
  std::error_code ec;
  if (!std::filesystem::exists(path, ec)) {
    TRACE("[DE::Config] No existe " << path.string() << ", se creara con valores por defecto");
    return;
  }
  try {
    toml::table tbl = toml::parse_file(path.string());

    if (auto in = tbl["input"].as_table()) {
      c.input.backend = (*in)["backend"].value_or(c.input.backend);
      c.input.keyboard_guitar = (*in)["keyboard_guitar"].value_or(c.input.keyboard_guitar);
      c.input.keyboard_gamepad = (*in)["keyboard_gamepad"].value_or(c.input.keyboard_gamepad);
      c.input.keyboard_guitar_subtype =
          (*in)["keyboard_guitar_subtype"].value_or(c.input.keyboard_guitar_subtype);
      if (auto keys = (*in)["keys"].as_table()) {
        for (int i = 0; i < static_cast<int>(GuitarAction::kCount); i++) {
          if (auto v = (*keys)[kActions[i].id].value<std::string>()) {
            c.input.keys[i] = *v;
          }
        }
      }
      if (auto keys = (*in)["pad_keys"].as_table()) {
        for (int i = 0; i < static_cast<int>(PadAction::kCount); i++) {
          if (auto v = (*keys)[kPadActions[i].id].value<std::string>()) c.input.pad_keys[i] = *v;
        }
      }
      // Cada jugador parte de las teclas globales (las que ya tuviera configuradas); su tabla las sustituye
      for (auto& pl : c.input.players) {
        for (int a = 0; a < static_cast<int>(GuitarAction::kCount); a++) pl.guitar_keys[a] = c.input.keys[a];
        for (int a = 0; a < static_cast<int>(PadAction::kCount); a++) pl.pad_keys[a] = c.input.pad_keys[a];
      }
      // Sin [[input.players]] (configuraciones antiguas): el jugador 1 usa cualquier teclado como guitarra
      c.input.players[0].keyboard = c.input.keyboard_guitar ? "*" : "";
      if (auto pl = (*in)["players"].as_array()) {
        for (size_t i = 0; i < pl->size() && i < static_cast<size_t>(kMaxPlayers); i++) {
          auto* t = (*pl)[i].as_table();
          if (!t) continue;
          PlayerSlotConfig& p = c.input.players[i];
          p.keyboard = (*t)["keyboard"].value_or(p.keyboard);
          p.keyboard_name = (*t)["keyboard_name"].value_or(p.keyboard_name);
          p.keyboard_mode = (*t)["keyboard_mode"].value_or(p.keyboard_mode);
          if (p.keyboard_mode != "pad") p.keyboard_mode = "guitar";
          p.instrument = (*t)["instrument"].value_or(std::string(p.keyboard_mode == "pad" ? "vocals" : "guitar"));
          p.instrument = InstrumentId(InstrumentFromId(p.instrument));
          if (auto k = (*t)["guitar_keys"].as_table()) {
            for (int a = 0; a < static_cast<int>(GuitarAction::kCount); a++)
              if (auto v = (*k)[kActions[a].id].value<std::string>()) p.guitar_keys[a] = *v;
          }
          if (auto k = (*t)["drum_keys"].as_table()) {
            for (int a = 0; a < static_cast<int>(DrumAction::kCount); a++)
              if (auto v = (*k)[kDrumActions[a].id].value<std::string>()) p.drum_keys[a] = *v;
          }
          if (auto k = (*t)["pad_keys"].as_table()) {
            for (int a = 0; a < static_cast<int>(PadAction::kCount); a++)
              if (auto v = (*k)[kPadActions[a].id].value<std::string>()) p.pad_keys[a] = *v;
          }
          p.pad = (*t)["pad"].value_or(p.pad);
          p.pad_name = (*t)["pad_name"].value_or(p.pad_name);
          p.mic = (*t)["mic"].value_or(p.mic);
          p.mic_name = (*t)["mic_name"].value_or(p.mic_name);
          p.mic_gain = static_cast<float>((*t)["mic_gain"].value_or(static_cast<double>(p.mic_gain)));
          if (!(p.mic_gain > 0.05f && p.mic_gain < 8.0f)) p.mic_gain = 1.0f;
        }
      }
    }

    if (auto mods = tbl["mods"].as_array()) {
      c.mods.clear();
      for (auto& node : *mods) {
        if (auto t = node.as_table()) {
          ModEntryConfig m;
          m.folder = (*t)["folder"].value_or(std::string());
          m.enabled = (*t)["enabled"].value_or(true);
          if (!m.folder.empty()) c.mods.push_back(m);
        }
      }
    }

    if (auto dev = tbl["dev"].as_table()) {
      c.dev.log_file_opens = (*dev)["log_file_opens"].value_or(c.dev.log_file_opens);
      c.dev.show_fps = (*dev)["show_fps"].value_or(c.dev.show_fps);
      c.dev.debug_build = (*dev)["debug_build"].value_or(c.dev.debug_build);
      c.dev.live_reload = (*dev)["live_reload"].value_or(c.dev.live_reload);
      c.dev.auto_skip_intro = (*dev)["auto_skip_intro"].value_or(c.dev.auto_skip_intro);
      c.dev.uncapped_fps = (*dev)["uncapped_fps"].value_or(c.dev.uncapped_fps);
      c.dev.target_refresh_rate = (*dev)["target_refresh_rate"].value_or(c.dev.target_refresh_rate);
      c.dev.bridge_port = (*dev)["bridge_port"].value_or(c.dev.bridge_port);
    }
    if (auto hk = tbl["hotkeys"].as_table()) {
      auto rd = [&](const char* k, std::string& v) { v = (*hk)[k].value_or(v); };
      rd("panel", c.hotkeys.panel);
      rd("fullscreen", c.hotkeys.fullscreen);
      rd("perf_overlay", c.hotkeys.perf_overlay);
      rd("settings", c.hotkeys.settings);
      rd("console", c.hotkeys.console);
      rd("achievements", c.hotkeys.achievements);
      rd("skip_intro", c.hotkeys.skip_intro);
      rd("debug_menu", c.hotkeys.debug_menu);
    }
    if (auto game = tbl["game"].as_table()) {
      c.game.language = (*game)["language"].value_or(c.game.language);
      if (c.game.language != "es" && c.game.language != "fr" && c.game.language != "de" && c.game.language != "it")
        c.game.language = "en";
      c.game.game_path = (*game)["game_path"].value_or(c.game.game_path);
      c.game.ui_theme = (*game)["ui_theme"].value_or(c.game.ui_theme);
    }
    if (auto vis = tbl["visual"].as_table()) {
      c.visual.menus = (*vis)["menus"].value_or(c.visual.menus);
      c.visual.hud = (*vis)["hud"].value_or(c.visual.hud);
      c.visual.setlist = (*vis)["setlist"].value_or(c.visual.setlist);
    }
    if (auto band = tbl["band"].as_table()) {
      c.band.vocalist = NormalizeRockerName((*band)["vocalist"].value_or(c.band.vocalist));
      c.band.drummer = NormalizeRockerName((*band)["drummer"].value_or(c.band.drummer));
      c.band.bassist = NormalizeRockerName((*band)["bassist"].value_or(c.band.bassist));
      c.band.guitarist = NormalizeRockerName((*band)["guitarist"].value_or(c.band.guitarist));
      if (auto s = (*band)["singer"].value<std::string>()) c.band.vocalist = NormalizeRockerName(*s);
    }
    if (auto perf = tbl["performance"].as_table()) {
      c.perf.trace_probes = (*perf)["trace_probes"].value_or(c.perf.trace_probes);
      c.perf.above_normal_priority =
          (*perf)["above_normal_priority"].value_or(c.perf.above_normal_priority);
    }
    if (auto gfx = tbl["graphics"].as_table()) {
      c.graphics.backend = (*gfx)["backend"].value_or(c.graphics.backend);
      c.graphics.render_target_path =
          (*gfx)["render_target_path"].value_or(c.graphics.render_target_path);
      c.graphics.resolution_scale =
          static_cast<int>((*gfx)["resolution_scale"].value_or(c.graphics.resolution_scale));
      c.graphics.texture_cache_mb =
          static_cast<int>((*gfx)["texture_cache_mb"].value_or(c.graphics.texture_cache_mb));
      c.graphics.async_pipeline_compile =
          (*gfx)["async_pipeline_compile"].value_or(c.graphics.async_pipeline_compile);
      auto& g = c.graphics;
      g.resolution = (*gfx)["resolution"].value_or(g.resolution);
      g.window_mode = static_cast<int>((*gfx)["window_mode"].value_or(g.window_mode));
      g.refresh_hz = static_cast<int>((*gfx)["refresh_hz"].value_or(g.refresh_hz));
      g.upscale = (*gfx)["upscale"].value_or(g.upscale);
      g.msaa2x = (*gfx)["msaa2x"].value_or(g.msaa2x);
      g.fxaa = (*gfx)["fxaa"].value_or(g.fxaa);
      g.aniso = std::clamp(static_cast<int>((*gfx)["aniso"].value_or(g.aniso)), 0, 4);
      g.post_fx = (*gfx)["post_fx"].value_or(g.post_fx);
      g.perf_detail = (*gfx)["perf_detail"].value_or(g.perf_detail);
      if (g.backend != "vulkan" && g.backend != "d3d11") g.backend = "d3d12";
      g.pipeline_mode = (*gfx)["pipeline_mode"].value_or(g.pipeline_mode);
      if (g.pipeline_mode != "hybrid" && g.pipeline_mode != "emulated") g.pipeline_mode = "full";
      // preset guardado; si falta (configuracion vieja) se deduce de los valores
      g.preset = (*gfx)["preset"] ? std::clamp(static_cast<int>((*gfx)["preset"].value_or(4)), 0, 4) : g.MatchPreset();
      if (g.preset < 4 && g.MatchPreset() != g.preset) g.preset = 4;
      g.letterbox = (*gfx)["letterbox"].value_or(g.letterbox);
      g.vsync = (*gfx)["vsync"].value_or(g.vsync);
      g.show_fps = (*gfx)["show_fps"].value_or(g.show_fps);
      auto rf = [&](const char* k, float& v, float lo, float hi) {
        v = std::clamp(static_cast<float>((*gfx)[k].value_or(static_cast<double>(v))), lo, hi);
      };
      rf("sharpness", g.sharpness, 0, 1);
      rf("bloom", g.bloom, 0, 1);
      rf("glow", g.glow, 0, 1);
      rf("brightness", g.brightness, -1, 1);
      rf("contrast", g.contrast, -1, 1);
      rf("saturation", g.saturation, -1, 1);
      rf("vignette", g.vignette, 0, 1);
      rf("grain", g.grain, 0, 1);
      rf("blur", g.blur, 0, 1);
      g.crowd = std::clamp(static_cast<int>((*gfx)["crowd"].value_or(g.crowd)), 0, 3);
      g.particles = std::clamp(static_cast<int>((*gfx)["particles"].value_or(g.particles)), 0, 3);
      g.window_mode = std::clamp(g.window_mode, 0, 2);
      g.refresh_hz = std::clamp(g.refresh_hz, 30, 240);
    }
    TRACE("[DE::Config] Cargado " << path.string());
  } catch (const toml::parse_error& e) {
    TRACE("[DE::Config] Error al leer " << path.string() << ": " << e.description()
          << " (se usan valores por defecto)");
  }
}

std::string HotkeyOr(const std::string& key, const char* fallback) {
  const auto vk = key.empty() ? rex::ui::VirtualKey::kNone : rex::ui::ParseVirtualKey(key);
  // F1-F5 son de los trastes: un atajo ahi se comeria la tecla en mitad de la cancion.
  const bool reserved = vk == rex::ui::VirtualKey::kF1 || vk == rex::ui::VirtualKey::kF2 ||
                        vk == rex::ui::VirtualKey::kF3 || vk == rex::ui::VirtualKey::kF4 ||
                        vk == rex::ui::VirtualKey::kF5;
  if (vk != rex::ui::VirtualKey::kNone && !reserved) return key;
  return fallback;
}

bool Save() {
  std::lock_guard lock(g_mutex);
  Config& c = Get();

  toml::table keys;
  for (int i = 0; i < static_cast<int>(GuitarAction::kCount); i++) {
    keys.insert(kActions[i].id, c.input.keys[i]);
  }
  toml::table input{
      {"backend", c.input.backend},
      {"keyboard_guitar", !c.input.players[0].keyboard.empty()},
      {"keyboard_gamepad", c.input.keyboard_gamepad},
      {"keyboard_guitar_subtype", c.input.keyboard_guitar_subtype},
  };
  input.insert("keys", std::move(keys));
  toml::table pad_keys;
  for (int i = 0; i < static_cast<int>(PadAction::kCount); i++) pad_keys.insert(kPadActions[i].id, c.input.pad_keys[i]);
  input.insert("pad_keys", std::move(pad_keys));
  toml::array players;
  for (const PlayerSlotConfig& p : c.input.players) {
    toml::table gk, dk, pk;
    for (int a = 0; a < static_cast<int>(GuitarAction::kCount); a++) gk.insert(kActions[a].id, p.guitar_keys[a]);
    for (int a = 0; a < static_cast<int>(DrumAction::kCount); a++) dk.insert(kDrumActions[a].id, p.drum_keys[a]);
    for (int a = 0; a < static_cast<int>(PadAction::kCount); a++) pk.insert(kPadActions[a].id, p.pad_keys[a]);
    toml::table t{{"keyboard", p.keyboard},     {"keyboard_name", p.keyboard_name},
                  {"instrument", p.instrument}, {"pad", p.pad},
                  {"pad_name", p.pad_name},     {"mic", p.mic},
                  {"mic_name", p.mic_name},     {"mic_gain", static_cast<double>(p.mic_gain)}};
    t.insert("guitar_keys", std::move(gk));
    t.insert("drum_keys", std::move(dk));
    t.insert("pad_keys", std::move(pk));
    players.push_back(std::move(t));
  }
  input.insert("players", std::move(players));

  toml::array mods;
  for (auto& m : c.mods) {
    mods.push_back(toml::table{{"folder", m.folder}, {"enabled", m.enabled}});
  }

  toml::table dev{{"log_file_opens", c.dev.log_file_opens},
                  {"show_fps", c.dev.show_fps},
                  {"debug_build", c.dev.debug_build},
                  {"live_reload", c.dev.live_reload},
                  {"auto_skip_intro", c.dev.auto_skip_intro},
                  {"uncapped_fps", c.dev.uncapped_fps},
                  {"target_refresh_rate", c.dev.target_refresh_rate},
                  {"bridge_port", c.dev.bridge_port}};

  toml::table perf{{"trace_probes", c.perf.trace_probes},
                    {"above_normal_priority", c.perf.above_normal_priority}};

  toml::table gfx{{"backend", c.graphics.backend},
                  {"pipeline_mode", c.graphics.pipeline_mode},
                  {"render_target_path", c.graphics.render_target_path},
                  {"resolution_scale", c.graphics.resolution_scale},
                  {"texture_cache_mb", c.graphics.texture_cache_mb},
                  {"async_pipeline_compile", c.graphics.async_pipeline_compile},
                  {"resolution", c.graphics.resolution},
                  {"window_mode", c.graphics.window_mode},
                  {"refresh_hz", c.graphics.refresh_hz},
                  {"upscale", c.graphics.upscale},
                  {"sharpness", static_cast<double>(c.graphics.sharpness)},
                  {"msaa2x", c.graphics.msaa2x},
                  {"fxaa", c.graphics.fxaa},
                  {"aniso", c.graphics.aniso},
                  {"post_fx", c.graphics.post_fx},
                  {"preset", c.graphics.preset},
                  {"perf_detail", c.graphics.perf_detail},
                  {"letterbox", c.graphics.letterbox},
                  {"vsync", c.graphics.vsync},
                  {"show_fps", c.graphics.show_fps},
                  {"bloom", static_cast<double>(c.graphics.bloom)},
                  {"glow", static_cast<double>(c.graphics.glow)},
                  {"brightness", static_cast<double>(c.graphics.brightness)},
                  {"contrast", static_cast<double>(c.graphics.contrast)},
                  {"saturation", static_cast<double>(c.graphics.saturation)},
                  {"vignette", static_cast<double>(c.graphics.vignette)},
                  {"grain", static_cast<double>(c.graphics.grain)},
                  {"blur", static_cast<double>(c.graphics.blur)},
                  {"crowd", c.graphics.crowd},
                  {"particles", c.graphics.particles}};

  toml::table hotkeys{{"panel", c.hotkeys.panel},
                      {"fullscreen", c.hotkeys.fullscreen},
                      {"perf_overlay", c.hotkeys.perf_overlay},
                      {"settings", c.hotkeys.settings},
                      {"console", c.hotkeys.console},
                      {"achievements", c.hotkeys.achievements},
                      {"skip_intro", c.hotkeys.skip_intro},
                      {"debug_menu", c.hotkeys.debug_menu}};

  toml::table band_tbl{{"vocalist", c.band.vocalist},
                       {"drummer", c.band.drummer},
                       {"bassist", c.band.bassist},
                       {"guitarist", c.band.guitarist}};

  toml::table root;
  toml::table game_tbl{{"language", c.game.language}};
  if (!c.game.game_path.empty()) {
    game_tbl.insert("game_path", c.game.game_path);
  }
  if (!c.game.ui_theme.empty()) {
    game_tbl.insert("ui_theme", c.game.ui_theme);
  }
  root.insert("game", std::move(game_tbl));
  root.insert("visual", toml::table{{"menus", c.visual.menus}, {"hud", c.visual.hud}, {"setlist", c.visual.setlist}});
  root.insert("band", std::move(band_tbl));
  root.insert("performance", std::move(perf));
  root.insert("hotkeys", std::move(hotkeys));
  root.insert("input", std::move(input));
  root.insert("mods", std::move(mods));
  root.insert("graphics", std::move(gfx));
  root.insert("dev", std::move(dev));

  std::ofstream out(ConfigPath(), std::ios::out | std::ios::trunc);
  if (!out.is_open()) {
    TRACE("[DE::Config] No se pudo escribir " << ConfigPath().string());
    return false;
  }
  out << "# Guitar Hero: Warriors of Rock - Definitive Edition (re-wor)\n"
      << "# Configuracion editable a mano, desde el lanzador o desde el panel del juego.\n"
      << "# hotkeys: teclas del juego (\"F8\", \"F11\", \"Backtick\", \"Insert\", \"P\"...).\n"
      << "# input.backend: \"sdl\" (XInput + DirectInput + HID) o \"xinput\". Requiere reiniciar.\n"
      << "# mods: el orden es la prioridad (el primero gana si dos mods tienen el mismo archivo).\n\n";
  out << root << "\n";
  return true;
}

static const char* const kKnownRockerNames[] = {
    "GH_Rocker_Echo", "GH_Rocker_Axel", "GH_Rocker_Judy", "GH_Rocker_Johnny",
    "GH_Rocker_Casey", "GH_Rocker_Lars", "GH_Rocker_Clive", "GH_Rocker_Midori",
    "GH_Rocker_Xavier", "GH_Rocker_Pandora", "GH_Rocker_Austin", "GH_Rocker_Eddie",
    "GH_Talent_billy", "GH_Talent_c_2_d", "GH_Talent_gerardway", "GH_Talent_gerard_way",
    "GH_Talent_ghostmesh", "GH_Talent_hayleywilliams", "GH_Talent_jimi", "GH_Talent_murdoc",
    "GH_Talent_ozzy", "GH_Talent_rockbot", "GH_Talent_russellfortnite",
    "GH_Talent_simon_ghost_riley", "GH_Talent_skeleton", "GH_Talent_sting",
    "GH_Talent_tednugent", "GH_Talent_travisbarker", "GH_Talent_zakkwylde"
};

std::string NormalizeRockerName(const std::string& name) {
  if (name.empty()) return name;
  if (name.rfind("GH_Rocker_", 0) == 0 || name.rfind("GH_Talent_", 0) == 0) return name;
  std::string clean = name;
  for (char& c : clean) c = (c == '-' || c == ' ') ? '_' : static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  for (const char* kname : kKnownRockerNames) {
    std::string s(kname);
    std::string base = s.substr(s.find_last_of('_') + 1);
    std::string base_full = s.substr(s.find('_', 3) + 1);
    std::string base_low = base;
    std::string base_full_low = base_full;
    for (char& c : base_low) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    for (char& c : base_full_low) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    if (clean == base_low || clean == base_full_low) return s;
  }
  if (clean == "2d") return "GH_Talent_c_2_d";
  if (clean == "ghost") return "GH_Talent_simon_ghost_riley";
  return "GH_Talent_" + clean;
}

std::string RockerNameFromKey(uint32_t key) {
  for (const char* name : kKnownRockerNames) {
    if (qb_bridge::CalculateQbKey(name) == key) return name;
  }
  char buf[32];
  std::snprintf(buf, sizeof(buf), "0x%08X", key);
  return buf;
}

int RockerIndexFromName(const std::string& name) {
  std::string norm = NormalizeRockerName(name);
  for (size_t i = 0; i < sizeof(kKnownRockerNames) / sizeof(kKnownRockerNames[0]); ++i) {
    if (norm == kKnownRockerNames[i]) return static_cast<int>(i);
  }
  return 0;
}

void ApplyBandLineup(const BandConfig& band) {
  if (band.vocalist.empty() && band.drummer.empty() && band.bassist.empty() && band.guitarist.empty()) return;
  std::string voc = NormalizeRockerName(band.vocalist);
  std::string drm = NormalizeRockerName(band.drummer);
  std::string bas = NormalizeRockerName(band.bassist);
  std::string gui = NormalizeRockerName(band.guitarist);
  if (!voc.empty()) qb_bridge::Submit("set re_band_vocalist " + voc);
  if (!drm.empty()) qb_bridge::Submit("set re_band_drummer " + drm);
  if (!bas.empty()) qb_bridge::Submit("set re_band_bassist " + bas);
  if (!gui.empty()) qb_bridge::Submit("set re_band_guitarist " + gui);
  qb_bridge::Submit("run re_apply_band_members");
  TRACE("[DE::Config] Alineacion de banda enviada a QB: Voc=" << voc
        << " Drum=" << drm << " Bass=" << bas << " Guit=" << gui);
}

}  // namespace re_wor::de
