#include "mods/wt_char_convert.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <unordered_map>

namespace re_wor::mods {
namespace {

constexpr uint32_t kBabeFace = 0xBABEFACEu;
constexpr uint32_t kTexMagic = 0xFACECAA7u;
constexpr size_t kWtSmesh = 112;
constexpr size_t kWorSmesh = 144;
constexpr size_t kPcCafeVertex = 56;
constexpr size_t kMaxUvSets = 2;
constexpr uint8_t kMaxBone = 92;
constexpr size_t kTexEntry = 40;
constexpr size_t kD3dHeader = 52;
constexpr size_t kTexPage = 0x1000;

uint32_t Be32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | uint32_t(p[3]);
}
uint16_t Be16(const uint8_t* p) { return static_cast<uint16_t>((uint16_t(p[0]) << 8) | uint16_t(p[1])); }
uint32_t Le32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
float BeF32(const uint8_t* p) {
  const uint32_t u = Be32(p);
  float f = 0.0f;
  std::memcpy(&f, &u, 4);
  return f;
}
void PutBe32(uint8_t* p, uint32_t v) {
  p[0] = static_cast<uint8_t>((v >> 24) & 0xFF);
  p[1] = static_cast<uint8_t>((v >> 16) & 0xFF);
  p[2] = static_cast<uint8_t>((v >> 8) & 0xFF);
  p[3] = static_cast<uint8_t>(v & 0xFF);
}
void PutBe16(uint8_t* p, uint16_t v) {
  p[0] = static_cast<uint8_t>((v >> 8) & 0xFF);
  p[1] = static_cast<uint8_t>(v & 0xFF);
}
void PutBeF32(uint8_t* p, float f) {
  uint32_t u = 0;
  std::memcpy(&u, &f, 4);
  PutBe32(p, u);
}

uint16_t FloatToHalf(float f) {
  f = std::clamp(f, -65504.0f, 65504.0f);
  uint32_t x = 0;
  std::memcpy(&x, &f, 4);
  const uint32_t sign = (x >> 16) & 0x8000u;
  int exp = static_cast<int>((x >> 23) & 0xFF) - 127 + 15;
  uint32_t mant = x & 0x7FFFFFu;
  if (exp <= 0) {
    if (exp < -10) return static_cast<uint16_t>(sign);
    mant = (mant | 0x800000u) >> (1 - exp);
    return static_cast<uint16_t>(sign | ((mant + 0x1000u) >> 13));
  }
  if (exp >= 31) return static_cast<uint16_t>(sign | 0x7BFFu);
  return static_cast<uint16_t>(sign | (static_cast<uint32_t>(exp) << 10) | ((mant + 0x1000u) >> 13));
}

struct SceneLayout {
  size_t mat_start = 0;
  uint8_t mat_ver = 0;
  uint16_t mat_count = 0;
  size_t mat_size = 0;
  size_t scene = 0;
  uint32_t sector_count = 0;
  uint32_t mesh_count = 0;
  uint32_t off_sector = 0;
  uint32_t off_geom = 0;
  uint32_t off_mesh = 0;
  uint32_t dq = 0;
};

bool ParseLayout(const Bytes& d, bool is_wt, SceneLayout& L) {
  L.mat_start = is_wt ? 32 : 128;
  if (d.size() < L.mat_start + 16) return false;
  L.mat_ver = d[L.mat_start];
  L.mat_count = Be16(&d[L.mat_start + 2]);
  L.mat_size = Be32(&d[L.mat_start + 4]);
  const size_t o = L.mat_start + L.mat_size;
  if (o + 8 > d.size()) return false;
  if (Be32(&d[o]) == kBabeFace) {
    L.scene = o + 8 + Be32(&d[o + 4]);
  } else {
    L.scene = (o + 127) & ~size_t(127);
  }
  if (L.scene + 0x90 > d.size()) return false;
  L.sector_count = Be32(&d[L.scene + 0x6C]);
  L.mesh_count = Be32(&d[L.scene + 0x4C]);
  L.off_sector = Be32(&d[L.scene + 0x70]);
  L.off_geom = Be32(&d[L.scene + 0x74]);
  L.off_mesh = Be32(&d[L.scene + 0x80]);
  L.dq = Be32(&d[0]);
  return true;
}

const std::array<std::pair<int, int>, 6> kUvPairs = {{{16, 17}, {18, 19}, {20, 21}, {22, 23}, {26, 27}, {24, 25}}};

uint32_t WorFlags(uint32_t f) {
  uint32_t out = f & ~0x0FFF0000u;
  for (int b = 17; b < 28; b += 2) {
    if (f & (3u << (b - 1))) out |= (1u << (b - 1));
  }
  return out;
}

uint32_t PackNormal(float x, float y, float z) {
  auto c = [](float v) { return std::clamp(v, -1.0f, 1.0f); };
  const uint32_t ix = static_cast<uint32_t>(static_cast<int>(c(x) * 1023.0f)) & 0x7FFu;
  const uint32_t iy = static_cast<uint32_t>(static_cast<int>(c(y) * 1023.0f)) & 0x7FFu;
  const uint32_t iz = static_cast<uint32_t>(static_cast<int>(c(z) * 511.0f)) & 0x3FFu;
  return ix | (iy << 11) | (iz << 22);
}

struct VertPart {
  enum Kind { kPos, kNormal, kUv, kRaw } kind;
  size_t size;
};

std::vector<VertPart> VertexParts(uint32_t flags, bool compressed) {
  const size_t norm = compressed ? 4 : 12;
  const size_t uv = compressed ? 4 : 8;
  std::vector<VertPart> parts = {{VertPart::kPos, 12}};
  if (flags & (1u << 12)) parts.push_back({VertPart::kRaw, 12});
  parts.push_back({VertPart::kNormal, norm});
  const int tangents = (flags & (1u << 11)) ? 2 : ((flags & (1u << 10)) ? 1 : 0);
  for (int i = 0; i < tangents; ++i) parts.push_back({VertPart::kNormal, norm});
  if (flags & (1u << 8)) parts.push_back({VertPart::kRaw, 4});
  if (flags & (1u << 4)) parts.push_back({VertPart::kRaw, 4});
  if (flags & (1u << 14)) parts.push_back({VertPart::kRaw, 4});
  for (auto [lo, hi] : kUvPairs) {
    if (flags & ((1u << lo) | (1u << hi))) parts.push_back({VertPart::kUv, uv});
  }
  return parts;
}

uint8_t CompressVertices(Bytes& buf, size_t start, size_t count, uint32_t flags) {
  const auto src = VertexParts(flags, false);
  const auto dst = VertexParts(flags, true);
  size_t s_stride = 0, d_stride = 0;
  for (const auto& p : src) s_stride += p.size;
  for (const auto& p : dst) d_stride += p.size;
  Bytes out;
  out.reserve(count * d_stride);
  for (size_t v = 0; v < count; ++v) {
    size_t o = start + v * s_stride;
    for (const auto& p : src) {
      if (p.kind == VertPart::kNormal) {
        const uint32_t pk = PackNormal(BeF32(&buf[o]), BeF32(&buf[o + 4]), BeF32(&buf[o + 8]));
        uint8_t tmp[4];
        PutBe32(tmp, pk);
        out.insert(out.end(), tmp, tmp + 4);
      } else if (p.kind == VertPart::kUv) {
        uint8_t tmp[4];
        PutBe16(tmp, FloatToHalf(BeF32(&buf[o])));
        PutBe16(tmp + 2, FloatToHalf(BeF32(&buf[o + 4])));
        out.insert(out.end(), tmp, tmp + 4);
      } else {
        out.insert(out.end(), buf.begin() + static_cast<ptrdiff_t>(o),
                   buf.begin() + static_cast<ptrdiff_t>(o + p.size));
      }
      o += p.size;
    }
  }
  std::memcpy(buf.data() + start, out.data(), out.size());
  return static_cast<uint8_t>(d_stride);
}

Bytes WorMaterial(const uint8_t* m, size_t len) {
  if (len < 0x90) return Bytes(m, m + len);
  const uint32_t tpl = Be32(m + 0x70);
  const uint32_t vs_n = Be32(m + 0x78), vs_o = Be32(m + 0x7C);
  const uint32_t ps_n = Be32(m + 0x80), ps_o = Be32(m + 0x84);
  const uint32_t tx_n = Be32(m + 0x88), tx_o = Be32(m + 0x8C);

  if (tpl == 0xF76185ADu && vs_n == 4 && ps_o == vs_o + 16 * vs_n && ps_o <= len) {
    Bytes extra(32, 0);
    PutBeF32(&extra[0], 1.0f);
    PutBeF32(&extra[20], 1.0f);
    Bytes out;
    out.insert(out.end(), m, m + ps_o);
    out.insert(out.end(), extra.begin(), extra.end());
    out.insert(out.end(), m + ps_o, m + len);
    PutBe32(&out[0x78], vs_n + 2);
    PutBe32(&out[0x84], ps_o + 32);
    PutBe32(&out[0x8C], tx_o + 32);
    for (size_t x = 0x90; x < 0xC0 && x + 4 <= out.size(); x += 4) {
      if (Be32(&out[x]) == len) PutBe32(&out[x], static_cast<uint32_t>(out.size()));
    }
    return out;
  }

  std::vector<int> keep;
  if ((tpl == 0x852105C8u || tpl == 0xACD09A98u || tpl == 0x4EC03414u) && ps_n == 11)
    keep = {0, 1, 2, 5, 6, 7, 8};
  else if ((tpl == 0x96A8D9B5u || tpl == 0x9C2D3C81u) && ps_n == 14)
    keep = {0, 1, 2, 5, 6, 7, 8, 9, 10, 11};
  else if (tpl == 0x6F3F03F3u && ps_n == 13)
    keep = {0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12};
  else if ((tpl == 0xC6E2C13Eu || tpl == 0x628704FEu) && ps_n == 15)
    keep = {0, 1, 2, 3, 4, 5, 8, 9, 10, 11, 12};
  else if (tpl == 0xF7541074u && ps_n == 2)
    keep = {0};

  if (keep.empty() || tx_o != ps_o + 16 * ps_n || tx_o > len) {
    Bytes out(m, m + len);
    if (tpl == 0xF7541074u) PutBe32(&out[0x70], 0xE0AB9772u);
    return out;
  }

  Bytes out(m, m + ps_o);
  for (int idx : keep) {
    out.insert(out.end(), m + ps_o + 16 * idx, m + ps_o + 16 * idx + 16);
  }
  out.insert(out.end(), m + tx_o, m + len);
  const uint32_t nsize = static_cast<uint32_t>(out.size());
  PutBe32(&out[0x80], static_cast<uint32_t>(keep.size()));
  PutBe32(&out[0x8C], static_cast<uint32_t>(ps_o + keep.size() * 16));
  for (size_t x = 0x90; x < 0xC0 && x + 4 <= out.size(); x += 4) {
    if (Be32(&out[x]) == len) PutBe32(&out[x], nsize);
  }
  if (tpl == 0xF7541074u) PutBe32(&out[0x70], 0xE0AB9772u);
  return out;
}

Bytes WorMaterials(const Bytes& wt, const SceneLayout& L) {
  size_t o = L.mat_start + 16;
  Bytes body;
  for (uint16_t i = 0; i < L.mat_count; ++i) {
    if (o + 148 > wt.size()) break;
    const uint32_t sz = Be32(&wt[o + 8 + 104 + 8 + 28]);
    if (o + sz > wt.size()) break;
    Bytes wm = WorMaterial(&wt[o], sz);
    body.insert(body.end(), wm.begin(), wm.end());
    o += sz;
  }
  Bytes hdr(16, 0);
  hdr[0] = 0x04;
  hdr[1] = 0x10;
  PutBe16(&hdr[2], L.mat_count);
  PutBe32(&hdr[4], static_cast<uint32_t>(16 + body.size()));
  PutBe32(&hdr[8], 0x10);
  PutBe32(&hdr[12], 0xFFFFFFFFu);
  hdr.insert(hdr.end(), body.begin(), body.end());
  return hdr;
}

std::pair<int, int> UvLayout(uint32_t flags) {
  int sets = 0;
  for (auto [lo, hi] : kUvPairs) {
    if (flags & ((1u << lo) | (1u << hi))) ++sets;
  }
  return {(flags & (1u << 4)) ? 4 : 0, sets};
}

size_t CafeSize(const Bytes& d, size_t c, size_t vsize) {
  if (c + 32 > d.size()) return 0;
  for (int i = 0; i < 4; ++i)
    if (Be32(&d[c + i * 4]) != 0xCAFEBAB4u) return 0;
  const uint32_t n = Be32(&d[c + 20]) + Be32(&d[c + 24]) + Be32(&d[c + 28]);
  size_t p = c + 32;
  for (uint32_t i = 0; i < n; ++i) {
    if (p + 16 > d.size() || Be32(&d[p + 12]) != 0xFACEF000u) return 0;
    p += 16 + Be32(&d[p]) * vsize;
  }
  return p <= d.size() ? (p - c) : 0;
}

Bytes PcWeightedToX360(const Bytes& d) {
  SceneLayout L;
  if (!ParseLayout(d, false, L) || L.mesh_count == 0) return d;
  const size_t S = L.scene;
  struct MInfo {
    size_t o;
    uint32_t vs, idx, sub, flags;
    uint16_t verts, faces;
    int color, sets;
  };
  std::vector<MInfo> meshes;
  size_t start = d.size(), end = 0;
  for (uint32_t i = 0; i < L.mesh_count; ++i) {
    const size_t o = S + L.off_mesh + i * kWorSmesh;
    if (o + kWorSmesh > d.size()) return d;
    const int32_t sub = static_cast<int32_t>(Be32(&d[o + 0x68]));
    const uint32_t vs = Be32(&d[o + 0x18]);
    const uint8_t stride = d[o + 0x1C];
    const uint16_t verts = Be16(&d[o + 0x1E]);
    const uint32_t idx = Be32(&d[o + 0x30]);
    const uint16_t faces = Be16(&d[o + 0x7A]);
    const uint32_t flags = Be32(&d[o + 0x24]);
    auto [color, sets] = UvLayout(flags);
    if (sub < 0 || stride != static_cast<uint8_t>(color + 8 * sets) || verts == 0) return d;
    const size_t csz = CafeSize(d, S + static_cast<size_t>(sub), kPcCafeVertex);
    if (csz == 0) return d;
    start = std::min({start, size_t(vs), size_t(idx), size_t(sub)});
    end = std::max(end, size_t(sub) + csz);
    meshes.push_back({o, vs, idx, static_cast<uint32_t>(sub), flags, verts, faces, color, sets});
  }
  const uint32_t footer = Be32(&d[S + 0x3C]);
  const size_t data_end = 128 + footer;
  if (data_end > d.size() || S + end > data_end) return d;
  for (size_t x : {size_t(0x48), size_t(0x50), size_t(0x8C)}) {
    const uint32_t rel = Be32(&d[S + x]);
    if (rel >= start && rel < end) return d;
  }

  Bytes out(d.begin(), d.begin() + static_cast<ptrdiff_t>(S + start));
  auto align = [&](size_t a) -> uint32_t {
    while ((out.size() - S) % a != 0) out.push_back(0);
    return static_cast<uint32_t>(out.size() - S);
  };

  for (const auto& m : meshes) {
    const size_t so = m.o - S;
    const uint32_t nvs = align(32);
    int keep = m.sets;
    if (m.sets > 1) {
      keep = 1;
      const size_t stride = static_cast<size_t>(m.color + 8 * m.sets);
      for (uint16_t v = 0; v < m.verts && keep == 1; ++v) {
        const size_t base = S + m.vs + 32 + v * stride + m.color;
        for (int s = 1; s < m.sets; ++s) {
          if (std::memcmp(&d[base], &d[base + 8 * s], 8) != 0) {
            keep = std::min<int>(m.sets, kMaxUvSets);
            break;
          }
        }
      }
    }
    out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(S + m.vs),
               d.begin() + static_cast<ptrdiff_t>(S + m.vs + 32));
    const size_t s_stride = static_cast<size_t>(m.color + 8 * m.sets);
    for (uint16_t v = 0; v < m.verts; ++v) {
      const size_t vo = S + m.vs + 32 + v * s_stride;
      out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(vo),
                 d.begin() + static_cast<ptrdiff_t>(vo + m.color));
      for (int s = 0; s < keep; ++s) {
        uint8_t h4[4];
        PutBe16(h4, FloatToHalf(BeF32(&d[vo + m.color + 8 * s])));
        PutBe16(h4 + 2, FloatToHalf(BeF32(&d[vo + m.color + 8 * s + 4])));
        out.insert(out.end(), h4, h4 + 4);
      }
    }
    const uint32_t nidx = align(16);
    const size_t idx_end = S + m.idx + 32 + size_t(m.faces) * 2;
    out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(S + m.idx),
               d.begin() + static_cast<ptrdiff_t>(std::min(idx_end, d.size())));

    const uint32_t nsub = align(4096);
    const size_t c = S + m.sub;
    out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(c), d.begin() + static_cast<ptrdiff_t>(c + 32));
    const uint32_t n_sub = Be32(&d[c + 20]) + Be32(&d[c + 24]) + Be32(&d[c + 28]);
    size_t p = c + 32;
    uint8_t top = 0;
    for (uint32_t si = 0; si < n_sub; ++si) {
      const uint32_t cnt = Be32(&d[p]);
      for (int b = 4; b < 8; ++b) top = std::max(top, d[p + b]);
      out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(p), d.begin() + static_cast<ptrdiff_t>(p + 16));
      p += 16;
      for (uint32_t vi = 0; vi < cnt; ++vi) {
        const float x = BeF32(&d[p]), nx = BeF32(&d[p + 4]), bx = BeF32(&d[p + 8]), tx = BeF32(&d[p + 12]);
        const float y = BeF32(&d[p + 16]), ny = BeF32(&d[p + 20]), by = BeF32(&d[p + 24]), ty = BeF32(&d[p + 28]);
        const float z = BeF32(&d[p + 32]), nz = BeF32(&d[p + 36]), bz = BeF32(&d[p + 40]), tz = BeF32(&d[p + 44]);
        const float w0 = BeF32(&d[p + 48]), w1 = BeF32(&d[p + 52]);
        auto q16 = [](float w) -> uint16_t {
          return static_cast<uint16_t>(std::clamp(static_cast<int>(std::lround(w * 65535.0f)), 0, 0xFFFF));
        };
        uint8_t xv[32];
        PutBeF32(xv + 0, x);
        PutBeF32(xv + 4, y);
        PutBeF32(xv + 8, z);
        PutBe16(xv + 12, q16(w1));
        PutBe16(xv + 14, q16(w0));
        PutBe32(xv + 16, PackNormal(nx, ny, nz));
        PutBe32(xv + 20, PackNormal(tx, ty, tz));
        PutBe32(xv + 24, PackNormal(-bx, -by, -bz));
        PutBe16(xv + 28, 0xBAADu);
        PutBe16(xv + 30, 0xF00Du);
        out.insert(out.end(), xv, xv + 32);
        p += kPcCafeVertex;
      }
    }
    PutBe32(&out[S + so + 0x18], nvs);
    out[S + so + 0x1C] = static_cast<uint8_t>(m.color + 4 * keep);
    uint32_t nf = m.flags;
    int seen_uv = 0;
    for (auto [lo, hi] : kUvPairs) {
      if (nf & ((1u << lo) | (1u << hi))) {
        if (seen_uv >= keep) nf &= ~((1u << lo) | (1u << hi));
        ++seen_uv;
      }
    }
    PutBe32(&out[S + so + 0x24], nf);
    PutBe32(&out[S + so + 0x30], nidx);
    PutBe32(&out[S + so + 0x68], nsub);
    out[S + so + 0x84] = top;
  }
  align(128);
  out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(S + end),
             d.begin() + static_cast<ptrdiff_t>(data_end));
  const uint32_t new_footer = static_cast<uint32_t>(out.size() - 128);
  PutBe32(&out[S + 0x3C], new_footer);
  if (L.dq != 0 && L.dq != 0xFFFFFFFFu) PutBe32(&out[0], new_footer);
  out.insert(out.end(), d.begin() + static_cast<ptrdiff_t>(data_end), d.end());
  return out;
}

