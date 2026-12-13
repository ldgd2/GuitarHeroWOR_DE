#include "mods/virtual_cas.hpp"

#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <list>
#include <atomic>
#include <mutex>
#include <set>
#include <tuple>
#include <unordered_map>
#include <vector>

#include <rex/filesystem/entry.h>
#include <rex/filesystem/file.h>

#include <sstream>

#include <rex/logging.h>

#include "mods/mod_preloader.hpp"
#include "mods/qb_data.hpp"
#include "mods/wt_char_convert.hpp"

// Al log del juego (logs/*.log): std::cout no queda en ningun sitio.
#define VCAS_LOG(expr)                 \
  do {                                 \
    std::ostringstream vcas_os_;       \
    vcas_os_ << expr;                  \
    REXLOG_INFO("{}", vcas_os_.str()); \
  } while (0)

namespace re_wor::mods {
namespace {
using rex::X_STATUS;

constexpr uint32_t kCasFlag = 0x200;
constexpr size_t kCasAlign = 0x800;
constexpr size_t kCasChunk = 0x80000;
constexpr size_t kCasHdr = 0x80;
constexpr uint32_t kCasLastType = 0x2CB3EF3B;
// cas_pieces.pak no esta en compress.toc: el juego lo lee entero por su tamano. El original (221184 B) solo
// tiene hueco para ~112 filas; 0x40000 permite ~350 personajes completos (skin + tex + ske + drummer_ske).
constexpr size_t kSafeMaxPakBytes = 0x40000;

// Empaqueta en CHNK deflate sin comprimir (stored, equivalente a zlib LEVEL=0 en cas_archive.py):
// arranca 10x mas rapido y evita desbordamientos del descompresor del juego.
std::tuple<Bytes, uint32_t, uint32_t> EncodeStoredChnk(const Bytes& raw) {
  struct Block {
    Bytes payload;
    size_t span = 0;
    size_t usize = 0;
    size_t out_off = 0;
  };
  std::vector<Block> blocks;
  const size_t total_len = std::max<size_t>(raw.size(), 1);
  for (size_t off = 0; off < total_len; off += kCasChunk) {
    const size_t ulen = std::min(kCasChunk, raw.size() - off);
    Bytes z;
    if (ulen == 0) {
      z = {0x01, 0x00, 0x00, 0xFF, 0xFF};
    } else {
      for (size_t pos = 0; pos < ulen; pos += 65535) {
        const size_t blen = std::min<size_t>(65535, ulen - pos);
        const bool is_last_sub = (pos + blen >= ulen);
        z.push_back(is_last_sub ? 0x01 : 0x00);
        z.push_back(static_cast<uint8_t>(blen & 0xFF));
        z.push_back(static_cast<uint8_t>((blen >> 8) & 0xFF));
        const uint16_t nlen = static_cast<uint16_t>(~blen);
        z.push_back(static_cast<uint8_t>(nlen & 0xFF));
        z.push_back(static_cast<uint8_t>((nlen >> 8) & 0xFF));
        z.insert(z.end(), raw.data() + off + pos, raw.data() + off + pos + blen);
      }
    }
    const size_t span = (kCasHdr + z.size() + kCasAlign - 1) & ~(kCasAlign - 1);
    blocks.push_back({std::move(z), span, ulen, off});
  }
  Bytes blob;
  for (size_t i = 0; i < blocks.size(); ++i) {
    const auto& b = blocks[i];
    const bool is_last = (i + 1 == blocks.size());
    const size_t at = blob.size();
    blob.resize(at + b.span, 0);
    uint8_t* h = blob.data() + at;
    std::memcpy(h, "CHNK", 4);
    Put32(h + 4, static_cast<uint32_t>(kCasHdr));
    Put32(h + 8, static_cast<uint32_t>(b.payload.size()));
    Put32(h + 12, is_last ? 0xFFFFFFFFu : static_cast<uint32_t>(b.span));
    Put32(h + 16, is_last ? 0u : static_cast<uint32_t>(blocks[i + 1].span));
    Put32(h + 20, static_cast<uint32_t>(b.usize));
    Put32(h + 24, static_cast<uint32_t>(b.out_off));
    std::memcpy(h + kCasHdr, b.payload.data(), b.payload.size());
  }
  blob.resize(blob.size() + kCasAlign, 0);
  return {std::move(blob), static_cast<uint32_t>(blocks.size()), static_cast<uint32_t>(blocks[0].span)};
}

std::string LowerAscii(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(),
                 [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
  return s;
}

Bytes ReadWholeFile(const std::filesystem::path& p) {
  std::ifstream f(p, std::ios::binary | std::ios::ate);
  if (!f) return {};
  const auto sz = static_cast<size_t>(f.tellg());
  f.seekg(0);
  Bytes out(sz);
  if (sz > 0) f.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(sz));
  return out;
}

std::filesystem::path FindIniMeshFile(const std::filesystem::path& char_dir, const char* ext) {
  std::error_code ec;
  std::filesystem::path best;
  for (const auto& entry : std::filesystem::recursive_directory_iterator(char_dir, ec)) {
    if (!entry.is_regular_file(ec)) continue;
    const std::string low = LowerAscii(entry.path().filename().string());
    if (low.size() >= std::strlen(ext) &&
        low.compare(low.size() - std::strlen(ext), std::strlen(ext), ext) == 0) {
      if (best.empty() || low.find("body") != std::string::npos) {
        best = entry.path();
      }
    }
  }
  return best;
}

std::filesystem::path FindSkeFile(const std::filesystem::path& char_dir, bool want_drummer) {
  if (char_dir.empty()) return {};
  std::error_code ec;
  std::filesystem::path fallback;
  for (const auto& entry : std::filesystem::recursive_directory_iterator(char_dir, ec)) {
    if (!entry.is_regular_file(ec)) continue;
    const std::string low = LowerAscii(entry.path().filename().string());
    if (low.size() >= 8 && low.compare(low.size() - 8, 8, ".ske.xen") == 0) {
      const bool is_drum = (low.find("drummer") != std::string::npos);
      if (is_drum == want_drummer) return entry.path();
      if (fallback.empty() && !want_drummer) fallback = entry.path();
    }
  }
  return fallback;
}

class MemoryFile final : public rex::filesystem::File {
 public:
  MemoryFile(uint32_t access, rex::filesystem::Entry* entry, const Bytes* data)
      : File(access, entry), data_(data) {}
  void Destroy() override { delete this; }
  rex::X_STATUS ReadSync(std::span<uint8_t> buffer, size_t byte_offset, size_t* out_bytes_read) override {
    if (byte_offset >= data_->size()) {
      if (out_bytes_read) *out_bytes_read = 0;
      return X_STATUS_END_OF_FILE;
    }
    const size_t avail = std::min(buffer.size(), data_->size() - byte_offset);
    std::memcpy(buffer.data(), data_->data() + byte_offset, avail);
    if (out_bytes_read) *out_bytes_read = avail;
    return X_STATUS_SUCCESS;
  }
  rex::X_STATUS WriteSync(std::span<const uint8_t>, size_t, size_t*) override {
    return X_STATUS_ACCESS_DENIED;
  }

