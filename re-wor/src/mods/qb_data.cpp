#include "mods/qb_data.hpp"

#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <cstring>
#include <stdexcept>

// Compresor deflate (miniz, dominio publico, el que trae SDL3). Solo la parte de comprimir.
#define SDL_malloc malloc
#define SDL_free free
#define SDL_realloc realloc
#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Weverything"
#endif
#include "thirdparty/rexglue-sdk/thirdparty/sdl3/src/video/miniz.h"
#if defined(__clang__)
#pragma clang diagnostic pop
#endif

namespace re_wor::mods {

namespace {
constexpr uint32_t kLastType = 0x2CB3EF3B;
constexpr size_t kChunk = 0x80000;

uint32_t Crc(const uint8_t* p, size_t n, bool lower) {
  uint32_t c = 0xFFFFFFFFu;
  for (size_t i = 0; i < n; ++i) {
    uint8_t ch = p[i];
    if (lower && ch >= 'A' && ch <= 'Z') ch = static_cast<uint8_t>(ch + 32);
    c ^= ch;
    for (int k = 0; k < 8; ++k) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
  }
  return c;
}

[[noreturn]] void Bad(const char* what) { throw std::runtime_error(what); }

// ------------------------------------------------------------------ inflate (RFC 1951)
class Inflate {
 public:
  Inflate(const uint8_t* p, size_t n, Bytes& out) : p_(p), n_(n), out_(out) {}
  void Run() {
    for (bool final = false; !final;) {
      final = Bits(1) != 0;
      switch (Bits(2)) {
        case 0: Stored(); break;
        case 1: Fixed(); break;
        case 2: Dynamic(); break;
        default: Bad("deflate: bloque no valido");
      }
    }
  }