void FixBounds(Bytes& d) {
  SceneLayout L;
  if (!ParseLayout(d, false, L)) return;
  const size_t S = L.scene;
  if (BeF32(&d[S + 0x2C]) > 0.0f) return;
  float cx = 0, cy = 0, cz = 0, r2 = 0;
  for (int i = 0; i < 3; ++i) {
    const float lo = BeF32(&d[S + i * 4]), hi = BeF32(&d[S + 0x10 + i * 4]);
    const float c = 0.5f * (lo + hi);
    const float h = 0.5f * (hi - lo);
    if (i == 0) cx = c;
    else if (i == 1) cy = c;
    else cz = c;
    r2 += h * h;
  }
  PutBeF32(&d[S + 0x20], cx);
  PutBeF32(&d[S + 0x24], cy);
  PutBeF32(&d[S + 0x28], cz);
  PutBeF32(&d[S + 0x2C], std::sqrt(r2));
}

void RemapExtraBones(Bytes& d) {
  SceneLayout L;
  if (!ParseLayout(d, false, L)) return;
  const size_t S = L.scene;
  for (uint32_t i = 0; i < L.mesh_count; ++i) {
    const size_t o = S + L.off_mesh + i * kWorSmesh;
    if (o + kWorSmesh > d.size()) break;
    const int32_t sub = static_cast<int32_t>(Be32(&d[o + 0x68]));
    if (sub < 0) continue;
    const size_t c = S + static_cast<size_t>(sub);
    if (CafeSize(d, c, 32) == 0) continue;
    const uint32_t n_sub = Be32(&d[c + 20]) + Be32(&d[c + 24]) + Be32(&d[c + 28]);
    size_t p = c + 32;
    uint8_t top = 0;
    for (uint32_t si = 0; si < n_sub; ++si) {
      if (p + 16 > d.size()) break;
      const uint32_t cnt = Be32(&d[p]);
      for (int b = 4; b < 8; ++b) {
        if (d[p + b] > kMaxBone) d[p + b] = 0;
        top = std::max(top, d[p + b]);
      }
      p += 16 + size_t(cnt) * 32;
    }
    d[o + 0x84] = std::min<uint8_t>(d[o + 0x84], top);
  }
}