 private:
  const Bytes* data_;
};

std::tuple<size_t, uint32_t, uint32_t> CalcStoredChnkMetrics(size_t raw_size) {
  const size_t total_len = std::max<size_t>(raw_size, 1);
  size_t blob_size = 0;
  uint32_t num_blocks = 0;
  uint32_t first_span = 0;
  for (size_t off = 0; off < total_len; off += kCasChunk) {
    const size_t ulen = std::min(kCasChunk, raw_size - off);
    const size_t z_sz = (ulen == 0) ? 5 : (ulen + ((ulen + 65534) / 65535) * 5);
    const size_t span = (kCasHdr + z_sz + kCasAlign - 1) & ~(kCasAlign - 1);
    if (num_blocks == 0) first_span = static_cast<uint32_t>(span);
    blob_size += span;
    ++num_blocks;
  }
  blob_size += kCasAlign;
  return {blob_size, num_blocks, first_span};
}

enum class PieceKind : uint8_t { Skin = 0, Tex = 1, Ske = 2 };

struct VirtualPiece {
  size_t offset = 0;
  size_t size = 0;
  std::filesystem::path source_path;
  PieceKind kind = PieceKind::Skin;
  uint32_t tex_max_sz = 1024;
};

// Cache LRU en RAM de piezas recien convertidas (maximo 8 piezas): cero duplicacion en disco
// y memoria acotada sin importar cuantos GB/TB de personajes existan en mods/characters.
class PieceStreamCache {
 public:
  static constexpr size_t kMaxCachedPieces = 8;

  std::shared_ptr<const Bytes> GetOrLoad(size_t idx, const VirtualPiece& piece) {
    {
      std::lock_guard lock(mu_);
      auto it = map_.find(idx);
      if (it != map_.end()) {
        lru_.splice(lru_.begin(), lru_, it->second.lru_it);
        return it->second.data;
      }
    }

    Bytes raw = ReadWholeFile(piece.source_path);
    Bytes uncomp = IsChnk(raw) ? DeChnk(raw) : std::move(raw);
    if (piece.kind == PieceKind::Skin) {
      if (IsWtSkin(uncomp)) {
        Bytes conv = ConvertSkinWtToWor(uncomp);
        if (!conv.empty()) uncomp = std::move(conv);
      }
    } else if (piece.kind == PieceKind::Tex) {
      if (IsPcTex(uncomp)) {
        Bytes conv = ConvertTexPcToX360(uncomp, piece.tex_max_sz);
        if (!conv.empty()) uncomp = std::move(conv);
      }
    }
    auto [blob, nb, fs] = EncodeStoredChnk(uncomp);
    (void)nb;
    (void)fs;
    if (piece.size > 0 && blob.size() != piece.size) {
      VCAS_LOG("[VirtualCAS] AVISO tamano distinto idx=" << idx << " file=" << piece.source_path.filename().string()
                << " blob=" << blob.size() << " expect=" << piece.size << " -> ajustando");
      blob.resize(piece.size, 0);
    }
    const bool trace = std::getenv("RE_VCAS_TRACE") != nullptr;
    if (trace) {
      VCAS_LOG("[VirtualCAS] stream load idx=" << idx << " file=" << piece.source_path.filename().string()
               << " kind=" << static_cast<int>(piece.kind) << " raw=" << raw.size()
               << " uncomp=" << uncomp.size() << " blob=" << blob.size() << " expect=" << piece.size);
    }
    auto data = std::make_shared<Bytes>(std::move(blob));

    std::lock_guard lock(mu_);
    auto it = map_.find(idx);
    if (it != map_.end()) {
      lru_.splice(lru_.begin(), lru_, it->second.lru_it);
      return it->second.data;
    }
    if (lru_.size() >= kMaxCachedPieces) {
      const size_t evict_idx = lru_.back();
      lru_.pop_back();
      map_.erase(evict_idx);
    }
    lru_.push_front(idx);
    map_.emplace(idx, Entry{data, lru_.begin()});
    return data;
  }

