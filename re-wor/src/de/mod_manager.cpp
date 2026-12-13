#include "de/mod_manager.hpp"

#include <rex/filesystem.h>
#include <rex/filesystem/devices/host_path_device.h>
#include <rex/filesystem/devices/host_path_entry.h>
#include <rex/filesystem/entry.h>
#include <rex/system/xio.h>
#include <rex/ui/image_decode.h>

#include <algorithm>
#include <array>
#include <cctype>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iterator>
#include <vector>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>

#include <toml++/toml.hpp>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"
#include "de/de_config.hpp"
#include "mods/song_packages.hpp"
#include "mods/virtual_cas.hpp"

namespace re_wor::de {

namespace {

constexpr size_t kMaxRecentOpens = 400;

// Carpetas de mods/ que NO son mods individuales (las usa el cargador antiguo o filtros categoricos).
const std::set<std::string> kReservedFolders = {"data", "baked", "raw", "song", "songs", "character", "characters",
                                                "venue", "venues", "_templates", "_cache", "shaders"};

std::string ToLower(std::string s) {
  std::transform(s.begin(), s.end(), s.begin(),
                 [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
  return s;
}

// Acceso legal a Entry::children_ (miembro protegido) mediante puntero a miembro.
struct EntryChildrenAccess : rex::filesystem::Entry {
  static std::vector<std::unique_ptr<rex::filesystem::Entry>>& Of(rex::filesystem::Entry* e) {
    return e->*(&EntryChildrenAccess::children_);
  }
};

std::string GuestKey(const std::filesystem::path& rel) {
  std::string s = rel.generic_string();
  std::replace(s.begin(), s.end(), '/', '\\');
  return s;
}


uint32_t QbKey(const std::string& text) {
  uint32_t crc = 0xFFFFFFFFu;
  for (unsigned char c : text) {
    unsigned char ch = static_cast<unsigned char>(std::tolower(c == '/' ? '\\' : c));
    crc ^= ch;
    for (int k = 0; k < 8; ++k) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
  }
  return crc;  // QBKey de Neversoft = ~crc32 estandar = crc sin la inversion final
}

uint32_t Be32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
void PutBe32(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v >> 24); p[1] = uint8_t(v >> 16); p[2] = uint8_t(v >> 8); p[3] = uint8_t(v);
}

// Datos de un archivo CHNK para la tabla compress.toc: tamano descomprimido,
// numero de bloques y tamano del primer bloque. false si no es CHNK.
bool ScanChnk(const std::filesystem::path& host, uint32_t* dec_total, uint32_t* chunks,
              uint32_t* first_size, uint32_t* file_size) {
  std::ifstream f(host, std::ios::binary | std::ios::ate);
  if (!f) return false;
  const auto size = static_cast<uint64_t>(f.tellg());
  *file_size = static_cast<uint32_t>(size);
  uint64_t off = 0;
  *dec_total = 0;
  *chunks = 0;
  *first_size = 0;
  uint8_t h[32];
  while (off + 32 <= size) {
    f.seekg(static_cast<std::streamoff>(off));
    f.read(reinterpret_cast<char*>(h), 32);
    if (!f || std::memcmp(h, "CHNK", 4) != 0) break;
    const uint32_t comp = Be32(h + 8), next = Be32(h + 12), dec = Be32(h + 20);
    *dec_total += dec;
    if (*chunks == 0) *first_size = (next == 0xFFFFFFFFu || next == 0) ? ((0x80 + comp + 0x7FF) & ~0x7FFu) : next;
    ++*chunks;
    if (next == 0xFFFFFFFFu || next == 0) break;
    off += next;
  }
  return *chunks > 0;
}
}  // namespace

bool ModInfo::Uses(const std::string& rel) const {
  if (ui_parts.empty()) return true;
  // lo elegido al arrancar: cambiarlo en el menu no toca la sesion en marcha
  static const VisualConfig boot = [] {
    std::lock_guard lock(Mutex());
    return Get().visual;
  }();
  const std::string id = path.filename().string();
  auto has = [&](const char* part) { return std::find(ui_parts.begin(), ui_parts.end(), part) != ui_parts.end(); };
  const bool menus = has("menus") && boot.menus == id, hud = has("hud") && boot.hud == id,
             setlist = has("setlist") && boot.setlist == id;
  std::string key = ToLower(rel);
  std::replace(key.begin(), key.end(), '\\', '/');
  auto it = ui_files.find(key);
  const std::string part = it == ui_files.end() ? "menus" : it->second;
  return part == "comun" ? menus || hud || setlist : part == "hud" ? hud : part == "setlist" ? setlist : menus;
}

ModManager& ModManager::Instance() {
  static ModManager instance;
  return instance;
}

void ModManager::Initialize(const std::filesystem::path& mods_root) {
  root_ = mods_root;
  std::error_code ec;
  std::filesystem::create_directories(root_, ec);
  std::unique_lock lock(mutex_);
  RescanLocked();
}

void ModManager::Rescan() {
  std::unique_lock lock(mutex_);
  RescanLocked();
}

void ModManager::RescanLocked() {
  std::vector<ModInfo> found;
  std::error_code ec;
  // Mods en mods/<Mod>/ y tambien en carpetas de categoria: mods/<categoria>/<Mod>/ (p. ej. mods/ui/MiTema),
  // cuando la carpeta de primer nivel no es un mod (sin mod.toml ni data/). El id es "categoria/Mod".
  std::vector<std::pair<std::filesystem::path, std::string>> candidates;
  for (auto it = std::filesystem::directory_iterator(root_, ec);
       !ec && it != std::filesystem::directory_iterator(); it.increment(ec)) {
    if (!it->is_directory(ec)) continue;
    std::string folder = it->path().filename().string();
    if (folder.empty() || kReservedFolders.count(ToLower(folder))) continue;
    std::error_code ec2;
    if (!std::filesystem::exists(it->path() / "mod.toml", ec2) &&
        !std::filesystem::is_directory(it->path() / "data", ec2)) {
      for (auto sub = std::filesystem::directory_iterator(it->path(), ec2);
           !ec2 && sub != std::filesystem::directory_iterator(); sub.increment(ec2)) {
        if (!sub->is_directory(ec2)) continue;
        std::string name = sub->path().filename().string();
        if (name.empty() || name[0] == '_' || !std::filesystem::exists(sub->path() / "mod.toml", ec2)) continue;
        candidates.emplace_back(sub->path(), folder + "/" + name);
      }
      continue;
    }
    candidates.emplace_back(it->path(), folder);
  }

  for (const auto& [mod_path, folder] : candidates) {
    ModInfo info;
    info.folder = folder;
    info.name = folder;
    info.path = mod_path;

    auto manifest = mod_path / "mod.toml";
    if (std::filesystem::exists(manifest, ec)) {
      try {
        auto tbl = toml::parse_file(manifest.string());
        info.has_manifest = true;
        info.name = tbl["name"].value_or(folder);
        info.author = tbl["author"].value_or(std::string());
        info.version = tbl["version"].value_or(std::string());
        info.description = tbl["description"].value_or(std::string());
        info.type = ToLower(tbl["type"].value_or(std::string("other")));
        info.exclusive = ToLower(tbl["exclusivo"].value_or(std::string()));
        if (auto ui = tbl["interfaz"].as_table()) {
          info.ui_name = (*ui)["nombre"].value_or(info.name);
          auto list = [&](const char* key) {
            std::vector<std::string> out;
            if (auto arr = (*ui)[key].as_array())
              for (auto& v : *arr)
                if (auto s = v.value<std::string>()) out.push_back(ToLower(*s));
            return out;
          };
          info.ui_parts = list("partes");
          for (const char* part : {"comun", "hud", "setlist"})
            for (auto& f : list(part)) info.ui_files[f] = part;
        }
      } catch (const toml::parse_error& e) {
        info.description = std::string("mod.toml invalido: ") + std::string(e.description());
      }
    }

    auto data_dir = mod_path / "data";
    if (!std::filesystem::is_directory(data_dir, ec)) {
      // Sin carpeta data/ no hay nada que cargar; se lista igualmente para avisar.
      if (!info.has_manifest) continue;
    } else {
      for (auto f = std::filesystem::recursive_directory_iterator(data_dir, ec);
           !ec && f != std::filesystem::recursive_directory_iterator(); f.increment(ec)) {
        if (f->is_regular_file(ec)) {
          info.file_count++;
          info.total_bytes += f->file_size(ec);
        }
      }
    }
    found.push_back(std::move(info));
  }

  // Orden y estado guardados en re_wor_de.toml; los mods nuevos van al final activados.
  std::vector<ModEntryConfig> saved;
  {
    std::lock_guard cfg_lock(Mutex());
    saved = Get().mods;
  }
  std::vector<Slot> ordered;
  for (const auto& s : saved) {
    auto it = std::find_if(found.begin(), found.end(),
                           [&](const ModInfo& m) { return m.folder == s.folder; });
    if (it == found.end()) continue;
    it->enabled = s.enabled;
    ordered.push_back(Slot{std::move(*it), nullptr});
    found.erase(it);
  }
  std::sort(found.begin(), found.end(),
            [](const ModInfo& a, const ModInfo& b) { return a.folder < b.folder; });
  for (auto& m : found) ordered.push_back(Slot{std::move(m), nullptr});
  // Grupos exclusivos: se queda activo el primero; uno recien instalado va al final y no le quita el sitio.
  std::unordered_set<std::string> taken;
  for (auto& s : ordered) {
    if (s.info.enabled && !s.info.exclusive.empty() && !taken.insert(s.info.exclusive).second) s.info.enabled = false;
  }

  // Conservar contadores de la sesion.
  for (auto& slot : ordered) {
    for (auto& old : slots_) {
      if (old.info.folder == slot.info.folder) {
        slot.info.hits = old.info.hits;
        slot.info.overrides = old.info.overrides;
        slot.info.added = old.info.added;
        slot.device = old.device;
      }
    }
  }
  slots_ = std::move(ordered);
  TRACE("[ModManager] " << slots_.size() << " mod(s) encontrados en " << root_.string());
}

std::vector<ModInfo> ModManager::List() {
  std::shared_lock lock(mutex_);
  std::vector<ModInfo> out;
  out.reserve(slots_.size());
  for (auto& s : slots_) out.push_back(s.info);
  return out;
}

void ModManager::SetEnabled(const std::string& folder, bool enabled) {
  std::unique_lock lock(mutex_);
  for (auto& s : slots_) {
    if (s.info.folder != folder) continue;
    s.info.enabled = enabled;
    if (!enabled || s.info.exclusive.empty()) break;
    for (auto& other : slots_) {
      if (&other != &s && other.info.exclusive == s.info.exclusive) other.info.enabled = false;
    }
    break;
  }
}

void ModManager::Move(const std::string& folder, int delta) {
  std::unique_lock lock(mutex_);
  for (size_t i = 0; i < slots_.size(); i++) {
    if (slots_[i].info.folder != folder) continue;
    long j = static_cast<long>(i) + delta;
    if (j < 0 || j >= static_cast<long>(slots_.size())) return;
    std::swap(slots_[i], slots_[static_cast<size_t>(j)]);
    return;
  }
}

void ModManager::Persist() {
  {
    std::shared_lock lock(mutex_);
    std::lock_guard cfg_lock(Mutex());
    auto& mods = Get().mods;
    mods.clear();
    for (auto& s : slots_) mods.push_back(ModEntryConfig{s.info.folder, s.info.enabled});
  }
  Save();
}

bool ModManager::CreateTemplate(const std::string& folder, const std::string& type,
                                std::string* error) {
  if (folder.empty() || folder.find_first_of("\\/:*?\"<>|") != std::string::npos ||
      kReservedFolders.count(ToLower(folder))) {
    if (error) *error = "Nombre de carpeta invalido";
    return false;
  }
  auto dir = root_ / folder;
  std::error_code ec;
  if (std::filesystem::exists(dir, ec)) {
    if (error) *error = "Ya existe una carpeta con ese nombre";
    return false;
  }

  std::vector<std::string> subdirs;
  std::string hint;
  if (type == "music" || type == "song") {
    subdirs = {"data/music", "data/songs"};
    hint =
        "# Reemplazo de cancion: copia aqui los archivos con el MISMO nombre que el original.\n"
        "#   data/music/<cancion>_1.fsb.xen ... _3.fsb.xen, <cancion>_preview.fsb.xen (audio)\n"
        "#   data/songs/<Cancion>_song.pak.xen (chart/notas)\n"
        "# Puedes generarlos con herramientas de la comunidad (Onyx, GHWT:DE toolkit).\n";
  } else if (type == "skin" || type == "highway" || type == "character" || type == "ui") {
    subdirs = {"data/pak", "data/zones", "data/ui_images"};
    hint =
        "# Skin: reemplaza los .pak.xen / .img.xen originales manteniendo nombre y ruta.\n"
        "#   data/pak/...        (paks globales: highways, gemas, HUD)\n"
        "#   data/zones/...      (escenarios)\n"
        "#   data/ui_images/...  (pantallas de carga, menus)\n";
  } else {
    subdirs = {"data"};
    hint = "# Coloca los archivos con la misma ruta relativa que dentro de assets/.\n";
  }
  for (auto& s : subdirs) std::filesystem::create_directories(dir / s, ec);

  std::ofstream manifest(dir / "mod.toml");
  if (!manifest.is_open()) {
    if (error) *error = "No se pudo crear mod.toml";
    return false;
  }
  manifest << "# Mod para Guitar Hero: Warriors of Rock - Definitive Edition (re-wor)\n"
           << hint << "#\n"
           << "# IMPORTANTE: si el archivo original esta en assets/data/compressed/ (o figura\n"
           << "# en compress.toc), el reemplazo debe estar comprimido igual (formato CHNK).\n\n"
           << "name = \"" << folder << "\"\n"
           << "author = \"\"\n"
           << "version = \"1.0\"\n"
           << "type = \"" << type << "\"\n"
           << "description = \"\"\n";
  manifest.close();

  std::unique_lock lock(mutex_);
  RescanLocked();
  return true;
}

namespace {
// La partida guarda un registro por cancion de la lista: antes de cambiarla se copia. Sin los DLC (00000002), que
// ocupan gigas y no cambian.
void BackupSave(size_t added) {
  namespace fs = std::filesystem;
  const fs::path user = re_wor::core::get_user_directory();
  std::error_code ec;
  if (!fs::is_directory(user, ec)) return;
  char stamp[32];
  const std::time_t now = std::time(nullptr);
  std::strftime(stamp, sizeof stamp, "%Y%m%d_%H%M%S", std::localtime(&now));
  const fs::path dst = user.parent_path() / "user_backups" / (std::string(stamp) + "_canciones");
  size_t n = 0;
  for (auto it = fs::recursive_directory_iterator(user, ec); !ec && it != fs::recursive_directory_iterator();
       it.increment(ec)) {
    if (it->path().filename() == "00000002") {
      it.disable_recursion_pending();
      continue;
    }
    if (!it->is_regular_file(ec)) continue;
    const fs::path out = dst / fs::relative(it->path(), user, ec);
    fs::create_directories(out.parent_path(), ec);
    if (!fs::copy_file(it->path(), out, ec)) throw std::runtime_error("no se pudo copiar la partida: " + ec.message());
    ++n;
  }
  TRACE("[Canciones] la lista cambia (" << added << " anadidas): copia de la partida (" << n << " archivos) en "
        << dst.string());
}
}  // namespace

std::vector<std::pair<std::string, std::filesystem::path>> ModManager::SongFiles(
    const std::function<std::filesystem::path(const std::string&)>& base) {
  std::vector<std::pair<std::string, std::filesystem::path>> out;
  auto songs = mods::ScanSongs({root_});
  if (songs.empty()) return out;
  const auto cache = root_ / "_cache" / "songs";
  for (auto& s : songs) {
    if (s.errors.empty()) {
      try {
        for (auto& [guest, host] : s.files)
          if (guest.ends_with(".pak.xen")) host = mods::BuildSongPak(s, cache);
      } catch (const std::exception& e) {
        s.errors.push_back(e.what());
      }
    }
    for (const auto& e : s.errors) TRACE("[Canciones] " << s.dir.string() << " no se carga: " << e);
  }
  try {
    std::map<std::string, std::filesystem::path> qb;
    for (const char* n : {"qb.pak.xen", "qb.pab.xen", "qs.pak.xen", "qs_f.pak.xen", "qs_g.pak.xen", "qs_i.pak.xen",
                          "qs_s.pak.xen"}) {
      std::error_code ec;
      if (const auto p = base(n); std::filesystem::exists(p, ec)) qb[n] = p;
    }
    if (!qb.count("qb.pak.xen") || !qb.count("qb.pab.xen")) throw std::runtime_error("faltan data/pak/qb.pak.xen y qb.pab.xen");
    const auto cas_chars = mods::ScanVirtualCasCharacters(root_);
    for (const auto& [n, p] : mods::RegisterSongs(songs, qb, cache, root_ / "songs" / "orden.txt", BackupSave,
                                                  [](const std::string& m) { TRACE("[Canciones] " << m); },
                                                  re_wor::core::get_executable_directory() / "icon",
                                                  [](const mods::Bytes& f, int& w, int& h) {
                                                    return rex::ui::DecodeImageRGBA(f.data(), f.size(), w, h);
                                                  },
                                                  cas_chars))
      out.emplace_back("data\\pak\\" + n, p);
  } catch (const std::exception& e) {
    TRACE("[Canciones] no se pudo registrar la lista: " << e.what());
  }
  for (const auto& s : songs) {
    if (!s.errors.empty()) continue;
    for (const auto& [guest, host] : s.files) out.emplace_back(GuestKey(guest), host);
  }
  TRACE("[Canciones] " << songs.size() << " carpeta(s) en mods/songs");
  mods::SetLoadedSongs(std::move(songs));
  return out;
}

size_t ModManager::ApplyOverrides(const ResolveBaseFn& resolve_base) {
  std::unique_lock lock(mutex_);
  injected_.clear();

  struct Source {
    size_t slot;  // indice en slots_ o SIZE_MAX para fuentes "legacy"
    std::string label;
    std::filesystem::path host;
  };
  // clave (minusculas) -> primera fuente (mayor prioridad gana)
  std::map<std::string, std::pair<std::string, Source>> files;

  auto add_tree = [&](size_t slot, const std::string& label, const std::filesystem::path& mod_root,
                      const std::filesystem::path& data_dir) {
    std::error_code ec;
    if (!std::filesystem::is_directory(data_dir, ec)) return;
    for (auto f = std::filesystem::recursive_directory_iterator(data_dir, ec);
         !ec && f != std::filesystem::recursive_directory_iterator(); f.increment(ec)) {
      if (!f->is_regular_file(ec)) continue;
      if (slot != SIZE_MAX &&
          !slots_[slot].info.Uses(std::filesystem::relative(f->path(), mod_root, ec).generic_string())) continue;
      std::string key = GuestKey(std::filesystem::relative(f->path(), mod_root, ec));
      std::string lower = ToLower(key);
      if (!files.count(lower)) files.emplace(lower, std::make_pair(key, Source{slot, label, f->path()}));
    }
  };

  for (size_t i = 0; i < slots_.size(); i++) {
    auto& info = slots_[i].info;
    info.overrides = 0;
    info.added = 0;
    if (!info.enabled) continue;
    add_tree(i, info.folder, info.path, info.path / "data");
  }
  // Compatibilidad: archivos sueltos en mods/data/... (menor prioridad).
  add_tree(SIZE_MAX, "mods/data (suelto)", root_, root_ / "data");
  // Compatibilidad GHWT:DE: assets/data/pak/mods/<nombre>.pak.xen -> data\pak\<nombre>.
  {
    std::error_code ec;
    auto pak_mods = re_wor::core::get_assets_directory() / "data" / "pak" / "mods";
    if (std::filesystem::exists(pak_mods, ec)) {
      std::string active_theme;
      {
        std::lock_guard cfg_lock(Mutex());
        active_theme = Get().game.ui_theme;
      }

      for (auto it = std::filesystem::recursive_directory_iterator(pak_mods, ec);
           !ec && it != std::filesystem::recursive_directory_iterator(); it.increment(ec)) {
        if (!it->is_regular_file(ec)) continue;

        // Si el archivo esta dentro de pak/mods/ui/..., solo se carga si coincide con el ui_theme activo
        auto rel = std::filesystem::relative(it->path(), pak_mods, ec);
        std::string rel_str = rel.generic_string();
        if (rel_str.rfind("ui/", 0) == 0) {
          if (active_theme.empty()) continue; // Ningun tema de UI activo
          std::string theme_prefix = "ui/" + active_theme + "/";
          if (rel_str.rfind(theme_prefix, 0) != 0) continue; // No es el tema activo
        }

        std::string fname = it->path().filename().string();
        std::string lf = ToLower(fname);
        if (lf.size() < 8 || (lf.rfind(".pak.xen") != lf.size() - 8 && lf.rfind(".pab.xen") != lf.size() - 8)) {
          continue;
        }
        std::string key = (lf.rfind("z_", 0) == 0) ? ("data\\zones\\" + fname) : ("data\\pak\\" + fname);
        if (!files.count(ToLower(key))) {
          files.emplace(ToLower(key), std::make_pair(key, Source{SIZE_MAX, "assets/data/pak/mods", it->path()}));
        }
      }
    }
  }

  // Canciones en carpeta. La lista y los textos parten de los que ganarian ahora (mods o juego) y los sustituyen.
  for (auto& [key, host] : SongFiles([&](const std::string& name) {
         const auto it = files.find("data\\pak\\" + name);
         return it != files.end() ? it->second.second.host
                                  : re_wor::core::get_assets_directory() / "data" / "pak" / name;
       })) {
    const std::string lower = ToLower(key);
    const bool list = lower.rfind("data\\pak\\", 0) == 0;
    if (list) files.erase(lower);
    files.emplace(lower, std::make_pair(key, Source{SIZE_MAX, "mods/songs", host}));
  }

  size_t applied = 0;
  for (auto& [lower, kv] : files) {
    const std::string& key = kv.first;
    const Source& src = kv.second;

    // Candidatos de ruta en el juego base: tal cual, sin "compressed\" y con "compressed\".
    std::vector<std::string> candidates{key};
    std::string lk = ToLower(key);
    size_t pos = lk.find("\\compressed\\");
    if (pos != std::string::npos) {
      candidates.push_back(key.substr(0, pos) + key.substr(pos + strlen("\\compressed")));
    } else if (lk.rfind("data\\", 0) == 0) {
      candidates.push_back("data\\compressed\\" + key.substr(5));
    }

    rex::filesystem::Entry* base_entry = nullptr;
    for (auto& c : candidates) {
      base_entry = resolve_base(c);
      if (base_entry && !(base_entry->attributes() & rex::system::X_FILE_ATTRIBUTE_DIRECTORY)) break;
      base_entry = nullptr;
    }

    InjectedFile record;
    record.guest_path = key;
    record.mod = src.label;
    record.host_path = src.host.string();

    if (!base_entry || !base_entry->parent()) {
      // Archivo nuevo (p. ej. una cancion custom): si su carpeta existe en el juego base se
      // inserta ahi como entrada nueva; si no, lo resuelve ModOverlayDevice.
      record.replaced = false;
      const size_t slash = key.find_last_of('\\');
      if (slash != std::string::npos) {
        rex::filesystem::Entry* dir = resolve_base(key.substr(0, slash));
        rex::filesystem::FileInfo info;
        if (dir && (dir->attributes() & rex::system::X_FILE_ATTRIBUTE_DIRECTORY) &&
            rex::filesystem::GetInfo(src.host, &info)) {
          info.name = rex::to_path(key.substr(slash + 1));
          if (auto* added = rex::filesystem::HostPathEntry::Create(dir->device(), dir, src.host, info)) {
            EntryChildrenAccess::Of(dir).emplace_back(added);
            TRACE("[ModManager]   nuevo: " << key);
          }
        }
      }
      if (src.slot != SIZE_MAX) slots_[src.slot].info.added++;
      injected_.push_back(std::move(record));
      continue;
    }

    rex::filesystem::FileInfo info;
    if (!rex::filesystem::GetInfo(src.host, &info)) continue;
    info.name = rex::to_path(base_entry->name());  // mismo nombre exacto que el original

    auto* parent = base_entry->parent();
    auto& children = EntryChildrenAccess::Of(parent);
    auto it = std::find_if(children.begin(), children.end(),
                           [&](const auto& c) { return c.get() == base_entry; });
    if (it == children.end()) continue;

    auto* replacement =
        rex::filesystem::HostPathEntry::Create(parent->device(), parent, src.host, info);
    if (!replacement) continue;

    // El original se guarda (nunca se destruye) por si hay archivos abiertos.
    retired_entries_.push_back(std::move(*it));
    it->reset(replacement);

    record.replaced = true;
    if (src.slot != SIZE_MAX) slots_[src.slot].info.overrides++;
    injected_.push_back(std::move(record));
    applied++;
  }

  // Personajes importados: cas_pieces virtual (base del juego + piezas de mods/_cache/characters).
  // Va en el arbol del juego base porque el juego abre los archivos por ahi. Si un mod trae su propio
  // cas_pieces (archivo real), se respeta ese.
  {
    const bool mod_cas = std::any_of(injected_.begin(), injected_.end(), [](const InjectedFile& r) {
      return r.replaced && ToLower(r.guest_path).find("cas_pieces.") != std::string::npos;
    });
    rex::filesystem::Entry* pak = resolve_base("data\\pak\\archive\\cas_pieces.pak.xen");
    rex::filesystem::Entry* pab = resolve_base("data\\pak\\archive\\cas_pieces.pab.xen");
    if (!mod_cas && pak && pab && pak->parent() && pak->parent() == pab->parent()) {
      auto v = mods::BuildVirtualCasEntries(pak->device(), re_wor::core::get_assets_directory(), root_,
                                            pak->parent());
      if (v.pak_entry && v.pab_entry) {
        auto& children = EntryChildrenAccess::Of(pak->parent());
        int swapped = 0;
        for (auto& c : children) {
          if (c.get() == pak) {
            retired_entries_.push_back(std::move(c));
            c = std::move(v.pak_entry);
            ++swapped;
          } else if (c.get() == pab) {
            retired_entries_.push_back(std::move(c));
            c = std::move(v.pab_entry);
            ++swapped;
          }
        }
        TRACE("[ModManager]   cas_pieces virtual colocado (" << swapped << " entradas)");
      }
    } else if (mod_cas) {
      TRACE("[ModManager]   cas_pieces: un mod trae el suyo, no se usa el virtual");
    }
  }

  // compress.toc: el juego lee de cada archivo comprimido exactamente el tamano que dice
  // esta tabla. Si un mod reemplaza un archivo CHNK con otro tamano, se genera una copia
  // corregida de la tabla (en mods/_cache) y se inyecta como reemplazo.
  {
    std::error_code ec;
    const auto toc_path = re_wor::core::get_assets_directory() / "data" / "compressed" / "compress.toc.xen";
    std::ifstream tf(toc_path, std::ios::binary);
    std::vector<uint8_t> toc((std::istreambuf_iterator<char>(tf)), std::istreambuf_iterator<char>());
    if (toc.size() >= 0x20 && std::memcmp(toc.data(), "TOC1", 4) == 0) {
      const uint32_t count = Be32(&toc[4]);
      const uint32_t hdr = Be32(&toc[8]);
      int patched = 0;
      std::vector<std::array<uint32_t, 5>> added;
      std::unordered_map<uint32_t, uint32_t> toc_index;
      toc_index.reserve(count);
      for (uint32_t i = 0; i < count && hdr + (i + 1) * 0x14 <= toc.size(); ++i) {
        toc_index[Be32(&toc[hdr + i * 0x14])] = i;
      }
      std::unordered_set<uint32_t> patched_keys;
      for (auto& r : injected_) {
        std::string rel = ToLower(r.guest_path);
        if (rel.rfind("data\\", 0) == 0) rel = rel.substr(5);
        if (rel.rfind("compressed\\", 0) == 0) rel = rel.substr(11);
        const uint32_t key = QbKey(rel);
        auto tit = toc_index.find(key);
        const bool found = (tit != toc_index.end());
        // Zonas que no estan en la tabla (venues importados): el juego no sabe cuanto leer de ellas y
        // las grandes (~30 MB) lo cierran al arrancar. Se anaden como las de WoR: sin comprimir
        // (flags 0, tamano = tamano del archivo) o CHNK (flags 3, bloques, primer bloque).
        if (!found && rel.rfind("zones\\", 0) == 0) {
          uint32_t dec = 0, chunks = 0, first = 0, fsize = 0;
          if (ScanChnk(r.host_path, &dec, &chunks, &first, &fsize)) {
            added.push_back({key, dec, fsize, 0x30000u | (chunks & 0xFFFFu), first});
          } else {
            std::error_code fec;
            const auto sz = static_cast<uint32_t>(std::filesystem::file_size(r.host_path, fec));
            if (!fec && sz) added.push_back({key, sz, sz, 0u, 0u});
          }
          TRACE("[ModManager]   compress.toc: anade " << rel << " (" << (chunks ? "CHNK" : "sin comprimir") << ")");
          continue;
        }
        if (!r.replaced || !found) continue;
        uint8_t* e = &toc[hdr + tit->second * 0x14];
        uint32_t dec = 0, chunks = 0, first = 0, fsize = 0;
        if (ScanChnk(r.host_path, &dec, &chunks, &first, &fsize)) {
          PutBe32(e + 4, dec);
          PutBe32(e + 8, fsize);
          PutBe32(e + 12, (Be32(e + 12) & 0xFFFF0000u) | (chunks & 0xFFFFu));
          PutBe32(e + 16, first);
          patched_keys.insert(key);
          ++patched;
          TRACE("[ModManager]   compress.toc: " << rel << " dec=" << dec << " comp=" << fsize
                << " bloques=" << chunks);
        }
      }
      // Auto-reparacion nativa de assets base: si algun archivo en assets/data/ fue reempaquetado
      // o difiere del compress.toc.xen original (p. ej. zones/z_in_game.pak.xen), corregimos su
      // entrada automaticamente sin depender de ningun mod externo.
      {
        const auto assets_data = re_wor::core::get_assets_directory() / "data";
        std::error_code aec;
        for (auto it = std::filesystem::recursive_directory_iterator(assets_data, aec);
             !aec && it != std::filesystem::recursive_directory_iterator(); it.increment(aec)) {
          if (it->is_directory(aec)) {
            const std::string dname = ToLower(it->path().filename().string());
            if (dname == "mods" || dname == "mod") it.disable_recursion_pending();
            continue;
          }
          if (!it->is_regular_file(aec)) continue;
          std::string rel = ToLower(GuestKey(std::filesystem::relative(it->path(), assets_data, aec)));
          if (rel.rfind("compressed\\", 0) == 0) rel = rel.substr(11);
          const uint32_t key = QbKey(rel);
          if (patched_keys.count(key)) continue;
          auto tit = toc_index.find(key);
          if (tit == toc_index.end()) continue;
          uint8_t* e = &toc[hdr + tit->second * 0x14];
          const uint32_t t_dec = Be32(e + 4);
          const uint32_t t_comp = Be32(e + 8);
          const uint32_t t_flg = Be32(e + 12);
          const uint32_t t_chunks = t_flg & 0xFFFFu;
          const uint32_t t_first = Be32(e + 16);
          const uint64_t fsz = it->file_size(aec);
          if (aec) continue;
          // Los archivos originales de Xbox 360 tienen relleno de sector (<= 0x8000 bytes).
          if (fsz >= t_comp && fsz < static_cast<uint64_t>(t_comp) + 0x8000ull) continue;
          uint32_t dec = 0, chunks = 0, first = 0, fsize = 0;
          if (ScanChnk(it->path(), &dec, &chunks, &first, &fsize)) {
            if (dec != t_dec || chunks != t_chunks || (t_chunks > 1 && first != t_first) ||
                fsize < t_comp || fsize >= t_comp + 0x8000u) {
              PutBe32(e + 4, dec);
              PutBe32(e + 8, fsize);
              PutBe32(e + 12, ((t_flg & 0xFFFF0000u) ? (t_flg & 0xFFFF0000u) : 0x30000u) | (chunks & 0xFFFFu));
              PutBe32(e + 16, first);
              patched_keys.insert(key);
              ++patched;
              TRACE("[ModManager]   compress.toc (auto-reparado base): " << rel << " dec=" << dec
                    << " comp=" << fsize << " bloques=" << chunks);
            }
          } else if (t_chunks > 0 && fsz > 0) {
            const uint32_t sz32 = static_cast<uint32_t>(fsz);
            PutBe32(e + 4, sz32);
            PutBe32(e + 8, sz32);
            PutBe32(e + 12, 0u);
            PutBe32(e + 16, 0u);
            patched_keys.insert(key);
            ++patched;
            TRACE("[ModManager]   compress.toc (auto-reparado base sin comprimir): " << rel << " tam=" << sz32);
          }
        }
      }
      // Las entradas van ordenadas por clave (el juego busca en binario); hay sitio libre tras la ultima.
      if (!added.empty() && hdr + (count + added.size()) * 0x14 <= toc.size()) {
        std::vector<std::array<uint32_t, 5>> all;
        for (uint32_t i = 0; i < count; ++i) {
          const uint8_t* e = &toc[hdr + i * 0x14];
          all.push_back({Be32(e), Be32(e + 4), Be32(e + 8), Be32(e + 12), Be32(e + 16)});
        }
        all.insert(all.end(), added.begin(), added.end());
        std::sort(all.begin(), all.end(), [](const auto& a, const auto& b) { return a[0] < b[0]; });
        for (size_t i = 0; i < all.size(); ++i)
          for (int j = 0; j < 5; ++j) PutBe32(&toc[hdr + i * 0x14 + j * 4], all[i][j]);
        PutBe32(&toc[4], static_cast<uint32_t>(all.size()));
        patched += static_cast<int>(added.size());
      }
      if (patched) {
        auto cache = root_ / "_cache";
        std::filesystem::create_directories(cache, ec);
        auto out = cache / "compress.toc.xen";
        {
          std::ofstream of(out, std::ios::binary | std::ios::trunc);
          of.write(reinterpret_cast<const char*>(toc.data()), static_cast<std::streamsize>(toc.size()));
        }
        rex::filesystem::Entry* base_entry = resolve_base("data\\compressed\\compress.toc.xen");
        rex::filesystem::FileInfo info;
        if (base_entry && base_entry->parent() && rex::filesystem::GetInfo(out, &info)) {
          info.name = rex::to_path(base_entry->name());
          auto* parent = base_entry->parent();
          auto& children = EntryChildrenAccess::Of(parent);
          auto it = std::find_if(children.begin(), children.end(),
                                 [&](const auto& c) { return c.get() == base_entry; });
          if (it != children.end()) {
            if (auto* rep = rex::filesystem::HostPathEntry::Create(parent->device(), parent, out, info)) {
              retired_entries_.push_back(std::move(*it));
              it->reset(rep);
              TRACE("[ModManager] compress.toc corregido para " << patched << " archivo(s)");
            }
          }
        }
      }
    }
  }

  TRACE("[ModManager] " << applied << " archivo(s) reemplazados por mods, "
        << (injected_.size() - applied) << " archivo(s) nuevos");
  for (auto& r : injected_) {
    TRACE("[ModManager]   " << (r.replaced ? "REEMPLAZA " : "NUEVO     ") << r.guest_path
          << "  <-  [" << r.mod << "] " << r.host_path);
  }
  return applied;
}

std::vector<InjectedFile> ModManager::Injected() {
  std::shared_lock lock(mutex_);
  return injected_;
}

rex::filesystem::Entry* ModManager::ResolveNew(std::string_view path, std::string* out_mod) {
  std::unique_lock lock(mutex_);
  for (auto& s : slots_) {
    if (!s.info.enabled) continue;
    if (!s.info.ui_parts.empty() && !s.info.Uses(std::string(path))) continue;
    if (!s.device) {
      s.device = std::make_shared<rex::filesystem::HostPathDevice>(
          mount_path_, s.info.path, /*read_only=*/true, /*allow_share_delete=*/true);
      if (!s.device->Initialize()) {
        s.device.reset();
        continue;
      }
    }
    if (auto* e = s.device->ResolvePath(path)) {
      if (!(e->attributes() & rex::system::X_FILE_ATTRIBUTE_DIRECTORY)) {
        s.info.hits++;
        if (out_mod) *out_mod = s.info.folder;
        return e;
      }
    }
  }
  return nullptr;
}

void ModManager::set_mount_path(const std::string& mount_path) {
  mount_path_ = mount_path;
}

void ModManager::RecordOpen(std::string_view path, uint32_t flags, bool ok) {
  std::lock_guard lock(opens_mutex_);
  total_opens_++;
  if (!ok) failed_opens_++;
  recent_opens_.push_back(FileOpenRecord{std::string(path), flags, ok});
  if (recent_opens_.size() > kMaxRecentOpens) recent_opens_.pop_front();
}

std::vector<FileOpenRecord> ModManager::RecentOpens() {
  std::lock_guard lock(opens_mutex_);
  return {recent_opens_.begin(), recent_opens_.end()};
}

void ModManager::ClearRecentOpens() {
  std::lock_guard lock(opens_mutex_);
  recent_opens_.clear();
}

}  // namespace re_wor::de