 private:
  struct Huff {
    uint16_t count[16]{};
    uint16_t sym[288]{};
  };
  uint32_t Bits(int need) {
    while (cnt_ < need) {
      if (pos_ >= n_) Bad("deflate: datos cortados");
      buf_ |= uint32_t(p_[pos_++]) << cnt_;
      cnt_ += 8;
    }
    const uint32_t v = buf_ & ((1u << need) - 1);
    buf_ >>= need;
    cnt_ -= need;
    return v;
  }
  static void Make(Huff& h, const uint8_t* len, int n) {
    std::fill(std::begin(h.count), std::end(h.count), uint16_t(0));
    for (int i = 0; i < n; ++i) h.count[len[i]]++;
    h.count[0] = 0;
    uint16_t offs[17]{};
    for (int i = 1; i < 16; ++i) offs[i + 1] = static_cast<uint16_t>(offs[i] + h.count[i]);
    for (int i = 0; i < n; ++i) if (len[i]) h.sym[offs[len[i]]++] = static_cast<uint16_t>(i);
  }
  int Decode(const Huff& h) {
    int code = 0, first = 0, index = 0;
    for (int len = 1; len <= 15; ++len) {
      code |= static_cast<int>(Bits(1));
      const int c = h.count[len];
      if (code - c < first) return h.sym[index + (code - first)];
      index += c;
      first = (first + c) << 1;
      code <<= 1;
    }
    Bad("deflate: codigo no valido");
  }
  void Stored() {
    buf_ = 0;
    cnt_ = 0;
    if (pos_ + 4 > n_) Bad("deflate: datos cortados");
    const size_t len = static_cast<size_t>(p_[pos_] | (p_[pos_ + 1] << 8));
    pos_ += 4;
    if (pos_ + len > n_) Bad("deflate: datos cortados");
    out_.insert(out_.end(), p_ + pos_, p_ + pos_ + len);
    pos_ += len;
  }
  void Codes(const Huff& l, const Huff& d) {
    static const uint16_t lb[] = {3,  4,  5,  6,  7,  8,  9,  10, 11,  13,  15,  17,  19,  23, 27,
                                  31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258};
    static const uint8_t le[] = {0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0};
    static const uint16_t db[] = {1,   2,   3,   4,   5,   7,    9,    13,   17,   25,   33,   49,   65,    97,    129,
                                  193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577};
    static const uint8_t de[] = {0, 0, 0, 0, 1, 1, 2, 2,  3,  3,  4,  4,  5,  5,  6,
                                 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13};
    for (;;) {
      int s = Decode(l);
      if (s < 256) {
        out_.push_back(static_cast<uint8_t>(s));
        continue;
      }
      if (s == 256) return;
      s -= 257;
      if (s >= 29) Bad("deflate: longitud no valida");
      const size_t len = lb[s] + Bits(le[s]);
      const int ds = Decode(d);
      if (ds >= 30) Bad("deflate: distancia no valida");
      const size_t dist = db[ds] + Bits(de[ds]);
      if (dist > out_.size()) Bad("deflate: distancia no valida");
      for (size_t i = 0, from = out_.size() - dist; i < len; ++i) {
        const uint8_t b = out_[from + i];   // copia: push_back puede mover el vector
        out_.push_back(b);
      }
    }
  }
  void Fixed() {
    uint8_t len[288];
    for (int i = 0; i < 288; ++i) len[i] = static_cast<uint8_t>(i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8);
    Huff l, d;
    Make(l, len, 288);
    std::fill(len, len + 30, uint8_t(5));
    Make(d, len, 30);
    Codes(l, d);
  }
  void Dynamic() {
    static const uint8_t order[] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
    const int nl = static_cast<int>(Bits(5)) + 257;
    const int nd = static_cast<int>(Bits(5)) + 1;
    const int nc = static_cast<int>(Bits(4)) + 4;
    if (nl > 286 || nd > 30) Bad("deflate: tabla no valida");
    uint8_t len[320]{};
    for (int i = 0; i < nc; ++i) len[order[i]] = static_cast<uint8_t>(Bits(3));
    Huff c, l, d;
    Make(c, len, 19);
    std::fill(std::begin(len), std::end(len), uint8_t(0));
    for (int i = 0; i < nl + nd;) {
      const int s = Decode(c);
      if (s < 16) {
        len[i++] = static_cast<uint8_t>(s);
        continue;
      }
      uint8_t prev = 0;
      int rep;
      if (s == 16) {
        if (!i) Bad("deflate: tabla no valida");
        prev = len[i - 1];
        rep = 3 + static_cast<int>(Bits(2));
      } else {
        rep = s == 17 ? 3 + static_cast<int>(Bits(3)) : 11 + static_cast<int>(Bits(7));
      }
      if (i + rep > nl + nd) Bad("deflate: tabla no valida");
      while (rep--) len[i++] = prev;
    }
    Make(l, len, nl);
    Make(d, len + nl, nd);
    Codes(l, d);
  }
  const uint8_t* p_;
  size_t n_, pos_ = 0;
  Bytes& out_;
  uint32_t buf_ = 0;
  int cnt_ = 0;
};

void Pad(Bytes& b, size_t align, uint8_t v = 0) { while (b.size() % align) b.push_back(v); }
void Add32(Bytes& b, uint32_t v) {
  b.resize(b.size() + 4);
  Put32(&b[b.size() - 4], v);
}

size_t AlignFor(uint32_t type) {
  static const uint32_t k4096[] = {QbKey(".tex"), QbKey(".scn"), QbKey(".skin"), QbKey(".img"), QbKey(".table")};
  if (type == 0x745DCD45) return 128;   // .ska
  return std::find(std::begin(k4096), std::end(k4096), type) != std::end(k4096) ? 4096 : 32;
}
}  // namespace

uint32_t Get32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
void Put32(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v >> 24);
  p[1] = uint8_t(v >> 16);
  p[2] = uint8_t(v >> 8);
  p[3] = uint8_t(v);
}

uint32_t QbKey(std::string_view t) { return Crc(reinterpret_cast<const uint8_t*>(t.data()), t.size(), true); }
uint32_t QsKey(std::u16string_view t) {
  Bytes b;
  for (char16_t c : t) {
    b.push_back(uint8_t(c));
    b.push_back(uint8_t(c >> 8));
  }
  return Crc(b.data(), b.size(), false);
}