 private:
  Bytes ReadWholeFile(const std::filesystem::path& p) {
    std::ifstream f(p, std::ios::binary | std::ios::ate);
    if (!f) return {};
    const auto sz = static_cast<size_t>(f.tellg());
    f.seekg(0);
    Bytes out(sz);
    if (sz > 0) f.read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(sz));
    return out;
  }

  struct Entry {
    std::shared_ptr<const Bytes> data;
    std::list<size_t>::iterator lru_it;
  };
  std::mutex mu_;
  std::list<size_t> lru_;
  std::unordered_map<size_t, Entry> map_;
};

class VirtualCasPabFile final : public rex::filesystem::File {
 public:
  VirtualCasPabFile(uint32_t access, rex::filesystem::Entry* entry,
                    std::filesystem::path base_pab_path, size_t base_size,
                    std::shared_ptr<const std::vector<VirtualPiece>> pieces,
                    std::shared_ptr<PieceStreamCache> cache,
                    std::shared_ptr<const Bytes> ram_extra,
                    size_t extra_size)
      : File(access, entry),
        base_stream_(base_pab_path, std::ios::binary),
        base_size_(base_size),
        pieces_(std::move(pieces)),
        cache_(std::move(cache)),
        ram_extra_(std::move(ram_extra)),
        extra_size_(extra_size) {}

  void Destroy() override { delete this; }

  rex::X_STATUS ReadSync(std::span<uint8_t> buffer, size_t byte_offset, size_t* out_bytes_read) override {
    const size_t total = base_size_ + extra_size_;
    if (byte_offset >= total) {
      if (out_bytes_read) *out_bytes_read = 0;
      return X_STATUS_END_OF_FILE;
    }
    size_t remaining = std::min(buffer.size(), total - byte_offset);
    size_t written = 0;

    if (byte_offset < base_size_) {
      const size_t from_base = std::min(remaining, base_size_ - byte_offset);
      std::lock_guard lock(stream_mutex_);
      if (base_stream_) {
        base_stream_.clear();
        base_stream_.seekg(static_cast<std::streamoff>(byte_offset));
        base_stream_.read(reinterpret_cast<char*>(buffer.data()), static_cast<std::streamsize>(from_base));
        const auto got = static_cast<size_t>(base_stream_.gcount());
        written += got;
        remaining -= got;
        byte_offset += got;
      }
    }
    if (ram_extra_ && !ram_extra_->empty() && byte_offset >= base_size_) {
      const size_t extra_off = byte_offset - base_size_;
      const size_t from_extra = std::min(remaining, ram_extra_->size() - extra_off);
      if (from_extra > 0) {
        std::memcpy(buffer.data() + written, ram_extra_->data() + extra_off, from_extra);
        written += from_extra;
      }
      if (out_bytes_read) *out_bytes_read = written;
      return X_STATUS_SUCCESS;
    }
    const size_t req_off = byte_offset;
    while (remaining > 0 && byte_offset >= base_size_) {
      const size_t extra_off = byte_offset - base_size_;
      auto it = std::upper_bound(
          pieces_->begin(), pieces_->end(), extra_off,
          [](size_t off, const VirtualPiece& p) { return off < p.offset + p.size; });
      if (it == pieces_->end() || extra_off < it->offset) break;
      const size_t idx = static_cast<size_t>(it - pieces_->begin());
      const auto blob = cache_->GetOrLoad(idx, *it);
      const size_t in_piece = extra_off - it->offset;
      if (in_piece >= blob->size()) {
        VCAS_LOG("[VirtualCAS] AVISO in_piece=" << in_piece << " >= blob=" << blob->size());
        break;
      }
      const size_t take = std::min(remaining, blob->size() - in_piece);
      std::memcpy(buffer.data() + written, blob->data() + in_piece, take);
      written += take;
      remaining -= take;
      byte_offset += take;
    }
    if (req_off >= base_size_) {
      static std::atomic<int> log_cnt{0};
      if (log_cnt.fetch_add(1) < 20) {
        VCAS_LOG("[VirtualCAS] ReadSync extra off=" << req_off << " req=" << buffer.size() << " written=" << written);
      }
    }
    if (out_bytes_read) *out_bytes_read = written;
    return X_STATUS_SUCCESS;
  }

