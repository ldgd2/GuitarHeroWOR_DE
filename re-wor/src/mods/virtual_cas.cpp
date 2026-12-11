#include "mods/virtual_cas.hpp"

#include <algorithm>
#include <cctype>
#include <cstring>
#include <fstream>
#include <iostream>
#include <atomic>
#include <mutex>
#include <set>
#include <tuple>
#include <vector>

#include <rex/filesystem/entry.h>
#include <rex/filesystem/file.h>

#include <sstream>

#include <rex/logging.h>

#include "mods/mod_preloader.hpp"
#include "mods/qb_data.hpp"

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
// tiene hueco para ~112 filas; se deja crecer el indice (cada personaje usa 2-4 filas).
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

class VirtualCasPabFile final : public rex::filesystem::File {
 public:
  VirtualCasPabFile(uint32_t access, rex::filesystem::Entry* entry,
                    std::filesystem::path base_pab_path, size_t base_size, const Bytes* extra_data)
      : File(access, entry),
        base_stream_(base_pab_path, std::ios::binary),
        base_size_(base_size),
        extra_data_(extra_data) {}

  void Destroy() override { delete this; }

  rex::X_STATUS ReadSync(std::span<uint8_t> buffer, size_t byte_offset, size_t* out_bytes_read) override {
    const size_t total = base_size_ + extra_data_->size();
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
    if (remaining > 0 && byte_offset >= base_size_) {
      const size_t extra_off = byte_offset - base_size_;
      const size_t from_extra = std::min(remaining, extra_data_->size() - extra_off);
      if (from_extra > 0) {
        std::memcpy(buffer.data() + written, extra_data_->data() + extra_off, from_extra);
        written += from_extra;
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
  const Bytes* extra_data_;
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
                  std::filesystem::path base_pab, size_t base_size, Bytes extra_data)
      : Entry(dev, parent, path),
        base_pab_(std::move(base_pab)),
        base_size_(base_size),
        extra_data_(std::move(extra_data)) {
    size_ = base_size_ + extra_data_.size();
    allocation_size_ = size_;
    attributes_ = rex::filesystem::kFileAttributeReadOnly;
  }
  rex::X_STATUS Open(uint32_t desired_access, rex::filesystem::File** out_file) override {
    *out_file = new VirtualCasPabFile(desired_access, this, base_pab_, base_size_, &extra_data_);
    return X_STATUS_SUCCESS;
  }

 private:
  std::filesystem::path base_pab_;
  size_t base_size_;
  Bytes extra_data_;
};

}  // namespace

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
  Bytes extra_pab;

  PreloadAllMods(mods_dir);
  const auto& chars = GetPreloadedMods().characters;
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

  auto append_piece = [&](uint32_t type_key, const std::string& mesh_rel, const char* ext, const Bytes& raw) {
    if (raw.empty()) return false;
    if (rows_buf.size() + 64 > kSafeMaxPakBytes) return false;
    const Bytes uncomp = IsChnk(raw) ? DeChnk(raw) : raw;
    auto [payload, num_blocks, first_span] = EncodeStoredChnk(uncomp);
    const size_t piece_off = base_pab_size + extra_pab.size();

    extra_pab.insert(extra_pab.end(), payload.begin(), payload.end());

    Bytes row(32, 0);
    Put32(row.data() + 0, type_key);
    Put32(row.data() + 4, static_cast<uint32_t>(piece_off));
    Put32(row.data() + 8, static_cast<uint32_t>(payload.size()));
    Put32(row.data() + 12, static_cast<uint32_t>(uncomp.size()));
    Put32(row.data() + 16, QbKey(mesh_rel + ext));
    Put32(row.data() + 20, num_blocks);
    Put32(row.data() + 24, first_span);
    Put32(row.data() + 28, kCasFlag);
    rows_buf.insert(rows_buf.end(), row.begin(), row.end());
    return true;
  };