std::u16string Utf16(std::string_view s) {
  std::u16string out;
  for (size_t i = 0; i < s.size();) {
    const uint8_t c = static_cast<uint8_t>(s[i]);
    const int n = c < 0x80 ? 1 : (c >> 5) == 6 ? 2 : (c >> 4) == 14 ? 3 : (c >> 3) == 30 ? 4 : 1;
    uint32_t v = n == 1 ? (c < 0x80 ? c : uint32_t('?')) : c & (0xFFu >> (n + 1));
    for (size_t k = 1; k < static_cast<size_t>(n); ++k)
      v = (v << 6) | (i + k < s.size() ? static_cast<uint8_t>(s[i + k]) & 0x3Fu : 0u);
    i += static_cast<size_t>(n);
    if (v >= 0x10000) {
      v -= 0x10000;
      out.push_back(static_cast<char16_t>(0xD800 + (v >> 10)));
      out.push_back(static_cast<char16_t>(0xDC00 + (v & 0x3FF)));
    } else {
      out.push_back(static_cast<char16_t>(v));
    }
  }
  return out;
}

// ---------------------------------------------------------------------------- CHNK
bool IsChnk(const Bytes& d) { return d.size() >= 0x80 && std::memcmp(d.data(), "CHNK", 4) == 0; }

Bytes DeChnk(const Bytes& d) {
  if (!IsChnk(d)) return d;
  Bytes out;
  for (size_t off = 0; off + 0x80 <= d.size() && std::memcmp(&d[off], "CHNK", 4) == 0;) {
    const uint32_t hdr = Get32(&d[off + 4]), comp = Get32(&d[off + 8]), next = Get32(&d[off + 12]);
    if (off + hdr + comp > d.size()) Bad("CHNK cortado");
    Inflate(&d[off + hdr], comp, out).Run();
    if (next == 0 || next == 0xFFFFFFFFu) break;
    off += next;
  }
  return out;
}

Bytes Chnk(const Bytes& d) {
  struct Block {
    size_t off, len, total;
    Bytes comp;
  };
  std::vector<Block> blocks;
  for (size_t i = 0; i < std::max<size_t>(d.size(), 1); i += kChunk) {
    Block b{i, std::min(kChunk, d.size() - i), 0, {}};
    size_t n = 0;
    void* p = tdefl_compress_mem_to_heap(d.data() + i, b.len, &n, 512);   // 512 = esfuerzo; sin cabecera zlib
    if (!p) Bad("no se pudo comprimir");
    b.comp.assign(static_cast<uint8_t*>(p), static_cast<uint8_t*>(p) + n);
    free(p);
    b.total = (0x80 + n + 0x7FF) & ~size_t(0x7FF);
    blocks.push_back(std::move(b));
  }
  Bytes out;
  for (size_t k = 0; k < blocks.size(); ++k) {
    const Block& b = blocks[k];
    const bool last = k + 1 == blocks.size();
    const size_t at = out.size();
    out.resize(at + b.total);
    uint8_t* h = &out[at];
    std::memcpy(h, "CHNK", 4);
    Put32(h + 4, 0x80);
    Put32(h + 8, static_cast<uint32_t>(b.comp.size()));
    Put32(h + 12, last ? 0xFFFFFFFFu : static_cast<uint32_t>(b.total));
    Put32(h + 16, last ? 0u : static_cast<uint32_t>(blocks[k + 1].total));
    Put32(h + 20, static_cast<uint32_t>(b.len));
    Put32(h + 24, static_cast<uint32_t>(b.off));
    std::memcpy(h + 0x80, b.comp.data(), b.comp.size());
  }
  return out;
}

// ---------------------------------------------------------------------------- PAK
Pak Pak::Read(const Bytes& d) {
  Pak pak;
  pak.first_data = d.size();
  bool end = false;
  for (size_t off = 0; off + 32 <= d.size(); off += 32) {
    const uint8_t* h = &d[off];
    const uint32_t o = Get32(h + 4), size = Get32(h + 8);
    PakEntry e{Get32(h), Get32(h + 12), Get32(h + 16), Get32(h + 20), Get32(h + 24), Get32(h + 28), {}};
    if (e.type == kLastType || e.type == QbKey(".last") || (!o && !size)) {
      pak.last = e;
      end = true;
      break;
    }
    const size_t at = off + o;
    if (at + size > d.size()) Bad("PAK cortado");
    pak.first_data = std::min(pak.first_data, at);
    e.data.assign(d.begin() + static_cast<ptrdiff_t>(at), d.begin() + static_cast<ptrdiff_t>(at + size));
    pak.entries.push_back(std::move(e));
  }
  if (!end) Bad("PAK sin entrada final");
  return pak;
}

