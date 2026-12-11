#include "mods/mod_preloader.hpp"

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <fstream>
#include <mutex>
#include <unordered_map>

#include "mods/song_packages.hpp"

namespace re_wor::mods {
namespace {

std::mutex g_preload_mutex;
PreloadCatalog g_catalog;

constexpr uint32_t kCacheMagic = 0x43574D52;  // "RMWC"
constexpr uint32_t kCacheVersion = 2;

uint64_t Fnv1aUpdate(uint64_t h, const void* data, size_t len) {
  const auto* p = static_cast<const uint8_t*>(data);
  for (size_t i = 0; i < len; ++i) {
    h ^= p[i];
    h *= 1099511628211ULL;
  }
  return h;
}

uint64_t Fnv1aStr(uint64_t h, std::string_view s) {
  const uint64_t len = s.size();
  h = Fnv1aUpdate(h, &len, sizeof(len));
  return Fnv1aUpdate(h, s.data(), s.size());
}

uint64_t Fnv1aU64(uint64_t h, uint64_t v) {
  return Fnv1aUpdate(h, &v, sizeof(v));
}

std::string LowerAscii(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(),
                 [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
  return s;
}

std::string MakeSlug(std::string_view src) {
  std::string slug;
  for (unsigned char c : src) {
    if (std::isalnum(c)) {
      slug.push_back(static_cast<char>(std::tolower(c)));
    } else if (slug.empty() || slug.back() != '_') {
      slug.push_back('_');
    }
  }
  while (!slug.empty() && slug.back() == '_') slug.pop_back();
  return slug;
}

std::pair<std::string, std::string> ReadIniNames(const std::filesystem::path& ini_path) {
  std::ifstream ifs(ini_path);
  std::string line, section, mod_name, item_name;
  while (std::getline(ifs, line)) {
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ' || line.back() == '\t')) line.pop_back();
    if (line.empty() || line[0] == ';' || line[0] == '#') continue;
    if (line.front() == '[' && line.back() == ']') {
      section = LowerAscii(line.substr(1, line.size() - 2));
      continue;
    }
    const auto eq = line.find('=');
    if (eq == std::string::npos) continue;
    const std::string key = LowerAscii(line.substr(0, eq));
    const std::string val = line.substr(eq + 1);
    if (key == "name" || key == "title") {
      if (section == "modinfo" && mod_name.empty()) mod_name = val;
      if ((section == "characterinfo" || section == "venueinfo") && item_name.empty()) item_name = val;
    }
  }
  return {mod_name, item_name};
}

// Hash rapido solo con metadatos (nombre + fecha + tamano) sin abrir archivos.
uint64_t StampDirMetadata(const std::filesystem::path& dir) {
  namespace fs = std::filesystem;
  std::error_code ec;
  uint64_t h = 14695981039346656037ULL;
  h = Fnv1aStr(h, dir.filename().string());
  auto wt = fs::last_write_time(dir, ec);
  if (!ec) {
    h = Fnv1aU64(h, static_cast<uint64_t>(wt.time_since_epoch().count()));
  }
  std::vector<std::pair<std::string, uint64_t>> items;
  for (const auto& entry : fs::directory_iterator(dir, ec)) {
    const std::string fname = LowerAscii(entry.path().filename().string());
    uint64_t eh = Fnv1aStr(14695981039346656037ULL, fname);
    auto ewt = entry.last_write_time(ec);
    if (!ec) eh = Fnv1aU64(eh, static_cast<uint64_t>(ewt.time_since_epoch().count()));
    if (entry.is_regular_file(ec)) {
      eh = Fnv1aU64(eh, static_cast<uint64_t>(entry.file_size(ec)));
    }
    items.emplace_back(fname, eh);
  }
  std::sort(items.begin(), items.end());
  for (const auto& [_, eh] : items) h = Fnv1aU64(h, eh);
  return h;
}

struct DirEntryStamp {
  std::filesystem::path dir;
  std::filesystem::path ini_or_toml;
  uint64_t hash = 0;
};

std::vector<DirEntryStamp> CollectIniFolders(const std::filesystem::path& root, const char* ini_name) {
  namespace fs = std::filesystem;
  std::vector<DirEntryStamp> out;
  std::error_code ec;
  if (!fs::exists(root, ec)) return out;
  for (const auto& entry : fs::recursive_directory_iterator(root, ec)) {
    if (!entry.is_regular_file(ec)) continue;
    if (LowerAscii(entry.path().filename().string()) != ini_name) continue;
    DirEntryStamp st;
    st.dir = entry.path().parent_path();
    st.ini_or_toml = entry.path();
    uint64_t h = StampDirMetadata(st.dir);
    auto wt = entry.last_write_time(ec);
    if (!ec) h = Fnv1aU64(h, static_cast<uint64_t>(wt.time_since_epoch().count()));
    h = Fnv1aU64(h, static_cast<uint64_t>(entry.file_size(ec)));
    st.hash = h;
    out.push_back(std::move(st));
  }
  std::sort(out.begin(), out.end(), [](const DirEntryStamp& a, const DirEntryStamp& b) {
    return a.dir.string() < b.dir.string();
  });
  return out;
}

std::vector<DirEntryStamp> CollectUiFolders(const std::filesystem::path& ui_dir) {
  namespace fs = std::filesystem;
  std::vector<DirEntryStamp> out;
  std::error_code ec;
  if (!fs::exists(ui_dir, ec)) return out;
  for (const auto& entry : fs::directory_iterator(ui_dir, ec)) {
    if (!entry.is_directory(ec)) continue;
    const std::string name = entry.path().filename().string();
    if (name.empty() || name.front() == '_') continue;
    const fs::path toml = entry.path() / "mod.toml";
    if (!fs::exists(toml, ec)) continue;
    DirEntryStamp st;
    st.dir = entry.path();
    st.ini_or_toml = toml;
    st.hash = StampDirMetadata(st.dir);
    out.push_back(std::move(st));
  }
  std::sort(out.begin(), out.end(), [](const DirEntryStamp& a, const DirEntryStamp& b) {
    return a.dir.string() < b.dir.string();
  });
  return out;
}

uint64_t ComputeSongsRootHash(const std::filesystem::path& songs_dir) {
  namespace fs = std::filesystem;
  std::error_code ec;
  uint64_t h = 14695981039346656037ULL;
  if (!fs::exists(songs_dir, ec)) return h;
  std::vector<std::pair<std::string, uint64_t>> items;
  for (const auto& game_ent : fs::directory_iterator(songs_dir, ec)) {
    if (!game_ent.is_directory(ec)) continue;
    for (const auto& song_ent : fs::directory_iterator(game_ent.path(), ec)) {
      if (!song_ent.is_directory(ec)) continue;
      items.emplace_back(song_ent.path().string(), StampDirMetadata(song_ent.path()));
    }
  }
  std::sort(items.begin(), items.end());
  for (const auto& [p, sh] : items) {
    h = Fnv1aStr(h, p);
    h = Fnv1aU64(h, sh);
  }
  return h;
}

// Serializacion binaria simple para el cache de mods.
void WriteU32(std::ostream& os, uint32_t v) { os.write(reinterpret_cast<const char*>(&v), sizeof(v)); }
void WriteU64(std::ostream& os, uint64_t v) { os.write(reinterpret_cast<const char*>(&v), sizeof(v)); }
void WriteI32(std::ostream& os, int32_t v) { os.write(reinterpret_cast<const char*>(&v), sizeof(v)); }
void WriteStr(std::ostream& os, const std::string& s) {
  WriteU32(os, static_cast<uint32_t>(s.size()));
  if (!s.empty()) os.write(s.data(), static_cast<std::streamsize>(s.size()));
}

bool ReadU32(std::istream& is, uint32_t& v) { return bool(is.read(reinterpret_cast<char*>(&v), sizeof(v))); }
bool ReadU64(std::istream& is, uint64_t& v) { return bool(is.read(reinterpret_cast<char*>(&v), sizeof(v))); }
bool ReadI32(std::istream& is, int32_t& v) { return bool(is.read(reinterpret_cast<char*>(&v), sizeof(v))); }
bool ReadStr(std::istream& is, std::string& s) {
  uint32_t len = 0;
  if (!ReadU32(is, len) || len > 16 * 1024 * 1024) return false;
  s.resize(len);
  if (len > 0 && !is.read(s.data(), static_cast<std::streamsize>(len))) return false;
  return true;
}

struct ModCacheData {
  uint64_t global_hash = 0;
  uint64_t songs_hash = 0;
  std::vector<std::pair<uint64_t, PreloadedVenue>> venues;
  std::vector<std::pair<uint64_t, PreloadedCharacter>> characters;
  std::vector<std::pair<uint64_t, PreloadedUiTheme>> ui_themes;
  std::vector<SongPackage> songs;
};

bool LoadCache(const std::filesystem::path& cache_path, ModCacheData& out) {
  std::ifstream ifs(cache_path, std::ios::binary);
  if (!ifs) return false;
  uint32_t magic = 0, ver = 0;
  if (!ReadU32(ifs, magic) || !ReadU32(ifs, ver) || magic != kCacheMagic || ver != kCacheVersion) return false;
  if (!ReadU64(ifs, out.global_hash) || !ReadU64(ifs, out.songs_hash)) return false;

  uint32_t vc = 0, cc = 0, uc = 0, sc = 0;
  if (!ReadU32(ifs, vc)) return false;
  out.venues.resize(vc);
  for (auto& [h, v] : out.venues) {
    std::string dir;
    if (!ReadU64(ifs, h) || !ReadStr(ifs, v.id) || !ReadStr(ifs, v.title) || !ReadStr(ifs, dir)) return false;
    v.dir = dir;
  }

  if (!ReadU32(ifs, cc)) return false;
  out.characters.resize(cc);
  for (auto& [h, c] : out.characters) {
    std::string dir;
    if (!ReadU64(ifs, h) || !ReadStr(ifs, c.id) || !ReadStr(ifs, c.label) || !ReadStr(ifs, dir)) return false;
    c.dir = dir;
  }

  if (!ReadU32(ifs, uc)) return false;
  out.ui_themes.resize(uc);
  for (auto& [h, u] : out.ui_themes) {
    std::string dir;
    if (!ReadU64(ifs, h) || !ReadStr(ifs, u.id) || !ReadStr(ifs, u.title) || !ReadStr(ifs, dir)) return false;
    u.dir = dir;
  }

  if (!ReadU32(ifs, sc)) return false;
  out.songs.resize(sc);
  for (auto& s : out.songs) {
    std::string dir, obj, shd;
    int32_t yr = 0, dur = 0;
    if (!ReadStr(ifs, s.id) || !ReadStr(ifs, s.title) || !ReadStr(ifs, s.artist) ||
        !ReadStr(ifs, s.game) || !ReadStr(ifs, s.genre) || !ReadStr(ifs, s.singer) ||
        !ReadI32(ifs, yr) || !ReadI32(ifs, dur) || !ReadStr(ifs, dir) ||
        !ReadStr(ifs, obj) || !ReadStr(ifs, shd)) {
      return false;
    }
    s.year = yr;
    s.duration = dur;
    s.dir = dir;
    s.objects = obj;
    s.shader = shd;

    uint32_t dc = 0, fc = 0, mc = 0, ec_cnt = 0;
    if (!ReadU32(ifs, ec_cnt)) return false;
    s.errors.resize(ec_cnt);
    for (auto& err : s.errors) {
      if (!ReadStr(ifs, err)) return false;
    }
    if (!ReadU32(ifs, dc)) return false;
    for (uint32_t i = 0; i < dc; ++i) {
      std::string k;
      int32_t val = 0;
      if (!ReadStr(ifs, k) || !ReadI32(ifs, val)) return false;
      s.difficulty[k] = val;
    }
    if (!ReadU32(ifs, fc)) return false;
    s.files.resize(fc);
    for (auto& [rel, p] : s.files) {
      std::string ps;
      if (!ReadStr(ifs, rel) || !ReadStr(ifs, ps)) return false;
      p = ps;
    }
    if (!ReadU32(ifs, mc)) return false;
    s.models.resize(mc);
    for (auto& [t, m] : s.models) {
      std::string ts, ms;
      if (!ReadStr(ifs, ts) || !ReadStr(ifs, ms)) return false;
      t = ts;
      m = ms;
    }
  }
  return true;
}

void SaveCache(const std::filesystem::path& cache_path, const ModCacheData& data) {
  std::ofstream ofs(cache_path, std::ios::binary | std::ios::trunc);
  if (!ofs) return;
  WriteU32(ofs, kCacheMagic);
  WriteU32(ofs, kCacheVersion);
  WriteU64(ofs, data.global_hash);
  WriteU64(ofs, data.songs_hash);

  WriteU32(ofs, static_cast<uint32_t>(data.venues.size()));
  for (const auto& [h, v] : data.venues) {
    WriteU64(ofs, h);
    WriteStr(ofs, v.id);
    WriteStr(ofs, v.title);
    WriteStr(ofs, v.dir.string());
  }

  WriteU32(ofs, static_cast<uint32_t>(data.characters.size()));
  for (const auto& [h, c] : data.characters) {
    WriteU64(ofs, h);
    WriteStr(ofs, c.id);
    WriteStr(ofs, c.label);
    WriteStr(ofs, c.dir.string());
  }

  WriteU32(ofs, static_cast<uint32_t>(data.ui_themes.size()));
  for (const auto& [h, u] : data.ui_themes) {
    WriteU64(ofs, h);
    WriteStr(ofs, u.id);
    WriteStr(ofs, u.title);
    WriteStr(ofs, u.dir.string());
  }

  WriteU32(ofs, static_cast<uint32_t>(data.songs.size()));
  for (const auto& s : data.songs) {
    WriteStr(ofs, s.id);
    WriteStr(ofs, s.title);
    WriteStr(ofs, s.artist);
    WriteStr(ofs, s.game);
    WriteStr(ofs, s.genre);
    WriteStr(ofs, s.singer);
    WriteI32(ofs, s.year);
    WriteI32(ofs, s.duration);
    WriteStr(ofs, s.dir.string());
    WriteStr(ofs, s.objects.string());
    WriteStr(ofs, s.shader.string());
    WriteU32(ofs, static_cast<uint32_t>(s.errors.size()));
    for (const auto& err : s.errors) WriteStr(ofs, err);
    WriteU32(ofs, static_cast<uint32_t>(s.difficulty.size()));
    for (const auto& [k, val] : s.difficulty) {
      WriteStr(ofs, k);
      WriteI32(ofs, val);
    }
    WriteU32(ofs, static_cast<uint32_t>(s.files.size()));
    for (const auto& [rel, p] : s.files) {
      WriteStr(ofs, rel);
      WriteStr(ofs, p.string());
    }
    WriteU32(ofs, static_cast<uint32_t>(s.models.size()));
    for (const auto& [t, m] : s.models) {
      WriteStr(ofs, t.string());
      WriteStr(ofs, m.string());
    }
  }
}

}  // namespace

void PreloadAllMods(const std::filesystem::path& mods_dir) {
  std::lock_guard lock(g_preload_mutex);
  if (g_catalog.loaded) return;
  g_catalog.loaded = true;

  namespace fs = std::filesystem;
  const fs::path cache_path = mods_dir / ".mod_cache.bin";

  // 1. Huella rapida de metadatos (sin leer .ini ni .toml)
  const uint64_t songs_hash = ComputeSongsRootHash(mods_dir / "songs");
  const auto venue_stamps = CollectIniFolders(mods_dir / "venues", "venue.ini");
  const auto char_stamps = CollectIniFolders(mods_dir / "characters", "character.ini");
  const auto ui_stamps = CollectUiFolders(mods_dir / "ui");

  uint64_t global_hash = songs_hash;
  for (const auto& s : venue_stamps) global_hash = Fnv1aU64(Fnv1aStr(global_hash, s.dir.string()), s.hash);
  for (const auto& s : char_stamps) global_hash = Fnv1aU64(Fnv1aStr(global_hash, s.dir.string()), s.hash);
  for (const auto& s : ui_stamps) global_hash = Fnv1aU64(Fnv1aStr(global_hash, s.dir.string()), s.hash);

  ModCacheData cached;
  const bool have_cache = LoadCache(cache_path, cached);

  // 2. Si el hash global coincide, no buscamos nada: cargamos directo del cache.
  if (have_cache && cached.global_hash == global_hash) {
    g_catalog.venues.reserve(cached.venues.size());
    for (auto& [_, v] : cached.venues) g_catalog.venues.push_back(std::move(v));
    g_catalog.characters.reserve(cached.characters.size());
    for (auto& [_, c] : cached.characters) g_catalog.characters.push_back(std::move(c));
    g_catalog.ui_themes.reserve(cached.ui_themes.size());
    for (auto& [_, u] : cached.ui_themes) g_catalog.ui_themes.push_back(std::move(u));
    g_catalog.song_count = cached.songs.size();
    SetLoadedSongs(std::move(cached.songs));
    return;
  }

  // 3. Cambio algo: conservamos lo que no cambio y solo parseamos lo nuevo o modificado.
  ModCacheData next_cache;
  next_cache.global_hash = global_hash;
  next_cache.songs_hash = songs_hash;

  // 3a. Songs
  if (have_cache && cached.songs_hash == songs_hash) {
    next_cache.songs = std::move(cached.songs);
  } else {
    next_cache.songs = ScanSongs({mods_dir});
  }
  g_catalog.song_count = next_cache.songs.size();
  SetLoadedSongs(next_cache.songs);

  // 3b. Venues (incremental)
  std::unordered_map<std::string, std::pair<uint64_t, PreloadedVenue>> prev_venues;
  for (auto& [h, v] : cached.venues) prev_venues.emplace(v.dir.string(), std::make_pair(h, std::move(v)));
  for (const auto& st : venue_stamps) {
    auto it = prev_venues.find(st.dir.string());
    if (it != prev_venues.end() && it->second.first == st.hash) {
      g_catalog.venues.push_back(it->second.second);
      next_cache.venues.emplace_back(st.hash, it->second.second);
      continue;
    }
    auto [mod_name, venue_name] = ReadIniNames(st.ini_or_toml);
    const std::string title = !venue_name.empty() ? venue_name : (!mod_name.empty() ? mod_name : st.dir.filename().string());
    const std::string slug = MakeSlug(title);
    if (slug.empty()) continue;
    PreloadedVenue v{slug, title, st.dir};
    g_catalog.venues.push_back(v);
    next_cache.venues.emplace_back(st.hash, std::move(v));
  }

  // 3c. Characters (incremental)
  std::unordered_map<std::string, std::pair<uint64_t, PreloadedCharacter>> prev_chars;
  for (auto& [h, c] : cached.characters) prev_chars.emplace(c.dir.string(), std::make_pair(h, std::move(c)));
  for (const auto& st : char_stamps) {
    PreloadedCharacter ch;
    auto it = prev_chars.find(st.dir.string());
    if (it != prev_chars.end() && it->second.first == st.hash) {
      ch = it->second.second;
    } else {
      auto [mod_name, char_name] = ReadIniNames(st.ini_or_toml);
      const std::string display = !char_name.empty() ? char_name : (!mod_name.empty() ? mod_name : st.dir.filename().string());
      const std::string slug = MakeSlug(!mod_name.empty() ? mod_name : display);
      if (slug.empty()) continue;
      ch = {"GH_Talent_" + slug, display + " (mods/characters)", st.dir};
    }
    const bool exists = std::any_of(g_catalog.characters.begin(), g_catalog.characters.end(),
                                    [&](const PreloadedCharacter& c) { return c.id == ch.id; });
    if (!exists) {
      g_catalog.characters.push_back(ch);
      next_cache.characters.emplace_back(st.hash, std::move(ch));
    }
  }

  // 3d. UI Themes (incremental)
  std::unordered_map<std::string, std::pair<uint64_t, PreloadedUiTheme>> prev_ui;
  for (auto& [h, u] : cached.ui_themes) prev_ui.emplace(u.dir.string(), std::make_pair(h, std::move(u)));
  for (const auto& st : ui_stamps) {
    auto it = prev_ui.find(st.dir.string());
    if (it != prev_ui.end() && it->second.first == st.hash) {
      g_catalog.ui_themes.push_back(it->second.second);
      next_cache.ui_themes.emplace_back(st.hash, it->second.second);
      continue;
    }
    const std::string name = st.dir.filename().string();
    PreloadedUiTheme u{LowerAscii(name), name, st.dir};
    g_catalog.ui_themes.push_back(u);
    next_cache.ui_themes.emplace_back(st.hash, std::move(u));
  }

  SaveCache(cache_path, next_cache);
}

const PreloadCatalog& GetPreloadedMods() {
  return g_catalog;
}

}  // namespace re_wor::mods