  size_t added_chars = 0;
  std::set<std::string> done;
  // 1 = anadido, 0 = saltado, -1 = indice lleno (parar)
  auto add_char = [&](const std::string& cid, const std::filesystem::path& dir, const std::string& label) -> int {
    if (rows_buf.size() + 128 > kSafeMaxPakBytes) {
      VCAS_LOG("[VirtualCAS] AVISO: indice lleno, no se anade " << cid << " ni los siguientes");
      return -1;
    }
    const std::string mesh_rel = "models\\re_imp\\" + cid + "\\body";
    const auto cached_skin = char_cache_dir / (cid + ".skin.xen");
    const auto cached_tex = char_cache_dir / (cid + ".tex.xen");
    const bool have_cache = std::filesystem::exists(cached_skin, ec);
    const auto skin_p = have_cache ? cached_skin
                        : (dir.empty() ? std::filesystem::path() : FindIniMeshFile(dir, ".skin.xen"));
    if (skin_p.empty()) {
      VCAS_LOG("[VirtualCAS]   SKIP (sin malla) " << cid);
      return 0;
    }
    const auto tex_p = std::filesystem::exists(cached_tex, ec) ? cached_tex
                       : (dir.empty() ? std::filesystem::path() : FindIniMeshFile(dir, ".tex.xen"));

    const Bytes skin_raw = ReadWholeFile(skin_p);
    const Bytes skin_uncomp = IsChnk(skin_raw) ? DeChnk(skin_raw) : skin_raw;
    if (skin_uncomp.size() < 0x180 || skin_uncomp[0x80] != 0x04 || skin_uncomp[0x81] != 0x10) {
      VCAS_LOG("[VirtualCAS]   SKIP (formato no-WoR) " << cid << " <- " << skin_p.filename().string());
      return 0;  // requiere formato WoR (no wt sin convertir)
    }
    // Detectar sMesh de GH5/Band Hero incompatible (sMesh+0x14 == 0xFFFFFFFF) antes de cargar
    const uint32_t mat_sz = Get32(skin_uncomp.data() + 0x84);
    const size_t sc_off = ((0x80 + mat_sz) + 0x7F) & ~size_t(0x7F);
    if (sc_off + 0x84 <= skin_uncomp.size()) {
      const uint32_t off_mesh = Get32(skin_uncomp.data() + sc_off + 0x80);
      if (sc_off + off_mesh + 0x18 <= skin_uncomp.size() &&
          Get32(skin_uncomp.data() + sc_off + off_mesh + 0x14) == 0xFFFFFFFFu) {
        VCAS_LOG("[VirtualCAS]   SKIP (sMesh GH5 sin convertir) " << cid);
        return 0;  // sMesh de GH5 aun requiere conversor gh5_to_wor
      }
    }
    Bytes tex_raw;
    size_t tex_uncomp_sz = 0;
    if (!tex_p.empty()) {
      tex_raw = ReadWholeFile(tex_p);
      const Bytes tex_uncomp = IsChnk(tex_raw) ? DeChnk(tex_raw) : tex_raw;
      tex_uncomp_sz = tex_uncomp.size();
      if (skin_uncomp.size() + tex_uncomp.size() > 5400000) {
        VCAS_LOG("[VirtualCAS]   SKIP (>5.4MB) " << cid << " skin=" << skin_uncomp.size()
                  << "B tex=" << tex_uncomp_sz << "B");
        return 0;  // supera la cache de 6 MB del motor
      }
    }
    if (!append_piece(type_skin, mesh_rel, ".skin", skin_uncomp)) return -1;
    if (!tex_raw.empty()) {
      append_piece(type_tex, mesh_rel, ".tex", tex_raw);
    }
    const auto cached_ske = char_cache_dir / (cid + ".ske.xen");
    const auto cached_ske2 = char_cache_dir / (cid + "_drummer.ske.xen");
    if (std::filesystem::exists(cached_ske, ec)) {
      append_piece(type_ske, "skeletons\\re_imp\\" + cid, ".ske", ReadWholeFile(cached_ske));
    }
    if (std::filesystem::exists(cached_ske2, ec)) {
      append_piece(type_ske, "skeletons\\re_imp\\" + cid + "_drummer", ".ske", ReadWholeFile(cached_ske2));
    }
    VCAS_LOG("[VirtualCAS]   OK re_" << cid
              << " key=0x" << std::hex << QbKey(mesh_rel + ".skin") << std::dec
              << " skin=" << skin_uncomp.size() << "B tex=" << tex_uncomp_sz
              << "B <- " << label);
    ++added_chars;
    done.insert(cid);
    return 1;
  };

  // 1) personajes de mods/characters (solo los registrados en re_importados.q)
  for (const auto& c : chars) {
    const std::string cid = c.id.rfind("GH_Talent_", 0) == 0 ? c.id.substr(10) : c.id;
    if (!reg_q_text.empty() && reg_q_text.find("GH_Talent_" + cid + " ") == std::string::npos) continue;
    if (done.count(cid)) continue;
    if (add_char(cid, c.dir, c.dir.filename().string()) < 0) break;
  }
  // 2) registrados que no vienen de mods/characters (talentos de assets/data/models/talent, etc.): el conversor
  // deja sus piezas ya convertidas en mods/_cache/characters. Sin esto quedaban registrados sin malla y el juego se
  // cerraba al mostrarlos.
  for (size_t p = reg_q_text.find("GH_Talent_"); p != std::string::npos; p = reg_q_text.find("GH_Talent_", p + 1)) {
    size_t e = p + 10;
    while (e < reg_q_text.size() && (std::isalnum(static_cast<unsigned char>(reg_q_text[e])) || reg_q_text[e] == '_')) ++e;
    const std::string cid = reg_q_text.substr(p + 10, e - p - 10);
    if (cid.empty() || done.count(cid)) continue;
    done.insert(cid);  // aunque se salte, no repetirlo
    if (add_char(cid, {}, "_cache/characters") < 0) break;
  }

  Put32(last_row.data() + 4, static_cast<uint32_t>(base_pab_size + extra_pab.size()));
  rows_buf.insert(rows_buf.end(), last_row.begin(), last_row.end());
  if (rows_buf.size() < base_pak.size()) {
    rows_buf.resize(base_pak.size(), 0);
  } else {
    const size_t aligned = (rows_buf.size() + 0xFFF) & ~size_t(0xFFF);
    rows_buf.resize(aligned, 0);
  }

  VCAS_LOG("[VirtualCAS] cas_pieces virtual en RAM: " << added_chars
            << " personajes (pak="
            << rows_buf.size() << " B)");

  out.pak_entry = std::make_unique<VirtualPakEntry>(device, parent, "data\\pak\\archive\\cas_pieces.pak.xen", std::move(rows_buf));
  out.pab_entry = std::make_unique<VirtualPabEntry>(device, parent, "data\\pak\\archive\\cas_pieces.pab.xen", base_pab_path, base_pab_size, std::move(extra_pab));
  return out;
}

}  // namespace re_wor::mods