Bytes Pak::Build() const {
  Bytes out(std::max(first_data, ((entries.size() + 1) * 32 + 0xFFF) & ~size_t(0xFFF)));
  auto head = [&](size_t i, uint32_t type, size_t at, size_t size, const PakEntry& e) {
    uint8_t* h = &out[i * 32];
    const uint32_t v[8] = {type, static_cast<uint32_t>(at - i * 32), static_cast<uint32_t>(size), e.ctx, e.fullname,
                           e.name, e.parent, e.flags};
    for (int k = 0; k < 8; ++k) Put32(h + 4 * k, v[k]);
  };
  for (size_t i = 0; i < entries.size(); ++i) {
    Pad(out, AlignFor(entries[i].type));
    head(i, entries[i].type, out.size(), entries[i].data.size(), entries[i]);
    out.insert(out.end(), entries[i].data.begin(), entries[i].data.end());
  }
  Pad(out, 32);
  head(entries.size(), kLastType, out.size(), 4, last);
  out.insert(out.end(), 4, uint8_t(0xAB));
  Pad(out, 16);
  Pad(out, 0x1000, 0xAB);
  if (out.size() < 0x8000) out.resize(0x8000, 0xAB);
  return out;
}

// ---------------------------------------------------------------------------- QB
namespace {
bool Known(uint8_t k) {
  return k <= qb::kVector || k == qb::kStruct || k == qb::kArray || k == qb::kKey || (k >= 0x1A && k <= 0x1C);
}

struct Reader {
  const uint8_t* d;
  size_t n;
  uint32_t U(size_t o) const {
    if (o + 4 > n) Bad("QB cortado");
    return Get32(d + o);
  }

  // value: campo de 4 bytes del item o miembro. Devuelve el valor y, en end, donde acaban sus datos (0 = en linea)
  std::shared_ptr<QbValue> Value(uint8_t kind, uint32_t value, size_t& end, int depth = 0) const {
    if (depth > 64) Bad("QB: demasiados niveles");
    auto v = std::make_shared<QbValue>();
    end = 0;
    if (kind == qb::kStruct) {
      end = size_t(value) + 8;
      for (size_t p = U(size_t(value) + 4); p;) {
        QbMember m{static_cast<uint8_t>(U(p) >> 8), U(p + 4), nullptr};
        if (!Known(m.kind)) Bad("QB: tipo de miembro desconocido");
        size_t e = 0;
        m.value = Value(m.kind, U(p + 8), e, depth + 1);
        end = std::max({end, p + 16, e});
        const size_t next = U(p + 12);
        if (next && next <= p) Bad("QB: miembros en bucle");
        p = next;
        v->members.push_back(std::move(m));
      }
    } else if (kind == qb::kArray) {
      const uint32_t count = U(size_t(value) + 4);
      v->elem = static_cast<uint8_t>(U(value) >> 8);
      if (!Known(v->elem)) Bad("QB: tipo de array desconocido");
      end = size_t(value) + 12;
      if (!count || v->elem == qb::kEmpty) return v;
      const size_t table = count > 1 ? size_t(U(size_t(value) + 8)) : size_t(value) + 8;
      end = std::max(end, table + 4 * size_t(count));
      for (uint32_t i = 0; i < count; ++i) {
        size_t e = 0;
        v->items.push_back(Value(v->elem, U(table + 4 * size_t(i)), e, depth + 1));
        end = std::max(end, e);
      }
    } else if (kind == qb::kString) {
      size_t e = value;
      while (e < n && d[e]) ++e;
      if (e >= n) Bad("QB cortado");
      v->text.assign(reinterpret_cast<const char*>(d + value), e - value);
      end = (e + 1 + 3) & ~size_t(3);
    } else if (kind == qb::kWString) {
      size_t e = value;
      while (e + 1 < n && (d[e] || d[e + 1])) e += 2;
      if (e + 1 >= n) Bad("QB cortado");
      v->text.assign(reinterpret_cast<const char*>(d + value), e - value);
      end = (e + 2 + 3) & ~size_t(3);
    } else if (kind == qb::kPair || kind == qb::kVector) {
      const size_t c = kind == qb::kPair ? 2 : 3;
      for (size_t i = 0; i < c; ++i) {
        const uint32_t u = U(size_t(value) + 4 + 4 * i);
        std::memcpy(&v->vec[i], &u, 4);
      }
      end = size_t(value) + 4 + 4 * c;
    } else {
      v->scalar = value;
    }
    return v;
  }
};

struct Writer {
  Bytes& out;
  // Escribe los datos del valor y devuelve lo que va en el campo de 4 bytes
  uint32_t Value(uint8_t kind, const QbValue& v) {
    const size_t o = out.size();
    if (kind == qb::kStruct) {
      Add32(out, 0x100);
      Add32(out, 0);
      size_t link = o + 4;
      for (const auto& m : v.members) {
        const size_t p = out.size();
        Put32(&out[link], static_cast<uint32_t>(p));
        out.resize(p + 16);
        const uint32_t val = Value(m.kind, *m.value);
        Put32(&out[p], 0x10000u | (uint32_t(m.kind) << 8));
        Put32(&out[p + 4], m.name);
        Put32(&out[p + 8], val);
        link = p + 12;
      }
    } else if (kind == qb::kArray) {
      const size_t c = v.items.size();
      Add32(out, 0x10000u | (uint32_t(v.elem) << 8));
      Add32(out, static_cast<uint32_t>(c));
      Add32(out, 0);
      if (!c) return static_cast<uint32_t>(o);
      size_t table = o + 8;
      if (c > 1) {
        table = out.size();
        Put32(&out[o + 8], static_cast<uint32_t>(table));
        out.resize(table + 4 * c);
      }
      for (size_t i = 0; i < c; ++i) {
        const uint32_t val = Value(v.elem, *v.items[i]);
        Put32(&out[table + 4 * i], val);
      }
    } else if (kind == qb::kString || kind == qb::kWString) {
      out.insert(out.end(), v.text.begin(), v.text.end());
      out.insert(out.end(), kind == qb::kString ? 1 : 2, uint8_t(0));
      Pad(out, 4);
    } else if (kind == qb::kPair || kind == qb::kVector) {
      Add32(out, 0x10000);
      for (size_t i = 0; i < (kind == qb::kPair ? 2u : 3u); ++i) {
        uint32_t u;
        std::memcpy(&u, &v.vec[i], 4);
        Add32(out, u);
      }
    } else {
      return v.scalar;
    }
    return static_cast<uint32_t>(o);
  }
};
}  // namespace