size_t AlignVal(size_t v, size_t a) { return (v + a - 1) & ~(a - 1); }

Bytes TileX360(const uint8_t* src, uint32_t wb, uint32_t hb, uint32_t bpb) {
  const uint32_t log_bpb = (bpb == 4) ? 2 : (bpb == 8 ? 3 : 4);
  const uint32_t pw = static_cast<uint32_t>(AlignVal(wb, 32));
  const uint32_t ph = static_cast<uint32_t>(AlignVal(hb, 32));
  const uint32_t aligned_bytes = static_cast<uint32_t>(AlignVal(size_t(pw) * ph * bpb, kTexPage));
  Bytes out(aligned_bytes, 0);
  for (uint32_t y = 0; y < hb; ++y) {
    for (uint32_t x = 0; x < wb; ++x) {
      const uint32_t macro = ((y >> 5) * (pw >> 5) + (x >> 5)) << (log_bpb + 7);
      const uint32_t micro = ((x & 7u) + ((y & 0xEu) << 2)) << log_bpb;
      const uint32_t offset = macro + ((micro & ~0xFu) << 1) + (micro & 0xFu) + ((y & 1u) << 4);
      const uint32_t dst_off = (((offset & ~0x1FFu) << 3) + ((y & 16u) << 7) + ((offset & 0x1C0u) << 2) +
                                (((((y & 8u) >> 2) + (x >> 3)) & 3u) << 6) + (offset & 0x3Fu)) >>
                               log_bpb;
      const size_t byte_pos = size_t(dst_off) * bpb;
      if (byte_pos + bpb <= out.size()) {
        std::memcpy(&out[byte_pos], src + (size_t(y) * wb + x) * bpb, bpb);
      }
    }
  }
  return out;
}