  rex::X_STATUS WriteSync(std::span<const uint8_t>, size_t, size_t*) override {
    return X_STATUS_ACCESS_DENIED;
  }

 private:
  std::mutex stream_mutex_;
  std::ifstream base_stream_;
  size_t base_size_;
  std::shared_ptr<const std::vector<VirtualPiece>> pieces_;
  std::shared_ptr<PieceStreamCache> cache_;
  std::shared_ptr<const Bytes> ram_extra_;
  size_t extra_size_;
};

class VirtualPakEntry final : public rex::filesystem::Entry {
 public:
  VirtualPakEntry(rex::filesystem::Device* dev, rex::filesystem::Entry* parent, std::string_view path, Bytes data)
      : Entry(dev, parent, path), data_(std::move(data)) {
    size_ = data_.size();
    allocation_size_ = data_.size();
    attributes_ = rex::filesystem::kFileAttributeReadOnly;
  }
  rex::X_STATUS Open(uint32_t desired_access, rex::filesystem::File** out_file) override {
    *out_file = new MemoryFile(desired_access, this, &data_);
    return X_STATUS_SUCCESS;
  }

 private:
  Bytes data_;
};

class VirtualPabEntry final : public rex::filesystem::Entry {
 public:
  VirtualPabEntry(rex::filesystem::Device* dev, rex::filesystem::Entry* parent, std::string_view path,
                  std::filesystem::path base_pab, size_t base_size,
                  std::vector<VirtualPiece> pieces, size_t extra_size, bool ram_mode)
      : Entry(dev, parent, path),
        base_pab_(std::move(base_pab)),
        base_size_(base_size),
        pieces_(std::make_shared<std::vector<VirtualPiece>>(std::move(pieces))),
        cache_(std::make_shared<PieceStreamCache>()),
        extra_size_(extra_size) {
    if (ram_mode) {
      auto ram = std::make_shared<Bytes>();
      ram->reserve(extra_size_);
      for (size_t i = 0; i < pieces_->size(); ++i) {
        const auto blob = cache_->GetOrLoad(i, (*pieces_)[i]);
        ram->insert(ram->end(), blob->begin(), blob->end());
      }
      ram_extra_ = std::move(ram);
    }
    size_ = base_size_ + extra_size_;
    allocation_size_ = size_;
    attributes_ = rex::filesystem::kFileAttributeReadOnly;
  }
  rex::X_STATUS Open(uint32_t desired_access, rex::filesystem::File** out_file) override {
    *out_file = new VirtualCasPabFile(desired_access, this, base_pab_, base_size_, pieces_, cache_, ram_extra_, extra_size_);
    return X_STATUS_SUCCESS;
  }

