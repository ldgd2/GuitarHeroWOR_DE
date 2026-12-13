#include "mods/song_packages.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <set>
#include <sstream>
#include <stdexcept>

#include <toml++/toml.hpp>

#include "mods/qb_data.hpp"
#include "mods/song_objects.hpp"

namespace re_wor::mods {

namespace fs = std::filesystem;

namespace {
constexpr int kFormat = 1;
constexpr const char* kTemplateSong = "lasso";   // cancion del disco de la que se copian los campos sin traducir
constexpr const char* kIconPak = "re_icons.pak.xen";
constexpr const char* kListBuild = "3";          // lo mismo, para la lista de canciones
constexpr const char* kBuild = "1";              // sube si cambia lo que se escribe en la cache
// tambien en tools/wtde2wor/song_package.py
const std::set<std::string> kGenres = {
    "modern rock", "classic rock", "metal", "alternative", "grunge", "speed metal", "nu metal", "death metal", "hard rock",
    "southern rock", "rock", "blues rock", "pop rock", "punk", "indie rock", "pop punk", "glam rock", "prog rock",
    "industrial"};
std::vector<SongPackage> g_loaded;

std::string Lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}
bool Ends(const std::string& s, std::string_view e) {
  return s.size() >= e.size() && s.compare(s.size() - e.size(), e.size(), e) == 0;
}
std::string Name(const fs::path& p) {
  const auto u = p.filename().u8string();
  return std::string(u.begin(), u.end());
}

Bytes ReadFile(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  if (!f) throw std::runtime_error("no se puede leer " + Name(p));
  return Bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
}
// Escribe entero o nada: si se corta la luz no queda un archivo a medias
void WriteFile(const fs::path& p, const Bytes& d) {
  fs::create_directories(p.parent_path());
  fs::path tmp = p;
  tmp += ".tmp";
  {
    std::ofstream f(tmp, std::ios::binary | std::ios::trunc);
    f.write(reinterpret_cast<const char*>(d.data()), static_cast<std::streamsize>(d.size()));
    if (!f) throw std::runtime_error("no se puede escribir " + Name(p));
  }
  fs::rename(tmp, p);
}
std::string ReadText(const fs::path& p) {
  std::ifstream f(p, std::ios::binary);
  return f ? std::string((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>()) : std::string();
}
void WriteText(const fs::path& p, const std::string& s) { WriteFile(p, Bytes(s.begin(), s.end())); }

// Huella de un archivo para saber si hay que rehacer la cache
std::string Stamp(const fs::path& p) {
  std::error_code ec;
  const auto u = p.u8string();
  std::ostringstream o;
  o << std::string(u.begin(), u.end()) << '|' << fs::file_size(p, ec) << '|'
    << fs::last_write_time(p, ec).time_since_epoch().count() << '\n';
  return o.str();
}

std::vector<fs::path> Sorted(const fs::path& dir) {
  std::vector<fs::path> out;
  std::error_code ec;
  for (auto it = fs::directory_iterator(dir, ec); !ec && it != fs::directory_iterator(); it.increment(ec))
    out.push_back(it->path());
  std::sort(out.begin(), out.end());
  return out;
}

void ReadManifest(const fs::path& file, SongPackage& s) {
  toml::table t;
  try {
    std::ifstream in(file, std::ios::binary);
    t = toml::parse(in);
  } catch (const toml::parse_error& e) {
    s.errors.push_back(Name(file) + " no es un TOML valido: " + std::string(e.description()));
    return;
  }
  const int format = static_cast<int>(t["format"].value_or(int64_t{0}));
  if (format < 1 || format > kFormat)
    s.errors.push_back("format = " + std::to_string(format) + ": esta version del juego lee hasta el formato " +
                       std::to_string(kFormat));
  s.id = t["id"].value_or(std::string());
  s.title = t["title"].value_or(std::string());
  s.artist = t["artist"].value_or(std::string());
  s.game = t["game"].value_or(std::string());
  // los que no existen en WoR se ignoran: vale el de la cancion plantilla
  s.genre = Lower(t["genre"].value_or(std::string()));
  if (!kGenres.count(s.genre)) s.genre.clear();
  s.singer = Lower(t["singer"].value_or(std::string()));
  if (s.singer != "male" && s.singer != "female") s.singer.clear();
  s.year = static_cast<int>(t["year"].value_or(int64_t{0}));
  s.duration = static_cast<int>(t["duration"].value_or(int64_t{0}));
  if (auto d = t["difficulty"].as_table())
    for (const char* k : {"guitar", "bass", "vocals", "drums", "band"})
      if (auto v = (*d)[k].value<int64_t>()) s.difficulty[k] = static_cast<int>(*v);
  if (s.id.empty() || s.id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789_") != std::string::npos)
    s.errors.push_back("id: solo letras minusculas sin acentos, numeros y _");
  if (s.title.empty()) s.errors.push_back("falta title");
  if (s.duration <= 0) s.errors.push_back("falta duration (segundos)");
}

void ReadFiles(SongPackage& s) {
  const fs::path data = s.dir / "data";
  std::set<std::string> have;
  for (const auto& p : Sorted(data)) {
    std::error_code ec;
    if (!fs::is_regular_file(p, ec)) continue;
    const std::string n = Lower(Name(p));
    if (n == "data.q") s.objects = p;
    for (const char* f : {"_song.pak.xen", "_1.fsb.xen", "_2.fsb.xen", "_3.fsb.xen", "_preview.fsb.xen"}) {
      if (n != s.id + f) continue;      // con otro nombre podria tapar el archivo de otra cancion
      have.insert(n);
      s.files.emplace_back((Ends(n, ".pak.xen") ? "data/songs/" : "data/music/") + n, p);
    }
  }
  for (const char* f : {"_song.pak.xen", "_1.fsb.xen", "_2.fsb.xen", "_3.fsb.xen", "_preview.fsb.xen"})
    if (!have.count(s.id + f)) s.errors.push_back("falta data/" + s.id + f);

  for (const auto& p : Sorted(data / "models")) {
    if (Lower(Name(p)) == "data.q") s.objects = p;
    const std::string ext = Lower(p.extension().string());
    if (ext != ".mdl" && ext != ".skin") continue;
    fs::path tex = p;
    tex.replace_extension(".tex");
    std::error_code ec;
    if (fs::exists(tex, ec)) s.models.emplace_back(tex, p);
    else s.errors.push_back("data/models/" + Name(p) + " no tiene su .tex");
  }
  if (s.models.size() > 64) s.errors.push_back("mas de 64 modelos");
  for (const auto& p : Sorted(s.dir / "shader"))
    if (s.shader.empty() && Lower(p.extension().string()) == ".hlsl") s.shader = p;
}
}  // namespace

std::string ModelAsset(const SongPackage& s, size_t i, const std::string& ext) {
  return "re_extras\\" + s.id + "\\m_" + s.id + "_" + std::to_string(i) + ext;
}

// ---------------------------------------------------------------------------- escaneo
std::vector<SongPackage> ScanSongs(const std::vector<fs::path>& roots) {
  std::vector<SongPackage> out;
  std::map<std::string, std::string> seen;
  std::set<fs::path> done;
  for (const auto& root : roots) {
    std::error_code ec;
    const fs::path songs = fs::weakly_canonical(root / "songs", ec);
    if (ec || !done.insert(songs).second) continue;
    for (const auto& game : Sorted(songs)) {
      if (!fs::is_directory(game, ec) || Name(game).front() == '_') continue;
      // carpeta de GHWT:DE sin convertir: es cosa de tools/universal_mod_converter.py
      if (fs::exists(game / "song.ini", ec) || fs::exists(game / "character.ini", ec) || fs::exists(game / "venue.ini", ec))
        continue;
      for (const auto& dir : Sorted(game)) {
        if (!fs::is_directory(dir, ec) || Name(dir).front() == '_') continue;
        SongPackage s;
        s.dir = dir;
        fs::path toml = dir / dir.filename();
        toml += ".toml";
        if (!fs::exists(toml, ec)) {
          toml.clear();
          for (const auto& p : Sorted(dir)) {
            if (p.extension() == ".toml") {
              toml = p;
              break;
            }
          }
        }
        if (toml.empty()) {
          s.errors.push_back("no tiene <cancion>.toml");
        } else {
          ReadManifest(toml, s);
          if (!s.id.empty()) {
            ReadFiles(s);
            const auto [it, fresh] = seen.emplace(s.id, Name(dir));
            if (!fresh) s.errors.push_back("id repetido: ya lo usa " + it->second);
          }
        }
        out.push_back(std::move(s));
      }
    }
  }
  return out;
}

void SetLoadedSongs(std::vector<SongPackage> songs) {
  std::erase_if(songs, [](const SongPackage& s) { return !s.errors.empty(); });
  g_loaded = std::move(songs);
}
const std::vector<SongPackage>& LoadedSongs() { return g_loaded; }
const SongPackage* LoadedSong(const std::string& id) {
  for (const auto& s : g_loaded) if (s.id == id) return &s;
  return nullptr;
}

// ---------------------------------------------------------------------------- modelos en el pak
fs::path BuildSongPak(const SongPackage& s, const fs::path& cache) {
  const auto it = std::find_if(s.files.begin(), s.files.end(),
                               [](const auto& f) { return Ends(f.first, "_song.pak.xen"); });
  if (it == s.files.end()) throw std::runtime_error("sin pak");
  if (s.models.empty()) return it->second;
  std::string stamp = std::string(kBuild) + "\n" + Stamp(it->second);
  for (const auto& [tex, mesh] : s.models) stamp += Stamp(tex) + Stamp(mesh);
  const fs::path out = cache / (s.id + "_song.pak.xen"), mark = cache / (s.id + "_song.txt");
  std::error_code ec;
  if (fs::exists(out, ec) && ReadText(mark) == stamp) return out;

  const Bytes raw = ReadFile(it->second);
  Pak pak = Pak::Read(DeChnk(raw));
  const uint32_t ctx = QbKey(s.id), t_tex = QbKey(".tex");
  for (size_t i = 0; i < s.models.size(); ++i) {
    const auto& [tex, mesh] = s.models[i];
    const std::string ext = Lower(mesh.extension().string());
    const uint32_t k_tex = QbKey("models\\" + ModelAsset(s, i, ".tex"));
    const uint32_t k_mesh = QbKey("models\\" + ModelAsset(s, i, ext));
    const uint32_t name = QbKey("m_" + s.id + "_" + std::to_string(i));
    pak.entries.push_back({t_tex, ctx, k_tex, name, 0, 0, ReadFile(tex)});      // cada .tex, justo antes de su malla
    pak.entries.push_back({QbKey(ext), ctx, k_mesh, name, k_tex, 0, ReadFile(mesh)});
  }
  const Bytes built = pak.Build();
  WriteFile(out, IsChnk(raw) ? Chnk(built) : built);
  WriteText(mark, stamp);
  return out;
}

// ---------------------------------------------------------------------------- lista de canciones
namespace {
std::string Escape(std::string s) {
  std::replace(s.begin(), s.end(), '"', '\'');
  std::erase_if(s, [](char c) { return c == '\n' || c == '\r'; });
  return s;
}

std::u16string Hex8(uint32_t v) {
  char b[12];
  std::snprintf(b, sizeof b, "%08x", v);
  return Utf16(b);
}

struct QbPack {
  Bytes pak, pab;
};
struct QbIn {
  size_t index = 0;
  QbFile file;
};

uint32_t Row(const QbPack& q, size_t i, size_t field) { return Get32(&q.pak[i * 32 + 4 * field]); }

// El .qb que define las dos globales
QbIn FindQb(const QbPack& q, uint32_t k_props, uint32_t k_list) {
  uint8_t needle[4];
  Put32(needle, k_props);
  for (size_t i = 0; (i + 1) * 32 <= q.pak.size() && Row(q, i, 0) != 0x2CB3EF3Bu; ++i) {
    const size_t off = Row(q, i, 1), size = Row(q, i, 2);
    if (off + size > q.pab.size()) throw std::runtime_error("qb.pab no corresponde a qb.pak");
    const auto a = q.pab.begin() + static_cast<ptrdiff_t>(off), b = a + static_cast<ptrdiff_t>(size);
    if (std::search(a, b, needle, needle + 4) == b) continue;
    try {
      QbFile f = QbFile::Read(&q.pab[off], size);
      if (!f.Find(k_props) || !f.Find(k_list)) continue;
      const Bytes same = f.Build();
      // si no sale identico es que no se sabe escribir: mejor no tocarlo
      if (same.size() > size || !std::equal(same.begin(), same.end(), a)) continue;
      return {i, std::move(f)};
    } catch (const std::runtime_error&) {
      // otro .qb que solo nombra la lista
    }
  }
  throw std::runtime_error("no se encuentra la lista de canciones en qb.pab");
}

// Pone el .qb nuevo en su sitio y corre lo que va detras (igual que build_customs.patch_qb_pab)
void PutQb(QbPack& q, const QbIn& in) {
  const Bytes data = in.file.Build();
  const size_t off = Row(q, in.index, 1), end_old = off + Row(q, in.index, 2), end_new = off + data.size();
  const size_t delta = end_new > end_old ? (end_new - end_old + 0xFFF) & ~size_t(0xFFF) : 0;
  Bytes out(q.pab.begin(), q.pab.begin() + static_cast<ptrdiff_t>(off));
  out.insert(out.end(), data.begin(), data.end());
  out.resize(end_old + delta);
  out.insert(out.end(), q.pab.begin() + static_cast<ptrdiff_t>(end_old), q.pab.end());
  q.pab = std::move(out);
  Put32(&q.pak[in.index * 32 + 8], static_cast<uint32_t>(data.size()));
  for (size_t j = 0; (j + 1) * 32 <= q.pak.size(); ++j) {
    const uint32_t t = Row(q, j, 0);
    if (j != in.index && Row(q, j, 1) >= end_old)
      Put32(&q.pak[j * 32 + 4], static_cast<uint32_t>(Row(q, j, 1) + delta));
    if (t == 0x2CB3EF3Bu) break;
  }
}

std::shared_ptr<QbValue> Scalar(uint32_t v) {
  auto p = std::make_shared<QbValue>();
  p->scalar = v;
  return p;
}

// Las categorias de la lista son las fuentes de gh_songlist y get_song_source se queda con la primera que tenga la
// cancion. Las canciones siguen en la lista de gh6 (la partida depende de ella): cada juego es una fuente mas, por
// delante, sin lista propia y solo con los nombres de sus canciones.
void AddGames(QbFile& f, std::vector<GameInfo>& games, const std::map<std::string, std::vector<std::string>>& songs,
              std::vector<std::u16string>& lines) {
  QbValue& list = *f.Find(QbKey("gh_songlist"))->value;
  const auto source = [&](const std::string& crc) -> std::shared_ptr<QbValue> {
    if (crc.empty()) return nullptr;
    for (const auto& e : list.items)
      if (const auto* m = e->Find(QbKey("crc")); m && m->value->scalar == QbKey(crc)) return e;
    return nullptr;
  };
  const uint32_t none = QbKey("re_no_songs");
  std::vector<std::shared_ptr<QbValue>> fresh;
  for (const auto& g : games) {
    const uint32_t icon = QbKey(g.png.empty() ? "icon_gh6" : IconName(g));
    if (g.wor == "gh6") {                                    // las de este juego ya tienen su fuente: solo el icono
      if (const auto e = source(g.wor); e && !g.png.empty())
        for (auto& m : e->members) if (m.name == QbKey("icon")) m.value->scalar = icon;
      continue;
    }
    const auto own = songs.find(g.id);
    if (own == songs.end()) continue;
    auto props = std::make_shared<QbValue>();
    for (const auto& id : own->second) props->members.push_back({qb::kInt, QbKey(id), Scalar(1)});
    const uint32_t k_props = QbKey("re_songs_" + g.id);
    f.items.push_back({qb::kStruct, k_props, props});
    auto e = std::make_shared<QbValue>();
    e->members.push_back({qb::kKey, QbKey("list"), Scalar(none)});
    e->members.push_back({qb::kKey, QbKey("props"), Scalar(k_props)});
    bool titled = false;
    if (const auto w = source(g.wor)) {
      for (const char* n : {"frontend_desc", "frontend_desc_EU"}) {
        if (const auto* m = w->Find(QbKey(n))) {
          e->members.push_back({m->kind, m->name, m->value->Clone()});
          titled = true;
        }
      }
    }
    if (!titled) {
      const std::u16string t = Utf16("\\L" + Escape(g.name));
      lines.push_back(Hex8(QsKey(t)) + u" \"" + t + u"\"");
      e->members.push_back({qb::kQs, QbKey("frontend_desc"), Scalar(QsKey(t))});
    }
    e->members.push_back({qb::kKey, QbKey("crc"), Scalar(QbKey("re_" + g.id))});
    e->members.push_back({qb::kKey, QbKey("icon"), Scalar(icon)});
    e->members.push_back({qb::kInt, QbKey("encryption_type"), Scalar(6)});   // el de gh6
    fresh.push_back(std::move(e));
  }
  f.items.push_back({qb::kArray, none, std::make_shared<QbValue>()});
  list.items.insert(list.items.begin(), fresh.begin(), fresh.end());
}

void AddSong(QbFile& list, const SongPackage& s, std::vector<std::u16string>& lines) {
  QbValue& props = *list.Find(QbKey("gh6_songlist_props"))->value;
  QbValue& order = *list.Find(QbKey("gh6_songlist"))->value;
  const QbMember* tmpl = props.Find(QbKey(kTemplateSong));
  if (!tmpl) throw std::runtime_error("la lista no tiene la cancion de plantilla");
  auto st = tmpl->value->Clone();
  const auto set = [&](const std::string& field, uint32_t v, uint8_t kind) {
    const uint32_t k = QbKey(field);
    for (auto& m : st->members) {
      if (m.name == k) {
        m.value->scalar = v;
        return;
      }
    }
    auto val = std::make_shared<QbValue>();
    val->scalar = v;
    st->members.push_back({kind, k, val});
  };
  const auto text = [&](const char* field, const std::string& value) {
    const std::u16string t = Utf16("\\L" + Escape(value));
    const uint32_t k = QsKey(t);
    lines.push_back(Hex8(k) + u" \"" + t + u"\"");
    set(field, k, qb::kQs);
  };
  set("checksum", QbKey(s.id), qb::kKey);
  for (auto& m : st->members) if (m.name == QbKey("name")) m.value->text = s.id;
  text("title", s.title);
  text("artist", s.artist);
  if (s.year > 0) set("year", static_cast<uint32_t>(s.year), qb::kInt);
  set("duration", static_cast<uint32_t>(s.duration), qb::kInt);
  if (!s.genre.empty()) set("genre", QbKey(s.genre), qb::kKey);
  if (!s.singer.empty()) set("singer", QbKey(s.singer), qb::kKey);
  for (const auto& [part, v] : s.difficulty)
    set(part + "_difficulty_rating", static_cast<uint32_t>(std::clamp(v, 1, 10)), qb::kInt);
  if (!s.game.empty()) text("album_title", s.game);      // grupo en el orden por juego de la lista
  props.members.push_back({qb::kStruct, QbKey(s.id), st});
  auto key = std::make_shared<QbValue>();
  key->scalar = QbKey(s.id);
  order.items.push_back(key);
}

Bytes PatchTexts(const fs::path& file, const std::vector<std::u16string>& lines) {
  Pak pak = Pak::Read(DeChnk(ReadFile(file)));
  const std::u16string anchor = u"\"\\LLasso\"";
  for (auto& e : pak.entries) {
    if (e.data.size() < 64 || e.data[0] != 0xFF || e.data[1] != 0xFE) continue;
    std::u16string t;
    t.reserve(e.data.size() / 2);
    for (size_t i = 2; i + 1 < e.data.size(); i += 2)
      t.push_back(static_cast<char16_t>(e.data[i] | (e.data[i + 1] << 8)));
    if (t.find(anchor) == std::u16string::npos) continue;
    while (!t.empty() && t.back() == u'\n') t.pop_back();
    std::set<std::u16string> have;
    for (size_t a = 0; a <= t.size();) {
      const size_t b = std::min(t.find(u'\n', a), t.size());
      have.insert(t.substr(a, b - a));
      a = b + 1;
    }
    for (const auto& l : lines) if (have.insert(l).second) t += u"\n" + l;
    t += u"\n\n";
    Bytes d{0xFF, 0xFE};
    for (const char16_t c : t) {
      d.push_back(static_cast<uint8_t>(c));
      d.push_back(static_cast<uint8_t>(c >> 8));
    }
    e.data = std::move(d);
    return Chnk(pak.Build());
  }
  throw std::runtime_error(Name(file) + ": no se encuentra el texto de las canciones");
}
}  // namespace

void AddNativeCharacters(QbPack& q, QbFile& songlist_qb, const std::vector<VirtualCasCharacter>& chars,
                         std::vector<std::u16string>& lines, const Log& log) {
  if (chars.empty()) return;

  // 1. Exportar re_native_band_ids y re_native_band_names (como qs) para ghwt_assets.q
  auto ids_arr = std::make_shared<QbValue>();
  ids_arr->elem = qb::kKey;
  auto names_arr = std::make_shared<QbValue>();
  names_arr->elem = qb::kQs;
  for (const auto& c : chars) {
    ids_arr->items.push_back(Scalar(QbKey("GH_Talent_" + c.id)));
    const std::u16string t = Utf16("\\L" + Escape(c.name.empty() ? c.id : c.name));
    const uint32_t qk = QsKey(t);
    lines.push_back(Hex8(qk) + u" \"" + t + u"\"");
    names_arr->items.push_back(Scalar(qk));
  }
  songlist_qb.items.push_back({qb::kArray, QbKey("re_native_band_ids"), std::move(ids_arr)});
  songlist_qb.items.push_back({qb::kArray, QbKey("re_native_band_names"), std::move(names_arr)});

  // 2. Asegurar perfiles faltantes en Preset_Musician_Profiles_Locked / Preset_Musician_Profiles_re_imp_0..7
  try {
    QbIn gh_rockers = FindQb(q, QbKey("Preset_Musician_Profiles_GHRockers"), QbKey("Preset_Musician_Profiles_GHRockers"));
    std::shared_ptr<QbValue> tmpl[2];
    for (const auto& st : gh_rockers.file.Find(QbKey("Preset_Musician_Profiles_GHRockers"))->value->items) {
      const auto* nm = st->Find(QbKey("name"));
      if (!nm) continue;
      if (nm->value->scalar == QbKey("GH_Rocker_Johnny")) tmpl[0] = st;
      else if (nm->value->scalar == QbKey("GH_Rocker_Judy")) tmpl[1] = st;
    }
    QbIn locked = FindQb(q, QbKey("Preset_Musician_Profiles_Locked"), QbKey("Preset_Musician_Profiles_Locked"));
    if (tmpl[0] && tmpl[1]) {
      std::set<uint32_t> have_prof;
      auto* locked_arr = locked.file.Find(QbKey("Preset_Musician_Profiles_Locked"))->value.get();
      for (const auto& st : locked_arr->items)
        if (const auto* nm = st->Find(QbKey("name"))) have_prof.insert(nm->value->scalar);
      std::vector<QbValue*> imp_arrs;
      for (int k = 0; k < 8; ++k) {
        if (auto* it = locked.file.Find(QbKey("Preset_Musician_Profiles_re_imp_" + std::to_string(k)))) {
          imp_arrs.push_back(it->value.get());
          for (const auto& st : it->value->items)
            if (const auto* nm = st->Find(QbKey("name"))) have_prof.insert(nm->value->scalar);
        }
      }
      auto add_prof = [&](const std::string& pid, bool female, const std::string& desc_id) {
        if (!have_prof.insert(QbKey(pid)).second) return;
        auto st = tmpl[female ? 1 : 0]->Clone();
        for (auto& m : st->members) {
          if (m.name == QbKey("name")) m.value->scalar = QbKey(pid);
          else if (m.name == QbKey("appearance")) {
            for (auto& a : m.value->members) {
              if (a.name == QbKey("CAS_Full_Body")) {
                for (auto& x : a.value->members)
                  if (x.name == QbKey("desc_id")) x.value->scalar = QbKey(desc_id);
              }
            }
          }
        }
        st->members.push_back({qb::kKey, 0, Scalar(QbKey("no_random_pick"))});
        for (auto* a : imp_arrs) {
          if (a->items.size() < 64) {
            a->items.push_back(std::move(st));
            return;
          }
        }
        if (locked_arr->items.size() < 64) locked_arr->items.push_back(std::move(st));
      };
      add_prof("GH_Talent_random_custom", chars.front().female, "re_" + chars.front().id);
      for (const auto& c : chars) add_prof("GH_Talent_" + c.id, c.female, "re_" + c.id);
      PutQb(q, locked);
    }
  } catch (const std::exception& e) {
    log(std::string("aviso perfiles nativos: ") + e.what());
  }

  // 3. Asegurar cuerpos faltantes en CAS_Full_Body y claves en WriteToBuffer_CompressionLookupTable_16
  std::vector<std::string> added_bodies;
  try {
    QbIn fb = FindQb(q, QbKey("CAS_Full_Body"), QbKey("CAS_Full_Body"));
    auto* arr = fb.file.Find(QbKey("CAS_Full_Body"))->value.get();
    std::shared_ptr<QbValue> tmpl[2];
    std::set<uint32_t> have_body;
    for (const auto& st : arr->items) {
      const auto* dm = st->Find(QbKey("desc_id"));
      if (!dm) continue;
      have_body.insert(dm->value->scalar);
      if (dm->value->scalar == QbKey("Skeleton")) tmpl[0] = st;
      else if (dm->value->scalar == QbKey("BoneMan_Female")) tmpl[1] = st;
    }
    if (tmpl[0] && tmpl[1]) {
      size_t count = 0;
      for (const auto& c : chars) {
        const std::string desc = "re_" + c.id;
        added_bodies.push_back(desc);
        if (!have_body.insert(QbKey(desc)).second) continue;
        auto st = tmpl[c.female ? 1 : 0]->Clone();
        for (auto& m : st->members) {
          if (m.name == QbKey("desc_id")) m.value->scalar = QbKey(desc);
          else if (m.name == QbKey("mesh")) m.value->scalar = QbKey("models\\re_imp\\" + c.id + "\\body.skin");
        }
        arr->items.push_back(std::move(st));
        ++count;
      }
      if (count > 0) {
        PutQb(q, fb);
        log(std::to_string(count) + " personaje(s) nuevo(s) registrado(s) desde mods/characters");
      }
    }
  } catch (const std::exception& e) {
    log(std::string("aviso CAS_Full_Body nativo: ") + e.what());
  }

  if (!added_bodies.empty()) {
    try {
      QbIn ct = FindQb(q, QbKey("WriteToBuffer_CompressionLookupTable_16"), QbKey("WriteToBuffer_CompressionLookupTable_16"));
      auto* arr = ct.file.Find(QbKey("WriteToBuffer_CompressionLookupTable_16"))->value.get();
      std::set<uint32_t> have_ct;
      for (const auto& v : arr->items) have_ct.insert(v->scalar);
      bool changed = false;
      for (const auto& d : added_bodies) {
        const uint32_t k = QbKey(d);
        if (have_ct.insert(k).second && arr->items.size() < 0xFFFF) {
          arr->items.push_back(Scalar(k));
          changed = true;
        }
      }
      if (changed) PutQb(q, ct);
    } catch (const std::exception& e) {
      log(std::string("aviso compression_table nativa: ") + e.what());
    }
  }
}

std::map<std::string, fs::path> RegisterSongs(const std::vector<SongPackage>& songs,
                                              const std::map<std::string, fs::path>& base, const fs::path& cache,
                                              const fs::path& order_file,
                                              const std::function<void(size_t)>& before_write, const Log& log,
                                              const fs::path& icons, const DecodePng& decode,
                                              const std::vector<VirtualCasCharacter>& characters) {
  // Orden fijo: el de la primera vez que se vio cada cancion. Las nuevas, siempre al final.
  std::vector<std::string> order;
  {
    std::istringstream in(ReadText(order_file));
    for (std::string l; std::getline(in, l);) {
      if (!l.empty() && l.back() == '\r') l.pop_back();
      if (!l.empty() && l[0] != '#') order.push_back(l);
    }
  }
  std::map<std::string, const SongPackage*> by_id;
  for (const auto& s : songs) if (s.errors.empty()) by_id[s.id] = &s;
  std::set<std::string> known(order.begin(), order.end());
  size_t fresh = 0;
  for (const auto& s : songs) {
    if (s.errors.empty() && known.insert(s.id).second) {
      order.push_back(s.id);
      ++fresh;
    }
  }

  std::string stamp = std::string(kListBuild) + "\n";
  for (const auto& [n, p] : base) stamp += Stamp(p);
  if (!icons.empty()) for (const auto& p : Sorted(icons)) stamp += Stamp(p);
  for (const auto& c : characters) {
    stamp += "char:" + c.id + '|' + c.name + '|' + (c.female ? '1' : '0') + '|' + (c.has_ske ? '1' : '0') + '\n';
  }
  for (const auto& id : order) {
    const auto it = by_id.find(id);
    if (it == by_id.end()) continue;
    const SongPackage& s = *it->second;
    stamp += s.id + '|' + s.title + '|' + s.artist + '|' + s.game + '|' + s.genre + '|' + s.singer + '|' +
             std::to_string(s.year) + '|' + std::to_string(s.duration);
    for (const auto& [k, v] : s.difficulty) stamp += '|' + k + std::to_string(v);
    stamp += '\n';
  }
  const fs::path mark = cache / "lista.txt";
  const std::string old = ReadText(mark);
  std::map<std::string, fs::path> out;
  for (const auto& [n, p] : base) out[n] = cache / n;
  out[kIconPak] = cache / kIconPak;
  if (old == stamp + "nada\n") return {};
  if (old == stamp + "hecha\n" && std::all_of(out.begin(), out.end(), [](const auto& f) {
        std::error_code ec;
        return fs::exists(f.second, ec);
      }))
    return out;

  QbPack q{DeChnk(ReadFile(base.at("qb.pak.xen"))), DeChnk(ReadFile(base.at("qb.pab.xen")))};
  QbIn list = FindQb(q, QbKey("gh6_songlist_props"), QbKey("gh6_songlist"));
  std::set<uint32_t> have;
  for (const auto& v : list.file.Find(QbKey("gh6_songlist"))->value->items) have.insert(v->scalar);
  std::vector<std::u16string> lines;
  std::string added;
  size_t count = 0;
  std::vector<GameInfo> games;
  try {
    games = ReadGames(icons);
  } catch (const std::exception& e) {
    log(std::string("icon/juegos.toml no se entiende: ") + e.what());
    games = ReadGames({});
  }
  std::map<std::string, std::vector<std::string>> by_game;
  for (const auto& id : order) {
    const auto it = by_id.find(id);
    if (it == by_id.end()) continue;
    // tambien las que ya estan en la lista del juego (instaladas antes de que hubiera carpetas)
    by_game[FindGame(games, it->second->game, icons).id].push_back(id);
    if (!have.insert(QbKey(id)).second) continue;
    AddSong(list.file, *it->second, lines);
    added += id + "\n";
    ++count;
  }
  std::string order_text =
      "# Orden de las canciones en la lista del juego. No lo cambies: la partida guarda los records en este orden.\n";
  for (const auto& id : order) order_text += id + "\n";
  const fs::path prev = cache / "anadidas.txt";
  // la partida depende de la lista: copiarla tambien si se quitan canciones que se habian anadido
  if (ReadText(prev) != added) before_write(count);
  if (by_game.empty() && characters.empty()) {
    if (fresh) WriteText(order_file, order_text);
    WriteText(prev, added);
    WriteText(mark, stamp + "nada\n");
    log("no hay canciones que anadir a la lista");
    return {};
  }
  PutQb(q, list);
  // los iconos no son imprescindibles: si algo falla, la lista queda como la del juego
  Bytes pak = decode ? BuildIconPak(games, decode, log) : Bytes{};
  if (pak.empty()) for (auto& g : games) g.png.clear();
  try {
    QbIn src = FindQb(q, QbKey("gh_songlist"), QbKey("download_songlist_props"));
    const size_t had = lines.size();
    AddGames(src.file, games, by_game, lines);
    AddNativeCharacters(q, src.file, characters, lines, log);
    src.file.items.push_back({qb::kInt, QbKey("re_icons_pak"), Scalar(pak.empty() ? 0 : 1)});
    try {
      PutQb(q, src);
    } catch (...) {
      lines.resize(had);
      throw;
    }
  } catch (const std::exception& e) {
    log(std::string("sin categorias por juego: ") + e.what());
  }
  if (pak.empty()) pak = Pak{}.Build();
  WriteFile(out.at(kIconPak), pak);
  WriteFile(out.at("qb.pak.xen"), Chnk(q.pak));
  WriteFile(out.at("qb.pab.xen"), Chnk(q.pab));
  for (const auto& [n, p] : base)
    if (n.rfind("qs", 0) == 0) WriteFile(out.at(n), PatchTexts(p, lines));
  WriteText(order_file, order_text);
  WriteText(prev, added);
  WriteText(mark, stamp + "hecha\n");
  log(std::to_string(count) + " canciones anadidas a la lista del juego");
  return out;
}

}  // namespace re_wor::mods
