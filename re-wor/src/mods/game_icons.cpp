#include "mods/game_icons.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>

#include <toml++/toml.hpp>

namespace re_wor::mods {

namespace fs = std::filesystem;

namespace {
constexpr int kSide = 128, kBlocks = kSide / 4;
constexpr size_t kHeader = 0x1000;
constexpr const char* kCustom = "custom";

std::string Normal(const std::string& s) {
  std::string out;
  for (const unsigned char c : s)
    if (c >= 0x80 || std::isalnum(c)) out += static_cast<char>(std::tolower(c));
  return out;
}

Bytes ReadAll(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  return Bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}

fs::path Utf8Path(const std::string& s) { return fs::path(std::u8string(s.begin(), s.end())); }

struct Px {
  float r = 0, g = 0, b = 0, a = 0;
};

// Reduce o amplia a 128x128 dejando el hueco transparente. Media de area (con el color ponderado por la transparencia)
std::vector<Px> Fit(const std::vector<uint8_t>& src, int w, int h) {
  std::vector<Px> out(kSide * kSide);
  const float scale = std::max(w, h) / float(kSide);
  const float ox = (kSide - w / scale) / 2, oy = (kSide - h / scale) / 2;
  for (int y = 0; y < kSide; ++y) {
    for (int x = 0; x < kSide; ++x) {
      const float x0 = (x - ox) * scale, x1 = x0 + scale, y0 = (y - oy) * scale, y1 = y0 + scale;
      Px p;
      float area = 0;
      for (int sy = std::max(0, int(std::floor(y0))); sy < std::min(h, int(std::ceil(y1))); ++sy) {
        for (int sx = std::max(0, int(std::floor(x0))); sx < std::min(w, int(std::ceil(x1))); ++sx) {
          const float cover = std::max(0.f, std::min(x1, sx + 1.f) - std::max(x0, float(sx))) *
                              std::max(0.f, std::min(y1, sy + 1.f) - std::max(y0, float(sy)));
          const uint8_t* s = &src[(size_t(sy) * w + sx) * 4];
          const float a = s[3] * cover;
          p.r += s[0] * a, p.g += s[1] * a, p.b += s[2] * a, p.a += a;
          area += cover;
        }
      }
      if (p.a > 0) p.r /= p.a, p.g /= p.a, p.b /= p.a;
      p.a = area > 0 ? p.a / (scale * scale) : 0;
      out[size_t(y) * kSide + x] = p;
    }
  }
  return out;
}

uint16_t To565(const Px& p) {
  const auto q = [](float v, int max) { return static_cast<uint16_t>(std::clamp(std::lround(v / 255.f * max), 0l, long(max))); };
  return static_cast<uint16_t>((q(p.r, 31) << 11) | (q(p.g, 63) << 5) | q(p.b, 31));
}
Px From565(uint16_t c) { return {(c >> 11) * 255 / 31.f, ((c >> 5) & 63) * 255 / 63.f, (c & 31) * 255 / 31.f, 255}; }
float Dist(const Px& a, const Px& b) {
  return (a.r - b.r) * (a.r - b.r) + (a.g - b.g) * (a.g - b.g) + (a.b - b.b) * (a.b - b.b);
}

void EncodeBlock(const std::array<Px, 16>& px, uint8_t* out) {
  float lo = 255, hi = 0;
  for (const auto& p : px) lo = std::min(lo, p.a), hi = std::max(hi, p.a);
  const int a0 = int(std::lround(hi)), a1 = int(std::lround(lo));
  out[0] = static_cast<uint8_t>(a0);
  out[1] = static_cast<uint8_t>(a1);
  uint64_t bits = 0;
  for (int i = 0; i < 16 && a0 > a1; ++i) {
    // niveles: 0 = a0, 1 = a1, 2..7 = de a0 hacia a1
    const int n = std::clamp(int(std::lround((a0 - px[i].a) * 7.f / (a0 - a1))), 0, 7);
    bits |= uint64_t(n == 0 ? 0 : n == 7 ? 1 : n + 1) << (3 * i);
  }
  for (int i = 0; i < 6; ++i) out[2 + i] = static_cast<uint8_t>(bits >> (8 * i));

  // color: los dos pixeles visibles mas distintos
  int ia = -1, ib = -1;
  float best = -1;
  for (int i = 0; i < 16; ++i)
    for (int j = i; j < 16; ++j)
      if (px[i].a > 8 && px[j].a > 8 && Dist(px[i], px[j]) > best) best = Dist(px[i], px[j]), ia = i, ib = j;
  uint16_t c0 = ia < 0 ? 0 : To565(px[ia]), c1 = ia < 0 ? 0 : To565(px[ib]);
  if (c0 < c1) std::swap(c0, c1);
  const Px p0 = From565(c0), p1 = From565(c1);
  const auto mix = [&](float t) { return Px{p0.r + (p1.r - p0.r) * t, p0.g + (p1.g - p0.g) * t, p0.b + (p1.b - p0.b) * t, 255}; };
  const Px pal[4] = {p0, p1, mix(1 / 3.f), mix(2 / 3.f)};
  uint32_t idx = 0;
  for (int i = 0; i < 16 && c0 != c1; ++i) {
    int k = 0;
    for (int j = 1; j < 4; ++j) if (Dist(px[i], pal[j]) < Dist(px[i], pal[k])) k = j;
    idx |= uint32_t(k) << (2 * i);
  }
  out[8] = static_cast<uint8_t>(c0), out[9] = static_cast<uint8_t>(c0 >> 8);
  out[10] = static_cast<uint8_t>(c1), out[11] = static_cast<uint8_t>(c1 >> 8);
  for (int i = 0; i < 4; ++i) out[12 + i] = static_cast<uint8_t>(idx >> (8 * i));
}

// Sitio de un bloque de 16 bytes en una superficie "tiled" de 32 bloques de ancho (XGAddress2DTiled, como gh_tex.py)
size_t Tiled(size_t x, size_t y) {
  const size_t micro = ((x & 7) + ((y & 0xE) << 2)) << 4;
  const size_t off = ((micro & ~size_t(0xF)) << 1) + (micro & 0xF) + ((y & 1) << 4);
  return ((off & ~size_t(0x1FF)) << 3) + ((y & 16) << 7) + ((off & 0x1C0) << 2) + (((((y & 8) >> 2) + (x >> 3)) & 3) << 6) +
         (off & 0x3F);
}
}  // namespace

std::vector<GameInfo> ReadGames(const fs::path& dir) {
  std::vector<GameInfo> out;
  std::ifstream in(dir / "juegos.toml", std::ios::binary);
  if (in) {
    const toml::table t = toml::parse(in);       // lanza si esta mal escrito
    if (const auto* list = t["juego"].as_array()) {
      for (const auto& n : *list) {
        const auto* g = n.as_table();
        if (!g) continue;
        GameInfo i;
        i.id = (*g)["id"].value_or(std::string());
        i.name = (*g)["nombre"].value_or(std::string());
        i.wor = (*g)["wor"].value_or(std::string());
        if (i.id.empty() || i.name.empty()) continue;
        std::error_code ec;
        if (const auto icon = (*g)["icono"].value_or(std::string()); !icon.empty() && fs::is_regular_file(dir / Utf8Path(icon), ec))
          i.png = dir / Utf8Path(icon);
        i.keys.push_back(Normal(i.name));
        if (const auto* a = (*g)["alias"].as_array())
          for (const auto& v : *a) if (const auto s = v.value<std::string>()) i.keys.push_back(Normal(*s));
        out.push_back(std::move(i));
      }
    }
  }
  if (std::none_of(out.begin(), out.end(), [](const auto& g) { return g.id == kCustom; }))
    out.push_back({kCustom, "Custom", {}, {}, {"custom"}});
  return out;
}

const GameInfo& FindGame(std::vector<GameInfo>& games, const std::string& game, const fs::path& dir) {
  const auto custom = [&]() -> GameInfo& {
    return *std::find_if(games.begin(), games.end(), [](const auto& g) { return g.id == kCustom; });
  };
  const std::string k = Normal(game);
  if (k.empty()) return custom();
  for (const auto& g : games) if (std::find(g.keys.begin(), g.keys.end(), k) != g.keys.end()) return g;
  GameInfo n{k, game, {}, {}, {k}};
  std::string file;
  for (const unsigned char c : game) {
    if (c >= 0x80 || std::isalnum(c)) file += static_cast<char>(std::tolower(c));
    else if (!file.empty() && file.back() != '_') file += '_';
  }
  while (!file.empty() && file.back() == '_') file.pop_back();
  std::error_code ec;
  const fs::path own = dir / Utf8Path(file + ".png");
  n.png = fs::is_regular_file(own, ec) ? own : custom().png;
  games.push_back(std::move(n));
  return games.back();
}

std::string IconName(const GameInfo& g) { return "re_ico_" + g.id; }

Bytes BuildIconImage(const std::vector<uint8_t>& rgba, int w, int h) {
  const auto px = Fit(rgba, w, h);
  Bytes out(kHeader + kBlocks * kBlocks * 16);
  // cabecera de una imagen DXT5 de 128x128 del juego (icon_lock)
  const uint32_t head[] = {0x0A281100, 0x74666F73, 0x00800080, 0x00010080, 0x00800001, 0x01080500, 0,          0x28,
                           0x00004000, 0,          0x00200003, 1,          0,          0,          0,          0xFFFF0000,
                           0xFFFF0000, 0x81000002, 0x00000054, 0x000FE07F, 0x00000D10, 0,          0x00000A00};
  for (size_t i = 0; i < std::size(head); ++i) Put32(&out[4 * i], head[i]);
  for (int by = 0; by < kBlocks; ++by) {
    for (int bx = 0; bx < kBlocks; ++bx) {
      std::array<Px, 16> b;
      for (int i = 0; i < 16; ++i) b[i] = px[size_t(by * 4 + i / 4) * kSide + bx * 4 + i % 4];
      uint8_t* p = &out[kHeader + Tiled(bx, by)];
      EncodeBlock(b, p);
      for (int i = 0; i < 16; i += 2) std::swap(p[i], p[i + 1]);      // la consola lee palabras de 16 bits al reves
    }
  }
  return out;
}

Bytes BuildIconPak(std::vector<GameInfo>& games, const DecodePng& decode, const std::function<void(const std::string&)>& log) {
  Pak pak;
  const uint32_t type = QbKey(".img");
  for (auto& g : games) {
    if (g.png.empty()) continue;
    int w = 0, h = 0;
    const auto rgba = decode(ReadAll(g.png), w, h);
    if (w <= 0 || h <= 0 || rgba.size() < size_t(w) * h * 4) {
      log("no se puede leer " + g.png.filename().string());
      g.png.clear();
      continue;
    }
    const uint32_t k = QbKey(IconName(g));
    pak.entries.push_back({type, 0, k, k, 0, 0, BuildIconImage(rgba, w, h)});
  }
  if (pak.entries.empty()) return {};
  pak.first_data = 0x1000;
  return pak.Build();
}

}  // namespace re_wor::mods