 private:
  std::filesystem::path base_pab_;
  size_t base_size_;
  std::shared_ptr<const std::vector<VirtualPiece>> pieces_;
  std::shared_ptr<PieceStreamCache> cache_;
  std::shared_ptr<const Bytes> ram_extra_;
  size_t extra_size_;
};

std::string TrimDisplayName(const std::string& raw) {
  const auto pos = raw.rfind(" (mods/characters)");
  return pos != std::string::npos ? raw.substr(0, pos) : raw;
}

bool ReadIniFemale(const std::filesystem::path& dir) {
  if (dir.empty()) return false;
  const auto ini = dir / "character.ini";
  std::ifstream f(ini);
  if (!f) return false;
  std::string line;
  while (std::getline(f, line)) {
    const std::string low = LowerAscii(line);
    if (low.find("gender") != std::string::npos || low.find("female") != std::string::npos ||
        low.find("skeleton") != std::string::npos) {
      if (low.find("female") != std::string::npos || low.find("woman") != std::string::npos) return true;
    }
  }
  return false;
}

struct CharMetaRecord {
  uint64_t skin_stamp = 0;  // size ^ (mtime << 1)
  uint64_t tex_stamp = 0;
  uint64_t ske_stamp = 0;
  uint64_t ske2_stamp = 0;
  uint32_t skin_uncomp_sz = 0;
  uint32_t tex_uncomp_sz = 0;
  uint32_t ske_uncomp_sz = 0;
  uint32_t ske2_uncomp_sz = 0;
  uint32_t tex_max_sz = 1024;
  uint8_t valid = 0;
};

uint64_t FileStamp(const std::filesystem::path& p) {
  if (p.empty()) return 0;
  std::error_code ec;
  const auto sz = std::filesystem::file_size(p, ec);
  if (ec) return 0;
  const auto mt = std::filesystem::last_write_time(p, ec).time_since_epoch().count();
  return static_cast<uint64_t>(sz) ^ (static_cast<uint64_t>(mt) * 0x9e3779b97f4a7c15ULL);
}

std::unordered_map<std::string, CharMetaRecord> LoadCharMetaIndex(const std::filesystem::path& meta_path) {
  std::unordered_map<std::string, CharMetaRecord> out;
  std::ifstream f(meta_path, std::ios::binary);
  if (!f) return out;
  char magic[4]{};
  f.read(magic, 4);
  if (std::memcmp(magic, "CMT3", 4) != 0) return out;
  uint32_t count = 0;
  f.read(reinterpret_cast<char*>(&count), sizeof(count));
  for (uint32_t i = 0; i < count && f; ++i) {
    uint16_t len = 0;
    f.read(reinterpret_cast<char*>(&len), sizeof(len));
    if (!f || len == 0 || len > 512) break;
    std::string cid(len, '\0');
    f.read(cid.data(), len);
    CharMetaRecord rec{};
    f.read(reinterpret_cast<char*>(&rec), sizeof(rec));
    if (f) out.emplace(std::move(cid), rec);
  }
  return out;
}

void SaveCharMetaIndex(const std::filesystem::path& meta_path,
                       const std::unordered_map<std::string, CharMetaRecord>& idx) {
  std::ofstream f(meta_path, std::ios::binary | std::ios::trunc);
  if (!f) return;
  f.write("CMT3", 4);
  const uint32_t count = static_cast<uint32_t>(idx.size());
  f.write(reinterpret_cast<const char*>(&count), sizeof(count));
  for (const auto& [cid, rec] : idx) {
    if (cid.size() > 512) continue;
    const uint16_t len = static_cast<uint16_t>(cid.size());
    f.write(reinterpret_cast<const char*>(&len), sizeof(len));
    f.write(cid.data(), len);
    f.write(reinterpret_cast<const char*>(&rec), sizeof(rec));
  }
}

bool CheckWorSkinHeader(const Bytes& skin_uncomp) {
  if (!IsWorSkin(skin_uncomp)) return false;
  const uint32_t mat_sz = Get32(skin_uncomp.data() + 0x84);
  const size_t sc_off = ((0x80 + mat_sz) + 0x7F) & ~size_t(0x7F);
  if (sc_off + 0x84 <= skin_uncomp.size()) {
    const uint32_t off_mesh = Get32(skin_uncomp.data() + sc_off + 0x80);
    if (sc_off + off_mesh + 0x18 <= skin_uncomp.size() &&
        Get32(skin_uncomp.data() + sc_off + off_mesh + 0x14) == 0xFFFFFFFFu) {
      return false;
    }
  }
  return true;
}

// Valida y mide los tamanos convertidos en memoria SIN guardar copias de .skin/.tex en disco.
CharMetaRecord InspectCharInMemory(const std::filesystem::path& skin_p,
                                   const std::filesystem::path& tex_p,
                                   const std::filesystem::path& ske_p,
                                   const std::filesystem::path& ske2_p = {}) {
  CharMetaRecord rec{};
  rec.skin_stamp = FileStamp(skin_p);
  rec.tex_stamp = FileStamp(tex_p);
  rec.ske_stamp = FileStamp(ske_p);
  rec.ske2_stamp = FileStamp(ske2_p);
  if (skin_p.empty()) return rec;

  Bytes skin_raw = ReadWholeFile(skin_p);
  Bytes skin_uncomp = IsChnk(skin_raw) ? DeChnk(skin_raw) : std::move(skin_raw);
  const bool is_wt = IsWtSkin(skin_uncomp);
  if (is_wt) {
    Bytes conv = ConvertSkinWtToWor(skin_uncomp);
    if (conv.empty()) return rec;
    skin_uncomp = std::move(conv);
  }
  if (!CheckWorSkinHeader(skin_uncomp)) return rec;
  rec.skin_uncomp_sz = static_cast<uint32_t>(skin_uncomp.size());

  if (!tex_p.empty()) {
    Bytes tex_raw = ReadWholeFile(tex_p);
    Bytes tex_uncomp = IsChnk(tex_raw) ? DeChnk(tex_raw) : std::move(tex_raw);
    if (IsPcTex(tex_uncomp)) {
      bool fit = false;
      for (uint32_t max_sz : {1024u, 512u, 256u}) {
        Bytes conv = ConvertTexPcToX360(tex_uncomp, max_sz);
        if (conv.empty()) break;
        if (rec.skin_uncomp_sz + conv.size() <= 5400000 || max_sz == 256u) {
          rec.tex_uncomp_sz = static_cast<uint32_t>(conv.size());
          rec.tex_max_sz = max_sz;
          fit = (rec.skin_uncomp_sz + rec.tex_uncomp_sz <= 5400000);
          break;
        }
      }
      if (!fit) return rec;
    } else {
      rec.tex_uncomp_sz = static_cast<uint32_t>(tex_uncomp.size());
      if (rec.skin_uncomp_sz + rec.tex_uncomp_sz > 5400000) return rec;
    }
  }
  if (!ske_p.empty()) {
    Bytes ske_raw = ReadWholeFile(ske_p);
    Bytes ske_uncomp = IsChnk(ske_raw) ? DeChnk(ske_raw) : std::move(ske_raw);
    rec.ske_uncomp_sz = static_cast<uint32_t>(ske_uncomp.size());
  }
  if (!ske2_p.empty()) {
    Bytes ske2_raw = ReadWholeFile(ske2_p);
    Bytes ske2_uncomp = IsChnk(ske2_raw) ? DeChnk(ske2_raw) : std::move(ske2_raw);
    rec.ske2_uncomp_sz = static_cast<uint32_t>(ske2_uncomp.size());
  }
  rec.valid = is_wt ? 3 : 1;
  return rec;
}

}  // namespace