void Swap16InPlace(Bytes& b) {
  for (size_t i = 0; i + 1 < b.size(); i += 2) std::swap(b[i], b[i + 1]);
}
void Swap32InPlace(Bytes& b) {
  for (size_t i = 0; i + 3 < b.size(); i += 4) {
    std::swap(b[i], b[i + 3]);
    std::swap(b[i + 1], b[i + 2]);
  }
}

}  // namespace

bool IsWtSkin(const Bytes& d) {
  if (d.size() < 0xC0) return false;
  if (d[0x20] == 0x04 && d[0x21] == 0x10) return true;
  const uint32_t a = Be32(&d[0]), b = Be32(&d[4]);
  return (a != 0 && a != 0xFFFFFFFFu) && b == 0xFFFFFFFFu;
}

bool IsWorSkin(const Bytes& d) {
  return d.size() >= 0x180 && d[0x80] == 0x04 && d[0x81] == 0x10;
}

Bytes ConvertSkinWtToWor(const Bytes& wt) {
  if (!IsWtSkin(wt)) return {};
  SceneLayout L;
  if (!ParseLayout(wt, true, L)) return {};
  const size_t S = L.scene;
  const uint32_t footer = Be32(&wt[S + 0x3C]);
  const size_t data_end = 32 + footer;
  if (data_end > wt.size()) return {};

  const uint32_t n = L.mesh_count;
  const bool ghsh_smesh = (n > 0 && Be32(&wt[S + 0x8C]) == L.off_mesh + n * kWorSmesh);
  const size_t smesh_sz = ghsh_smesh ? kWorSmesh : kWtSmesh;
  const size_t mesh_end = L.off_mesh + size_t(n) * smesh_sz;
  if (S + mesh_end > data_end) return {};

  const size_t grow = size_t(n) * (kWorSmesh - smesh_sz);
  const size_t delta = (grow + 127) & ~size_t(127);

  Bytes out(wt.begin(), wt.begin() + 32);
  out.resize(128, 0);
  const Bytes mats = WorMaterials(wt, L);
  out.insert(out.end(), mats.begin(), mats.end());
  while (out.size() % 128 != 0) out.push_back(0);
  const size_t S2 = out.size();

  Bytes sc(wt.begin() + static_cast<ptrdiff_t>(S), wt.begin() + static_cast<ptrdiff_t>(S + L.off_mesh));
  std::unordered_map<uint32_t, uint32_t> mat_tpl;
  {
    size_t mo = L.mat_start + 16;
    for (uint16_t i = 0; i < L.mat_count && mo + 148 <= wt.size(); ++i) {
      const uint32_t chk = Be32(&wt[mo]);
      const uint32_t tpl = Be32(&wt[mo + 8 + 104]);
      const uint32_t sz = Be32(&wt[mo + 8 + 104 + 8 + 28]);
      mat_tpl[chk] = tpl;
      mo += sz;
    }
  }

  for (uint32_t i = 0; i < n; ++i) {
    const size_t o = S + L.off_mesh + size_t(i) * smesh_sz;
    if (ghsh_smesh) {
      Bytes wm(wt.begin() + static_cast<ptrdiff_t>(o), wt.begin() + static_cast<ptrdiff_t>(o + kWorSmesh));
      const int32_t sub = static_cast<int32_t>(Be32(&wm[0x68]));
      if (sub >= 0) PutBe32(&wm[0x68], static_cast<uint32_t>(sub + delta));
      const uint32_t vs = Be32(&wm[0x18]);
      if (vs) PutBe32(&wm[0x18], static_cast<uint32_t>(vs + delta));
      PutBe32(&wm[0x30], static_cast<uint32_t>(Be32(&wm[0x30]) + delta));
      PutBe32(&wm[0x24], WorFlags(Be32(&wm[0x24])));
      sc.insert(sc.end(), wm.begin(), wm.end());
    } else {
      Bytes wm(kWorSmesh, 0);
      std::memcpy(&wm[0], &wt[o], 16);
      const int32_t sub = static_cast<int32_t>(Be32(&wt[o + 0x5C]));
      const uint16_t faces = Be16(&wt[o + 0x44]), verts = Be16(&wt[o + 0x46]);
      const uint32_t unk = Be32(&wt[o + 0x50]);
      const size_t voff = (sub >= 0) ? 0x18 : 0x10;
      PutBe32(&wm[voff], static_cast<uint32_t>(Be32(&wt[o + 0x10]) + delta));
      wm[voff + 4] = wt[o + 0x2B];
      PutBe16(&wm[voff + 6], verts);
      uint32_t fl = WorFlags(Be32(&wt[o + 0x24]));
      const auto it_tpl = mat_tpl.find(Be32(&wt[o + 0x34]));
      if (it_tpl != mat_tpl.end() && it_tpl->second == 0xF7541074u && (fl & (1u << 18)) && !(fl & (1u << 26))) {
        fl = (fl & ~(1u << 18)) | (1u << 26);
      }
      PutBe32(&wm[0x24], fl);
      if (sub >= 0) {
        PutBe32(&wm[0x28], 0x111u);
        PutBe32(&wm[0x2C], 0x00FFEDBEu);
      }
      PutBe32(&wm[0x30], static_cast<uint32_t>(Be32(&wt[o + 0x58]) + delta));
      PutBe32(&wm[0x34], 0xFFFFFFFFu);
      PutBe32(&wm[0x38], 0xFFFFFFFFu);
      PutBe32(&wm[0x3C], uint32_t(faces) * 2u);
      PutBe32(&wm[0x44], 0x102u);
      std::memcpy(&wm[0x48], &wt[o + 0x2C], 4);
      PutBe32(&wm[0x50], Be32(&wt[o + 0x34]));
      PutBe32(&wm[0x54], 0xFFFFFFFFu);
      PutBe32(&wm[0x58], 0xFFFFFFFFu);
      PutBe32(&wm[0x64], Be32(&wt[o + 0x64]));
      PutBe32(&wm[0x68], (sub >= 0) ? static_cast<uint32_t>(sub + delta) : 0xFFFFFFFFu);
      PutBe16(&wm[0x7A], faces);
      PutBe16(&wm[0x7C], verts);
      wm[0x82] = 0xFF;
      wm[0x84] = static_cast<uint8_t>((unk >> 8) & 0xFF);
      wm[0x85] = static_cast<uint8_t>((unk >> 16) & 0xFF);
      sc.insert(sc.end(), wm.begin(), wm.end());
    }
  }
  sc.resize(sc.size() + (delta - grow), 0xEA);
  sc.insert(sc.end(), wt.begin() + static_cast<ptrdiff_t>(S + mesh_end),
            wt.begin() + static_cast<ptrdiff_t>(data_end));

  if (!ghsh_smesh) {
    std::unordered_map<size_t, uint8_t> done_vb;
    for (uint32_t i = 0; i < n; ++i) {
      const size_t o = S + L.off_mesh + size_t(i) * kWtSmesh;
      if (static_cast<int32_t>(Be32(&wt[o + 0x5C])) >= 0) continue;
      const uint32_t flags = Be32(&wt[o + 0x24]);
      const uint8_t stride = wt[o + 0x2B];
      const uint16_t verts = Be16(&wt[o + 0x46]);
      size_t raw_s = 0, pack_s = 0;
      for (const auto& p : VertexParts(flags, false)) raw_s += p.size;
      for (const auto& p : VertexParts(flags, true)) pack_s += p.size;
      if (stride != raw_s || raw_s == pack_s || verts == 0) continue;
      const size_t vb = Be32(&wt[o + 0x10]) + delta + 32;
      auto it = done_vb.find(vb);
      if (it == done_vb.end()) {
        if (vb + size_t(verts) * raw_s > sc.size()) continue;
        done_vb[vb] = CompressVertices(sc, vb, verts, flags);
      }
      sc[L.off_mesh + size_t(i) * kWorSmesh + 0x14] = done_vb[vb];
    }
  }

  for (size_t x : {size_t(0x48), size_t(0x50), size_t(0x8C)}) {
    const uint32_t rv = Be32(&wt[S + x]);
    if (rv >= mesh_end) PutBe32(&sc[x], static_cast<uint32_t>(rv + delta));
  }
  PutBe32(&sc[0x64], 0);
  PutBe32(&sc[0x78], 0xFFFFFFFFu);

  out.insert(out.end(), sc.begin(), sc.end());
  const uint32_t new_footer = static_cast<uint32_t>(out.size() - 128);
  PutBe32(&out[S2 + 0x3C], new_footer);
  if (L.dq != 0 && L.dq != 0xFFFFFFFFu) PutBe32(&out[0], new_footer);
  out.insert(out.end(), wt.begin() + static_cast<ptrdiff_t>(data_end), wt.end());

  out = PcWeightedToX360(out);
  FixBounds(out);
  RemapExtraBones(out);
  return IsWorSkin(out) ? out : Bytes{};
}

