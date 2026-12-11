// Estilos visuales (mods/shaders/<Juego>/shaders.toml). Ver shader_packs.hpp.
#include "de/shader_packs.hpp"

#include <algorithm>
#include <cstring>
#include <atomic>
#include <fstream>
#include <iterator>
#include <mutex>
#include <toml++/toml.hpp>

#include <rex/ui/image_decode.h>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"
#include "de/de_config.hpp"
#include "de/qb_bridge.hpp"
#include "generated/re_wor_pch.h"

namespace re_wor::de::shader_packs {
namespace fs = std::filesystem;
namespace {
constexpr size_t kRoom = 63;   // letras de re_shd_text en options_graphics.q

fs::path Root() { return re_wor::core::get_mods_directory() / "shaders"; }

bool Valid(const fs::path& pack) {
  std::error_code ec;
  return fs::is_regular_file(pack / "shaders.toml", ec);
}

std::string Ascii(std::string s) {
  for (auto& c : s)
    if (static_cast<unsigned char>(c) >= 0x80) c = '?';
  return s;
}

std::string DisplayName(const fs::path& pack) {
  try {
    auto t = toml::parse_file((pack / "shaders.toml").string());
    if (auto n = t["nombre"].value<std::string>(); n && !n->empty()) return Ascii(*n);
  } catch (...) {
  }
  std::string n = pack.filename().string();
  std::replace(n.begin(), n.end(), '_', ' ');
  return Ascii(n);
}

std::string Selected() {
  std::lock_guard lock(Mutex());
  return Get().graphics.shaders;
}

std::atomic<uint32_t> g_mood{0};

// LUT en tira (n*n x n): x = r + n*b, y = g
bool LoadLutFile(const fs::path& file, int& n_out, std::vector<uint8_t>& out) {
  std::ifstream in(file, std::ios::binary);
  const std::vector<uint8_t> bytes((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
  int w = 0, h = 0;
  const auto px = rex::ui::DecodeImageRGBA(bytes.data(), bytes.size(), w, h);
  if (px.empty() || h < 2 || w != h * h || h > 64) {
    TRACE("[Estilo] LUT no valida (" << file.filename().string() << ", " << w << "x" << h
                                     << "): hace falta una tira de n*n x n");
    return false;
  }
  const int n = h;
  n_out = n;
  out.resize(size_t(n) * n * n * 4);
  for (int b = 0; b < n; ++b)
    for (int g = 0; g < n; ++g)
      for (int r = 0; r < n; ++r) {
        const size_t src = (size_t(g) * w + size_t(b) * n + r) * 4, dst = ((size_t(b) * n + g) * n + r) * 4;
        std::copy_n(&px[src], 4, &out[dst]);
        out[dst + 3] = 255;
      }
  return true;
}

std::vector<uint8_t> Identity(int n) {
  std::vector<uint8_t> out(size_t(n) * n * n * 4);
  for (int b = 0; b < n; ++b)
    for (int g = 0; g < n; ++g)
      for (int r = 0; r < n; ++r) {
        uint8_t* p = &out[((size_t(b) * n + g) * n + r) * 4];
        p[0] = uint8_t((r * 255 + (n - 1) / 2) / (n - 1));
        p[1] = uint8_t((g * 255 + (n - 1) / 2) / (n - 1));
        p[2] = uint8_t((b * 255 + (n - 1) / 2) / (n - 1));
        p[3] = 255;
      }
  return out;
}

std::shared_ptr<const Style> Load(const std::string& id) {
  static uint32_t version = 0;
  auto st = std::make_shared<Style>();
  st->id = id;
  st->version = ++version;
  if (id.empty() || id.find_first_of("\\/:") != std::string::npos) return st;
  const fs::path dir = Root() / id;
  if (!Valid(dir)) {
    TRACE("[Estilo] '" << id << "' no esta en mods/shaders: se usa Warriors of Rock");
    st->id.clear();
    return st;
  }
  try {
    auto t = toml::parse_file((dir / "shaders.toml").string());
    auto pp = t["postproceso"];
    st->ambient_occlusion = pp["oclusion_ambiental"].value_or(true);
    st->wor_tonemap = pp["tonemap_wor"].value_or(true);
    st->look = pp["look"].value_or(std::string());
    const std::string lut = pp["lut"].value_or(std::string());
    if (!lut.empty() && lut.find("..") == std::string::npos) LoadLutFile(dir / lut, st->lut_size, st->lut_rgba);
    if (auto m = t["momentos"].as_table()) {
      st->fade_s = std::clamp(static_cast<float>((*m)["fundido"].value_or(0.4)), 0.f, 5.f);
      for (auto& [k, v] : *m) {
        const auto file = v.value<std::string>();
        if (!file || file->find("..") != std::string::npos) continue;
        int n = 0;
        std::vector<uint8_t> data;
        if (!LoadLutFile(dir / *file, n, data)) continue;
        if (!st->lut_size) {   // sin LUT base: la identidad del mismo tamano
          st->lut_size = n;
          st->lut_rgba = Identity(n);
        }
        if (n != st->lut_size) {
          TRACE("[Estilo] LUT de '" << std::string(k.str()) << "' de otro tamano (" << n << "): no se usa");
          continue;
        }
        st->moods.emplace_back(qb_bridge::CalculateQbKey(std::string(k.str())), std::move(data));
      }
    }
    st->light_saturation = std::clamp(static_cast<float>(t["luces"]["saturacion"].value_or(1.0)), 0.f, 2.f);
    st->light_intensity = std::clamp(static_cast<float>(t["luces"]["intensidad"].value_or(1.0)), 0.f, 4.f);
  } catch (const std::exception& e) {
    TRACE("[Estilo] shaders.toml de '" << id << "' no se pudo leer: " << e.what());
  }
  TRACE("[Estilo] '" << id << "': oclusion ambiental " << (st->ambient_occlusion ? "si" : "no") << ", LUT de WoR "
                     << (st->wor_tonemap ? "si" : "no") << ", LUT propia "
                     << (st->lut_size ? std::to_string(st->lut_size) + "^3" : std::string("no")) << ", "
                     << st->moods.size() << " LUT por momento, look '" << st->look << "', luces: saturacion " << st->light_saturation
                     << ", intensidad " << st->light_intensity);
  return st;
}

// ---- luces: bancos de snapshots (.snp) de los escenarios en memoria del juego ----
// Formato (gh_suite wor_snp.py): 'ssnapshotbank' 0xFE17E481, n, 0, 0, 0, offsets[n + 1] desde los datos (alineados a
// 16 tras la tabla); cada snapshot 'csnapshotdata' 0x3F830E42, clave, m, 0, offsets[m] (desde el primer registro,
// alineado a 16); registro 0x4BE5E3A5 ... tipo (+0x14: 9 luz), floats desde +0x60: r g b a (0..1), intensidad,
// intensidad especular. Se guardan los valores originales de cada luz; el estilo escala la saturacion conservando
// el brillo (s' = s * ks) y multiplica las dos intensidades.
struct BankLight { uint32_t addr; float orig[6]; float cur[6]; };   // r g b, (alfa sin usar), intensidad, especular
struct LightK { float sat = 1.f, inten = 1.f; bool operator==(const LightK&) const = default; };
struct Bank { uint32_t addr; std::vector<BankLight> lights; };
std::mutex g_banks_mx;
std::vector<Bank> g_banks;
LightK g_light_k;
constexpr int kFields[5] = {0, 1, 2, 4, 5};   // r g b, intensidad, especular (floats desde +0x60)

uint32_t U32(const uint8_t* base, uint32_t a) {
  const uint8_t* p = base + a;
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
float F32(const uint8_t* base, uint32_t a) { const uint32_t u = U32(base, a); float f; std::memcpy(&f, &u, 4); return f; }
void PutF32(uint8_t* base, uint32_t a, float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  base[a] = uint8_t(u >> 24); base[a + 1] = uint8_t(u >> 16); base[a + 2] = uint8_t(u >> 8); base[a + 3] = uint8_t(u);
}
constexpr uint32_t Al16(uint32_t x) { return (x + 15u) & ~15u; }
bool Guest(uint32_t a) { return a >= 0x40000000u && a < 0xF0000000u; }

bool ReadBank(const uint8_t* base, uint32_t bank, Bank& out) {
  __try {
    if (U32(base, bank) != 0xFE17E481u) return false;
    const uint32_t n = U32(base, bank + 4);
    if (!n || n > 4096) return false;
    const uint32_t data = bank + Al16(0x14 + 4 * (n + 1));
    out.addr = bank;
    for (uint32_t i = 0; i < n; ++i) {
      const uint32_t so = data + U32(base, bank + 0x14 + 4 * i);
      if (U32(base, so) != 0x3F830E42u) return false;
      const uint32_t m = U32(base, so + 8);
      if (m > 4096) return false;
      const uint32_t rb = Al16(so + 0x10 + 4 * m);
      for (uint32_t j = 0; j < m; ++j) {
        const uint32_t r = rb + U32(base, so + 0x10 + 4 * j);
        if (U32(base, r) != 0x4BE5E3A5u) return false;
        if (U32(base, r + 0x14) != 9) continue;
        BankLight l{r + 0x60, {}, {}};
        for (int c : kFields) l.orig[c] = l.cur[c] = F32(base, r + 0x60 + 4 * c);
        out.lights.push_back(l);
      }
    }
  } __except (1) {
    return false;
  }
  return true;
}

// Escribe las luces de un banco con el ajuste k. false si el banco ya no esta (memoria liberada o reusada).
bool PaintBank(uint8_t* base, Bank& b, LightK k) {
  __try {
    if (U32(base, b.addr) != 0xFE17E481u) return false;
    for (auto& l : b.lights)
      for (int c : kFields)
        if (F32(base, l.addr + 4 * c) != l.cur[c]) return false;   // alguien la cambio: no es nuestra memoria
    for (auto& l : b.lights) {
      const float v = std::max({l.orig[0], l.orig[1], l.orig[2]});
      for (int c = 0; c < 3; ++c) l.cur[c] = std::clamp(v - (v - l.orig[c]) * k.sat, 0.f, std::max(v, 1.f));
      l.cur[4] = l.orig[4] * k.inten;
      l.cur[5] = l.orig[5] * k.inten;
      for (int c : kFields) PutF32(base, l.addr + 4 * c, l.cur[c]);
    }
  } __except (1) {
    return false;
  }
  return true;
}

std::mutex g_mutex;
std::shared_ptr<const Style> g_style;
std::string g_requested;
}  // namespace

std::vector<std::pair<std::string, std::string>> List() {
  std::vector<std::pair<std::string, std::string>> out;
  std::error_code ec;
  for (auto it = fs::directory_iterator(Root(), ec); !ec && it != fs::directory_iterator(); it.increment(ec)) {
    const std::string name = it->path().filename().string();
    if (!it->is_directory(ec) || name.empty() || name[0] == '_' || !Valid(it->path())) continue;
    out.emplace_back(name, DisplayName(it->path()));
  }
  std::sort(out.begin(), out.end(), [](const auto& a, const auto& b) { return a.second < b.second; });
  out.insert(out.begin(), {"", "Warriors of Rock"});
  return out;
}

fs::path ActiveDir() {
  const std::string sel = Selected();
  if (sel.empty() || sel.find_first_of("\\/:") != std::string::npos) return {};
  const fs::path dir = Root() / sel;
  return Valid(dir) ? dir : fs::path{};
}

uint32_t CurrentMood() { return g_mood.load(std::memory_order_relaxed); }

std::shared_ptr<const Style> Current() {
  const std::string sel = Selected();
  std::lock_guard lock(g_mutex);
  if (!g_style || g_requested != sel) {   // por lo pedido: un estilo que falta queda como WoR sin recargar cada vez
    g_requested = sel;
    g_style = Load(sel);
  }
  return g_style;
}

void OnSnapshotBank(uint8_t* base, uint32_t bank) {
  Bank b;
  if (!ReadBank(base, bank, b)) return;
  const auto st = Current();
  const LightK k{st->light_saturation, st->light_intensity};
  std::lock_guard lock(g_banks_mx);
  std::erase_if(g_banks, [&](const Bank& o) { return o.addr == bank; });
  if (!(k == LightK{})) PaintBank(base, b, k);
  TRACE("[Estilo] banco de luces en 0x" << std::hex << bank << std::dec << ": " << b.lights.size()
                                        << " luces, saturacion " << k.sat << ", intensidad " << k.inten);
  g_banks.push_back(std::move(b));
}

void ScanPakEntries(uint8_t* base, uint32_t list) {
  static int traced = 0;
  for (uint32_t e = list, i = 0; i < 20000; ++i, e += 0x20) {
    uint32_t type = 0, data = 0;
    __try {
      if (!Guest(e)) return;
      type = U32(base, e);
      if (type == 0x2CB3EF3Bu) return;   // .last
      if (type != 0x639A19F2u) continue;  // .snp
      const uint32_t origin = base[0x829A3C00u] ? U32(base, 0x829A3C04u) : e;
      data = origin + U32(base, e + 4);
      if (!Guest(data) || (data & 3) || U32(base, data) != 0xFE17E481u) {
        if (traced++ < 4)
          TRACE("[Estilo] .snp sin banco reconocible: entrada 0x" << std::hex << e << " datos 0x" << data << std::dec);
        continue;
      }
    } __except (1) {
      return;
    }
    OnSnapshotBank(base, data);
  }
}

void Tick(uint8_t* base) {
  {   // luces: si el estilo cambio la saturacion, repintar los bancos vivos
    const auto st = Current();
    const LightK k{st->light_saturation, st->light_intensity};
    std::lock_guard lock(g_banks_mx);
    if (!(k == g_light_k)) {
      g_light_k = k;
      std::erase_if(g_banks, [&](Bank& b) { return !PaintBank(base, b, k); });
      TRACE("[Estilo] luces repintadas (saturacion " << k.sat << ", intensidad " << k.inten << ", "
                                                    << g_banks.size() << " banco(s))");
    }
  }
  static bool ready = false;
  int req = 0;
  if (!qb_bridge::ReadIntGlobal("re_shd_req", base, &req) || (ready && !req)) return;

  std::string cur = Selected();
  const auto list = List();
  auto index = [&](const std::string& id) {
    for (size_t i = 0; i < list.size(); ++i)
      if (list[i].first == id) return i;
    return size_t(0);   // un estilo que ya no esta = Warriors of Rock
  };
  if (req > 0) {   // 1 = anterior, 2 = siguiente
    const size_t n = list.size();
    cur = list[(index(cur) + n + (req == 2 ? 1 : n - 1)) % n].first;
    {
      std::lock_guard lock(Mutex());
      Get().graphics.shaders = cur;
    }
    Save();
    TRACE("[Estilo] elegido '" << cur << "'");
  }
  qb_bridge::WriteTextGlobal("re_shd_text", base, list[index(cur)].second, kRoom);
  qb_bridge::WriteIntGlobal("re_shd_req", base, 0);
  if (!ready) TRACE("[Estilo] activo '" << cur << "', " << list.size() - 1 << " estilo(s) en mods/shaders");
  ready = true;
}

}  // namespace re_wor::de::shader_packs

// LightShow_SetParams (CFunc, tabla del motor en 0x82810BE8): el lightshow cambia de momento con mood = <nombre>.
// Se apunta el mood para la LUT del estilo y se sigue con la funcion del juego.
extern "C" void __imp__sub_821EEB98(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_821EEB98) {
  static const uint32_t kMood = re_wor::de::qb_bridge::CalculateQbKey("mood");
  const uint32_t params = ctx.r3.u32;
  __try {
    if (params >= 0x40000000u && params < 0xF0000000u) {
      uint32_t c = REX_LOAD_U32(params + 4);
      for (int i = 0; i < 32 && c >= 0x40000000u && c < 0xF0000000u; ++i) {
        if (REX_LOAD_U32(c + 4) == kMood && base[c + 2] == 13) {
          re_wor::de::shader_packs::g_mood.store(REX_LOAD_U32(c + 8), std::memory_order_relaxed);
          break;
        }
        c = REX_LOAD_U32(c + 12);
      }
    }
  } __except (1) {
  }
  __imp__sub_821EEB98(ctx, base);
}