std::vector<VirtualCasCharacter> ScanVirtualCasCharacters(const std::filesystem::path& mods_dir) {
  std::vector<VirtualCasCharacter> out;
  std::error_code ec;
  PreloadAllMods(mods_dir);
  const auto& chars = GetPreloadedMods().characters;
  const auto meta_path = mods_dir / ".char_meta_cache.bin";
  auto meta_idx = LoadCharMetaIndex(meta_path);
  bool meta_dirty = false;
  std::set<std::string> done;

  const auto char_cache_dir = mods_dir / "_cache" / "characters";
  for (const auto& c : chars) {
    const std::string cid = c.id.rfind("GH_Talent_", 0) == 0 ? c.id.substr(10) : c.id;
    if (cid.empty() || !done.insert(cid).second) continue;
    const auto c_skin = char_cache_dir / (cid + ".skin.xen");
    const auto c_tex = char_cache_dir / (cid + ".tex.xen");
    const auto c_ske = char_cache_dir / (cid + ".ske.xen");
    const auto c_ske2 = char_cache_dir / (cid + "_drummer.ske.xen");
    const auto skin_p = std::filesystem::exists(c_skin, ec) ? c_skin : FindIniMeshFile(c.dir, ".skin.xen");
    const auto tex_p = std::filesystem::exists(c_tex, ec) ? c_tex : FindIniMeshFile(c.dir, ".tex.xen");
    const auto ske_p = std::filesystem::exists(c_ske, ec) ? c_ske : FindSkeFile(c.dir, false);
    auto ske2_p = std::filesystem::exists(c_ske2, ec) ? c_ske2 : FindSkeFile(c.dir, true);
    if (ske2_p.empty()) ske2_p = ske_p;
    if (skin_p.empty()) continue;

    const uint64_t s_st = FileStamp(skin_p);
    const uint64_t t_st = FileStamp(tex_p);
    const uint64_t k_st = FileStamp(ske_p);
    const uint64_t k2_st = FileStamp(ske2_p);
    CharMetaRecord rec{};
    auto it = meta_idx.find(cid);
    if (it != meta_idx.end() && it->second.skin_stamp == s_st &&
        it->second.tex_stamp == t_st && it->second.ske_stamp == k_st &&
        it->second.ske2_stamp == k2_st) {
      rec = it->second;
    } else {
      rec = InspectCharInMemory(skin_p, tex_p, ske_p, ske2_p);
      meta_idx[cid] = rec;
      meta_dirty = true;
    }
    if (!rec.valid) continue;
    out.push_back({cid, TrimDisplayName(c.label), ReadIniFemale(c.dir), !ske_p.empty(), false});
  }
  if (meta_dirty) SaveCharMetaIndex(meta_path, meta_idx);
  return out;
}