bool IsPcTex(const Bytes& d) {
  if (d.size() < 32 || Be32(&d[0]) != kTexMagic) return false;
  const uint16_t cnt = Be16(&d[6]);
  const uint32_t tbl = Be32(&d[8]);
  if (cnt == 0 || tbl + size_t(cnt) * kTexEntry > d.size()) return false;
  for (uint16_t i = 0; i < cnt; ++i) {
    const uint32_t off = Be32(&d[tbl + size_t(i) * kTexEntry + 28]);
    if (off + 4 <= d.size() && std::memcmp(&d[off], "DDS ", 4) == 0) return true;
  }
  return false;
}

Bytes ConvertTexPcToX360(const Bytes& d, uint32_t max_size) {
  if (!IsPcTex(d)) return d;
  const uint16_t cnt = Be16(&d[6]);
  const uint32_t tbl = Be32(&d[8]);
  if (tbl + size_t(cnt) * kTexEntry > d.size()) return {};

  struct TexEntryOut {
    Bytes src;
    uint16_t w = 0, h = 0;
    uint8_t comp = 0, bpp = 0;
    Bytes data;
    Bytes d3d;
  };
  std::vector<TexEntryOut> entries;
  entries.reserve(cnt);

  for (uint16_t i = 0; i < cnt; ++i) {
    const size_t eo = tbl + size_t(i) * kTexEntry;
    const uint32_t off = Be32(&d[eo + 28]);
    const uint32_t sz = Be32(&d[eo + 32]);
    if (off + sz > d.size() || sz < 128 || std::memcmp(&d[off], "DDS ", 4) != 0) return {};

    const uint8_t* dds = &d[off];
    const uint32_t h_full = Le32(dds + 12), w_full = Le32(dds + 16);
    const uint32_t mips = std::max<uint32_t>(1, Le32(dds + 28));
    const uint32_t pf_flags = Le32(dds + 80);
    const uint32_t fourcc = Le32(dds + 84);
    const uint32_t caps2 = Le32(dds + 112);
    const bool cube = (caps2 & 0x200u) != 0;

    uint32_t block = 4, bpb = 8, comp = 1, bpp = 4, xe_fmt = 18;
    if (pf_flags & 4u) {
      if (fourcc == 0x31545844u) {  // DXT1
        block = 4; bpb = 8; comp = 1; bpp = 4; xe_fmt = 18;
      } else if (fourcc == 0x35545844u || fourcc == 0x34545844u ||
                 fourcc == 0x33545844u || fourcc == 0x32545844u) {  // DXT5/4/3/2
        block = 4; bpb = 16; comp = 5; bpp = 8; xe_fmt = 20;
      } else {
        return {};
      }
    } else if (Le32(dds + 88) == 32) {
      block = 1; bpb = 4; comp = 0; bpp = 32; xe_fmt = 6;
    } else {
      return {};
    }

    size_t body_off = 128;
    if (fourcc == 0x30315844u && sz >= 148) body_off = 148;  // DX10 header if any

    uint32_t level = 0;
    while (level + 1 < mips && std::max(w_full >> level, h_full >> level) > max_size) ++level;

    auto lvl_sz = [&](uint32_t lw, uint32_t lh) -> size_t {
      const size_t wb = std::max<size_t>(1, (lw + block - 1) / block);
      const size_t hb = std::max<size_t>(1, (lh + block - 1) / block);
      return wb * hb * bpb;
    };

    size_t face_stride = 0;
    for (uint32_t m = 0; m < mips; ++m) {
      face_stride += lvl_sz(std::max<uint32_t>(1, w_full >> m), std::max<uint32_t>(1, h_full >> m));
    }
    size_t lvl_off = 0;
    for (uint32_t m = 0; m < level; ++m) {
      lvl_off += lvl_sz(std::max<uint32_t>(1, w_full >> m), std::max<uint32_t>(1, h_full >> m));
    }

    const uint32_t w = std::max<uint32_t>(1, w_full >> level);
    const uint32_t h = std::max<uint32_t>(1, h_full >> level);
    const uint32_t wb = std::max<uint32_t>(1, (w + block - 1) / block);
    const uint32_t hb = std::max<uint32_t>(1, (h + block - 1) / block);
    const size_t need = size_t(wb) * hb * bpb;
    const uint32_t nfaces = cube ? 6 : 1;

    Bytes tiled_all;
    for (uint32_t fi = 0; fi < nfaces; ++fi) {
      const size_t src_off = body_off + size_t(fi) * face_stride + lvl_off;
      if (src_off + need > sz) return {};
      Bytes t = TileX360(dds + src_off, wb, hb, bpb);
      if (comp == 0) Swap32InPlace(t);
      else Swap16InPlace(t);
      tiled_all.insert(tiled_all.end(), t.begin(), t.end());
    }

    static const uint8_t kD3d2d[kD3dHeader] = {
        0x00, 0x20, 0x00, 0x03, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff, 0x00, 0x00, 0xff, 0xff,
        0x00, 0x00, 0x80, 0x00, 0x00, 0x02, 0x00, 0x00, 0x00, 0x52, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x0d, 0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0a, 0x00};
    static const uint8_t kD3dCube[kD3dHeader] = {
        0x00, 0x20, 0x00, 0x03, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xff, 0xff, 0x00, 0x00, 0xff, 0xff,
        0x00, 0x00, 0x80, 0x80, 0x00, 0x02, 0x00, 0x00, 0x00, 0x86, 0x14, 0x07, 0xe0,
        0x3f, 0x00, 0x00, 0x0c, 0x14, 0x00, 0x00, 0x01, 0x40, 0x00, 0x00, 0x0e, 0x00};
    const uint8_t* tpl = cube ? kD3dCube : kD3d2d;
    Bytes d3d(tpl, tpl + kD3dHeader);
    uint32_t d0 = Be32(&d3d[28]), d1 = Be32(&d3d[32]), d2 = Be32(&d3d[36]), d4 = Be32(&d3d[44]);
    const uint32_t pitch = static_cast<uint32_t>(AlignVal(w, (comp != 0) ? 128u : 32u)) / 32u;
    d0 = (d0 & ~(0x1FFu << 22)) | (pitch << 22);
    d1 = (d1 & ~0x3Fu) | xe_fmt;
    if (comp != 0) d1 = (d1 & ~(3u << 6)) | (1u << 6);  // 8in16
    d2 = (d2 & ~0x3FFFFFFu) | (w - 1u) | ((h - 1u) << 13);
    d4 &= ~(0xFu << 6);  // mipmax = 0: solo nivel 0
    PutBe32(&d3d[28], d0);
    PutBe32(&d3d[32], d1);
    PutBe32(&d3d[36], d2);
    PutBe32(&d3d[44], d4);

    TexEntryOut en;
    en.src.assign(d.begin() + static_cast<ptrdiff_t>(eo), d.begin() + static_cast<ptrdiff_t>(eo + kTexEntry));
    en.w = static_cast<uint16_t>(w);
    en.h = static_cast<uint16_t>(h);
    en.comp = static_cast<uint8_t>(comp);
    en.bpp = static_cast<uint8_t>(bpp);
    en.data = std::move(tiled_all);
    en.d3d = std::move(d3d);
    entries.push_back(std::move(en));
  }

  const size_t d3d_start = tbl + size_t(cnt) * kTexEntry;
  const size_t d3d_end = d3d_start + size_t(cnt) * kD3dHeader;
  const size_t data_start = AlignVal(d3d_end, kTexPage);

  Bytes out(d.begin(), d.begin() + static_cast<ptrdiff_t>(tbl));
  PutBe32(&out[12], static_cast<uint32_t>(d3d_end));

  Bytes table_buf, d3d_buf, blob;
  for (size_t i = 0; i < entries.size(); ++i) {
    const auto& en = entries[i];
    const uint32_t base = static_cast<uint32_t>(data_start + blob.size());
    const uint32_t sz = static_cast<uint32_t>(en.data.size());
    blob.insert(blob.end(), en.data.begin(), en.data.end());
    while (blob.size() % kTexPage != 0) blob.push_back(0);

    Bytes e = en.src;
    e[2] = 0x02;
    PutBe16(&e[8], en.w);
    PutBe16(&e[10], en.h);
    PutBe16(&e[12], 1);
    PutBe16(&e[14], en.w);
    PutBe16(&e[16], en.h);
    PutBe16(&e[18], 1);
    e[20] = 1;
    e[21] = en.bpp;
    e[22] = en.comp;
    e[23] = 0;
    PutBe32(&e[24], base + sz);
    PutBe32(&e[28], static_cast<uint32_t>(d3d_start + i * kD3dHeader));
    PutBe32(&e[32], sz);
    PutBe32(&e[36], base);
    table_buf.insert(table_buf.end(), e.begin(), e.end());
    d3d_buf.insert(d3d_buf.end(), en.d3d.begin(), en.d3d.end());
  }
  out.insert(out.end(), table_buf.begin(), table_buf.end());
  out.insert(out.end(), d3d_buf.begin(), d3d_buf.end());
  out.resize(data_start, 0);
  out.insert(out.end(), blob.begin(), blob.end());
  return out;
}

}  // namespace re_wor::mods