const QbMember* QbValue::Find(uint32_t name) const {
  for (const auto& m : members) if (m.name == name) return &m;
  return nullptr;
}

std::shared_ptr<QbValue> QbValue::Clone() const {
  auto c = std::make_shared<QbValue>(*this);
  for (auto& i : c->items) i = i->Clone();
  for (auto& m : c->members) m.value = m.value->Clone();
  return c;
}

QbFile QbFile::Read(const uint8_t* d, size_t size) {
  QbFile q;
  if (size < 28) Bad("QB cortado");
  q.header.assign(d, d + 28);
  Reader r{d, size};
  for (size_t off = 28; off + 20 <= size;) {
    const uint32_t typ = r.U(off);
    if ((typ & 0xFFFF00FFu) != 0x00200000u) break;
    QbMember it{static_cast<uint8_t>(typ >> 8), r.U(off + 4), nullptr};
    q.file_key = r.U(off + 8);
    if (!Known(it.kind)) Bad("QB: elemento de un tipo que no se puede reescribir");
    size_t end = 0;
    it.value = r.Value(it.kind, r.U(off + 12), end);
    off = (std::max(end, off + 20) + 3) & ~size_t(3);
    q.items.push_back(std::move(it));
  }
  return q;
}

Bytes QbFile::Build() const {
  Bytes out = header;
  Writer w{out};
  for (const auto& it : items) {
    const size_t p = out.size();
    out.resize(p + 20);
    const uint32_t val = w.Value(it.kind, *it.value);
    Put32(&out[p], 0x00200000u | (uint32_t(it.kind) << 8));
    Put32(&out[p + 4], it.name);
    Put32(&out[p + 8], file_key);
    Put32(&out[p + 12], val);
  }
  if (Get32(&header[16]) == Get32(&header[4]) - 28) Put32(&out[16], static_cast<uint32_t>(out.size() - 28));
  Put32(&out[4], static_cast<uint32_t>(out.size()));
  return out;
}

QbMember* QbFile::Find(uint32_t name) {
  for (auto& i : items) if (i.name == name) return &i;
  return nullptr;
}

}  // namespace re_wor::mods