VirtualCasEntries BuildVirtualCasEntries(rex::filesystem::Device* device,
                                         const std::filesystem::path& assets_dir,
                                         const std::filesystem::path& mods_dir,
                                         rex::filesystem::Entry* parent) {
  VirtualCasEntries out;
  const auto arch = assets_dir / "data" / "pak" / "archive";
  const auto base_pak_path = arch / "cas_pieces.pak.xen";
  const auto base_pab_path = arch / "cas_pieces.pab.xen";
  std::error_code ec;
  if (!std::filesystem::exists(base_pak_path, ec) || !std::filesystem::exists(base_pab_path, ec)) {
    return out;
  }
  // Prueba A/B: con este archivo el juego lee el cas_pieces de los mods (archivo real) en vez del virtual.
  if (std::filesystem::exists(mods_dir / "_cache" / "virtual_cas" / "desactivado", ec)) {
    VCAS_LOG("[VirtualCAS] desactivado (mods/_cache/virtual_cas/desactivado): se usa cas_pieces de los mods");
    return out;
  }

  Bytes base_pak = ReadWholeFile(base_pak_path);
  const size_t base_pab_size = static_cast<size_t>(std::filesystem::file_size(base_pab_path, ec));
  if (base_pak.size() < 32) return out;

  // Locate .last row
  size_t last_off = 0;
  for (size_t off = 0; off + 32 <= base_pak.size(); off += 32) {
    if (Get32(base_pak.data() + off) == kCasLastType) {
      last_off = off;
      break;
    }
  }
  if (last_off == 0) return out;

  Bytes rows_buf(base_pak.begin(), base_pak.begin() + static_cast<std::ptrdiff_t>(last_off));
  Bytes last_row(base_pak.begin() + static_cast<std::ptrdiff_t>(last_off),
                 base_pak.begin() + static_cast<std::ptrdiff_t>(last_off + 32));
  std::vector<VirtualPiece> pieces;
  size_t extra_size = 0;

  PreloadAllMods(mods_dir);
  const auto& chars = GetPreloadedMods().characters;
  const auto meta_path = mods_dir / ".char_meta_cache.bin";
  auto meta_idx = LoadCharMetaIndex(meta_path);
  bool meta_dirty = false;
  std::string reg_q_text;
  {
    const auto reg_q = mods_dir / "_importados" / "qb" / "re_importados.q";
    if (std::filesystem::exists(reg_q, ec)) {
      const Bytes qb_bytes = ReadWholeFile(reg_q);
      reg_q_text.assign(reinterpret_cast<const char*>(qb_bytes.data()), qb_bytes.size());
    }
  }
  const uint32_t type_skin = QbKey(".skin");
  const uint32_t type_tex = QbKey(".tex");
  const uint32_t type_ske = QbKey(".ske");
  const auto char_cache_dir = mods_dir / "_cache" / "characters";

  size_t max_pak_bytes = kSafeMaxPakBytes;
  if (const char* mp = std::getenv("RE_VCAS_MAX_PAK")) {
    const size_t v = static_cast<size_t>(std::strtoull(mp, nullptr, 10));
    if (v >= 0x10000) max_pak_bytes = v;
  }

  auto append_stream_piece = [&](uint32_t type_key, const std::string& mesh_rel, const char* ext,
                                 const std::filesystem::path& src_path, PieceKind kind,
                                 size_t uncomp_size, uint32_t tex_max_sz) {
    if (src_path.empty() || uncomp_size == 0) return false;
    if (rows_buf.size() + 64 > max_pak_bytes) return false;
    auto [blob_sz, num_blocks, first_span] = CalcStoredChnkMetrics(uncomp_size);
    const size_t piece_off = base_pab_size + extra_size;

    pieces.push_back({extra_size, blob_sz, src_path, kind, tex_max_sz});
    extra_size += blob_sz;

    Bytes row(32, 0);
    Put32(row.data() + 0, type_key);
    Put32(row.data() + 4, static_cast<uint32_t>(piece_off));
    Put32(row.data() + 8, static_cast<uint32_t>(blob_sz));
    Put32(row.data() + 12, static_cast<uint32_t>(uncomp_size));
    Put32(row.data() + 16, QbKey(mesh_rel + ext));
    Put32(row.data() + 20, num_blocks);
    Put32(row.data() + 24, first_span);
    Put32(row.data() + 28, kCasFlag);
    rows_buf.insert(rows_buf.end(), row.begin(), row.end());
    return true;
  };

  size_t added_chars = 0;
  std::set<std::string> done;
  const bool only_native = (std::getenv("RE_VCAS_ONLY_NATIVE") != nullptr &&
                            std::string(std::getenv("RE_VCAS_ONLY_NATIVE")) == "1");
  // 1 = anadido, 0 = saltado, -1 = indice lleno (parar)
  auto add_char = [&](const std::string& cid, const std::filesystem::path& dir, const std::string& label) -> int {
    if (rows_buf.size() + 128 > max_pak_bytes) {
      VCAS_LOG("[VirtualCAS] AVISO: indice lleno, no se anade " << cid << " ni los siguientes");
      return -1;
    }
    const std::string mesh_rel = "models\\re_imp\\" + cid + "\\body";
    const auto c_skin = char_cache_dir / (cid + ".skin.xen");
    const auto c_tex = char_cache_dir / (cid + ".tex.xen");
    const auto c_ske = char_cache_dir / (cid + ".ske.xen");
    const auto c_ske2 = char_cache_dir / (cid + "_drummer.ske.xen");

    const auto skin_p = std::filesystem::exists(c_skin, ec) ? c_skin
                        : (!dir.empty() ? FindIniMeshFile(dir, ".skin.xen") : std::filesystem::path{});
    if (skin_p.empty() || !std::filesystem::exists(skin_p, ec)) {
      VCAS_LOG("[VirtualCAS]   SKIP (sin malla) " << cid);
      return 0;
    }
    const auto tex_p = std::filesystem::exists(c_tex, ec) ? c_tex
                       : (!dir.empty() ? FindIniMeshFile(dir, ".tex.xen") : std::filesystem::path{});
    const auto ske_p = std::filesystem::exists(c_ske, ec) ? c_ske
                       : (!dir.empty() ? FindSkeFile(dir, false) : std::filesystem::path{});
    auto ske2_p = std::filesystem::exists(c_ske2, ec) ? c_ske2
                  : (!dir.empty() ? FindSkeFile(dir, true) : std::filesystem::path{});
    if (ske2_p.empty()) ske2_p = ske_p;

    const uint64_t s_st = FileStamp(skin_p);
    const uint64_t t_st = (!tex_p.empty() && std::filesystem::exists(tex_p, ec)) ? FileStamp(tex_p) : 0;
    const uint64_t k_st = (!ske_p.empty() && std::filesystem::exists(ske_p, ec)) ? FileStamp(ske_p) : 0;
    const uint64_t k2_st = (!ske2_p.empty() && std::filesystem::exists(ske2_p, ec)) ? FileStamp(ske2_p) : 0;
    CharMetaRecord rec{};
    auto it = meta_idx.find(cid);
    if (it != meta_idx.end() && it->second.skin_stamp == s_st &&
        it->second.tex_stamp == t_st && it->second.ske_stamp == k_st &&
        it->second.ske2_stamp == k2_st) {
      rec = it->second;
    } else {
      rec = InspectCharInMemory(skin_p,
                                (!tex_p.empty() && std::filesystem::exists(tex_p, ec)) ? tex_p : std::filesystem::path{},
                                (!ske_p.empty() && std::filesystem::exists(ske_p, ec)) ? ske_p : std::filesystem::path{},
                                (!ske2_p.empty() && std::filesystem::exists(ske2_p, ec)) ? ske2_p : std::filesystem::path{});
      meta_idx[cid] = rec;
      meta_dirty = true;
    }
    if (!rec.valid || (only_native && (rec.valid & 2) != 0)) {
      VCAS_LOG("[VirtualCAS]   SKIP (" << (only_native && (rec.valid & 2) ? "solo-nativo" : "invalido o >5.4MB")
                << ") " << cid << " <- " << skin_p.filename().string());
      return 0;
    }
    if (!append_stream_piece(type_skin, mesh_rel, ".skin", skin_p, PieceKind::Skin, rec.skin_uncomp_sz, 1024)) {
      return -1;
    }
    if (rec.tex_uncomp_sz > 0 && !tex_p.empty() && std::filesystem::exists(tex_p, ec)) {
      append_stream_piece(type_tex, mesh_rel, ".tex", tex_p, PieceKind::Tex, rec.tex_uncomp_sz, rec.tex_max_sz);
    }
    if (rec.ske_uncomp_sz > 0 && !ske_p.empty() && std::filesystem::exists(ske_p, ec)) {
      append_stream_piece(type_ske, "skeletons\\re_imp\\" + cid, ".ske", ske_p, PieceKind::Ske, rec.ske_uncomp_sz, 1024);
    }
    if (rec.ske2_uncomp_sz > 0 && !ske2_p.empty() && std::filesystem::exists(ske2_p, ec)) {
      append_stream_piece(type_ske, "skeletons\\re_imp\\" + cid + "_drummer", ".ske", ske2_p, PieceKind::Ske, rec.ske2_uncomp_sz, 1024);
    }
    VCAS_LOG("[VirtualCAS]   OK (streaming) re_" << cid
              << " key=0x" << std::hex << QbKey(mesh_rel + ".skin") << std::dec
              << " skin=" << rec.skin_uncomp_sz << "B tex=" << rec.tex_uncomp_sz
              << "B <- " << label);
    ++added_chars;
    done.insert(cid);
    return 1;
  };

  // 1) Prioridad: personajes ya registrados en re_importados.q (para no dejar perfiles sin malla/esqueleto)
  if (!reg_q_text.empty()) {
    for (const auto& c : chars) {
      const std::string cid = c.id.rfind("GH_Talent_", 0) == 0 ? c.id.substr(10) : c.id;
      if (reg_q_text.find("GH_Talent_" + cid + " ") == std::string::npos) continue;
      if (done.count(cid)) continue;
      if (add_char(cid, c.dir, c.dir.filename().string()) < 0) break;
    }
    for (size_t p = reg_q_text.find("GH_Talent_"); p != std::string::npos; p = reg_q_text.find("GH_Talent_", p + 1)) {
      size_t e = p + 10;
      while (e < reg_q_text.size() && (std::isalnum(static_cast<unsigned char>(reg_q_text[e])) || reg_q_text[e] == '_')) ++e;
      const std::string cid = reg_q_text.substr(p + 10, e - p - 10);
      if (cid.empty() || done.count(cid)) continue;
      done.insert(cid);
      if (add_char(cid, {}, "_cache/characters") < 0) break;
    }
  }
  // 2) Resto de personajes nuevos en mods/characters (convertidos en RAM sin duplicar en disco)
  for (const auto& c : chars) {
    const std::string cid = c.id.rfind("GH_Talent_", 0) == 0 ? c.id.substr(10) : c.id;
    if (done.count(cid)) continue;
    if (add_char(cid, c.dir, c.dir.filename().string()) < 0) break;
  }

  if (meta_dirty) SaveCharMetaIndex(meta_path, meta_idx);

  Put32(last_row.data() + 4, static_cast<uint32_t>(base_pab_size + extra_size));
  rows_buf.insert(rows_buf.end(), last_row.begin(), last_row.end());
  if (rows_buf.size() < base_pak.size()) {
    rows_buf.resize(base_pak.size(), 0);
  } else {
    const size_t aligned = (rows_buf.size() + 0xFFF) & ~size_t(0xFFF);
    rows_buf.resize(aligned, 0);
  }

  const char* mode_env = std::getenv("RE_VCAS_MODE");
  const bool ram_mode = (mode_env != nullptr && std::string(mode_env) == "ram");
  VCAS_LOG("[VirtualCAS] cas_pieces " << (ram_mode ? "RAM" : "streaming")
            << " (sin duplicar en disco): " << added_chars
            << " personajes (pak=" << rows_buf.size() << " B, lru=" << PieceStreamCache::kMaxCachedPieces << ")");

  out.pak_entry = std::make_unique<VirtualPakEntry>(device, parent, "data\\pak\\archive\\cas_pieces.pak.xen", std::move(rows_buf));
  out.pab_entry = std::make_unique<VirtualPabEntry>(device, parent, "data\\pak\\archive\\cas_pieces.pab.xen", base_pab_path, base_pab_size, std::move(pieces), extra_size, ram_mode);
  return out;
}

}  // namespace re_wor::mods
