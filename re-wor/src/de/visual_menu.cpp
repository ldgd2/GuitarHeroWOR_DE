// Options > Visual. El menu (qb/options_visual.q) pide un cambio con re_vis_req y re-wor busca el siguiente tema que
// tenga esa parte, lo guarda en [visual] de re_wor_de.toml y deja el nombre en re_vis_text<N>. Se aplica al reiniciar:
// los archivos y scripts de los temas entran al arrancar (ModInfo::Uses).
#include "de/visual_menu.hpp"

#include <algorithm>
#include <string>
#include <utility>
#include <vector>

#include "core/crash_handler.hpp"
#include "de/de_config.hpp"
#include "de/mod_manager.hpp"
#include "de/qb_bridge.hpp"

namespace re_wor::de::visual {
namespace {
constexpr int kParts = 4;
constexpr size_t kRoom = 63;   // letras de re_vis_text<N> en options_visual.q
const char* const kPart[kParts] = {"menus", "hud", "setlist", "achievements"};

std::string& Field(VisualConfig& v, int i) {
  return i == 0 ? v.menus : i == 1 ? v.hud : i == 2 ? v.setlist : v.achievements;
}

// Los textos estrechos del motor solo pintan ASCII: las letras con tilde se quedan sin ella
std::string Ascii(const std::string& s) {
  static const char kBase[] = "AAAAAAACEEEEIIIIDNOOOOOxOUUUUYTsaaaaaaaceeeeiiiidnooooo/ouuuuyty";   // U+00C0 .. U+00FF
  std::string out;
  for (size_t i = 0; i < s.size(); ++i) {
    const unsigned char c = s[i];
    if (c < 0x80) out += static_cast<char>(c);
    else if (c == 0xC3 && i + 1 < s.size()) out += kBase[s[++i] & 0x3F];
  }
  return out;
}

// {carpeta, nombre}: primero Warriors of Rock y despues los temas instalados que tienen esa parte
std::vector<std::pair<std::string, std::string>> Choices(int part) {
  if (part == 3) {
    return {{"xbox_one", "Xbox One"}, {"xbox360", "Xbox 360"}};
  }
  std::vector<std::pair<std::string, std::string>> out{{"", "Warriors of Rock"}};
  for (const auto& m : ModManager::Instance().List())
    if (m.enabled && std::find(m.ui_parts.begin(), m.ui_parts.end(), kPart[part]) != m.ui_parts.end())
      out.emplace_back(m.path.filename().string(), Ascii(m.ui_name));
  return out;
}
}  // namespace

void Tick(uint8_t* base) {
  static bool ready = false;
  static VisualConfig boot;
  int req = 0;
  if (!qb_bridge::ReadIntGlobal("re_vis_req", base, &req) || (ready && !req)) return;

  VisualConfig cur;
  {
    std::lock_guard lock(Mutex());
    cur = Get().visual;
  }
  // un tema que ya no esta instalado equivale a Warriors of Rock
  auto index = [](const auto& list, const std::string& id) {
    for (size_t i = 0; i < list.size(); ++i)
      if (list[i].first == id) return i;
    return size_t(0);
  };
  if (!ready) boot = cur;
  if (req > 0) {   // 1 + parte * 2 + (1 si es hacia delante)
    const int part = (req - 1) / 2, dir = (req - 1) % 2 ? 1 : -1;
    if (part < kParts) {
      const auto list = Choices(part);
      const size_t n = list.size();
      Field(cur, part) = list[(index(list, Field(cur, part)) + n + dir) % n].first;
      {
        std::lock_guard lock(Mutex());
        Get().visual = cur;
      }
      Save();
      TRACE("[Visual] " << kPart[part] << " = '" << Field(cur, part) << "' (al reiniciar)");
    }
  }
  bool pending = false;
  for (int i = 0; i < kParts; ++i) {
    const auto list = Choices(i);
    const size_t at = index(list, Field(cur, i)), was = index(list, Field(boot, i));
    const std::string id = std::to_string(i);
    qb_bridge::WriteTextGlobal("re_vis_text" + id, base, list[at].second, kRoom);
    const bool needs_restart = (i != 3) && (at != was);
    qb_bridge::WriteIntGlobal("re_vis_new" + id, base, needs_restart);
    pending = pending || needs_restart;
  }
  qb_bridge::WriteIntGlobal("re_vis_pending", base, pending);
  qb_bridge::WriteIntGlobal("re_vis_req", base, 0);
  if (!ready) TRACE("[Visual] menus='" << cur.menus << "' hud='" << cur.hud << "' setlist='" << cur.setlist << "'");
  ready = true;
}
}  // namespace re_wor::de::visual
