// data/models/data.q de una cancion: que sale en el escenario, cuando, donde y como se mueve. Una orden por linea:
//   model     name = dragon  file = 'dragon'  t = 10  dur = 20  pos = (0, 0, 2)  rot = (0, 180, 0)
//   move      name = dragon  t = 14  pos = (3, 2, 2)  rot = (0, 90, 0)
//   spin      name = dragon  axis = y  speed = 90
//   particles asset = 'gp_fx_fireplume_01'  t = 12  dur = 4  pos = (2, 0, 0)
//   light     t = 12  dur = 4  pos = (0, 6, 0)  color = (1, 0.2, 0.1)  range = 10  radius = 1.5
//   fx        type = flash  t = 30  dur = 0.5  amount = 1
// Segundos de la cancion, metros del escenario y grados. Se traduce al formato .edfx, que ya dibuja el juego.
#include "mods/song_objects.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iterator>
#include <set>
#include <sstream>
#include <stdexcept>

namespace re_wor::mods {

namespace {
std::string Lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

struct Vec3 { double x = 0, y = 0, z = 0; };
struct Quat { double x = 0, y = 0, z = 0, w = 1; };

Quat Mul(const Quat& a, const Quat& b) {
  return {a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y, a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
          a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w, a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z};
}
Quat Axis(char axis, double deg) {
  const double h = deg * 3.14159265358979323846 / 360.0, s = std::sin(h), c = std::cos(h);
  return axis == 'x' ? Quat{s, 0, 0, c} : axis == 'z' ? Quat{0, 0, s, c} : Quat{0, s, 0, c};
}
// y = girar sobre si mismo (lo normal), x = cabecear, z = ladearse
Quat Euler(const Vec3& r) { return Mul(Axis('y', r.y), Mul(Axis('x', r.x), Axis('z', r.z))); }

std::string Num(double v) {
  if (std::abs(v) < 0.00005) return "0";
  char b[64];
  std::snprintf(b, sizeof b, "%.4f", v);
  std::string s = b;
  while (s.back() == '0') s.pop_back();
  if (s.back() == '.') s.pop_back();
  return s;
}
long long Ms(double s) { return std::llround(s * 1000); }

struct Command {
  std::string word;
  std::map<std::string, std::string> p;
  int line = 0;
  mutable std::set<std::string> used;

  [[noreturn]] void Fail(const std::string& why) const {
    throw std::runtime_error("data.q, linea " + std::to_string(line) + ": " + why);
  }
  bool Has(const std::string& k) const { return p.count(k) != 0; }
  std::string Str(const std::string& k) const {
    used.insert(k);
    const auto it = p.find(k);
    if (it == p.end()) Fail(word + " necesita " + k);
    return it->second;
  }
  double ToNum(const std::string& v, const std::string& k) const {
    char* end = nullptr;
    const double d = std::strtod(v.c_str(), &end);
    if (end == v.c_str() || *end || !std::isfinite(d) || std::abs(d) > 1e6) Fail(k + " = " + v + " no es un numero valido");
    return d;
  }
  double Number(const std::string& k) const { return ToNum(Str(k), k); }
  double Number(const std::string& k, double def) const { return Has(k) ? Number(k) : def; }
  Vec3 Vector(const std::string& k, Vec3 def = {}) const {
    if (!Has(k)) return def;
    std::string v = Str(k);
    std::replace(v.begin(), v.end(), ',', ' ');
    std::istringstream ss(v);
    std::string a, b, c, rest;
    if (!(ss >> a >> b >> c) || (ss >> rest)) Fail(k + " necesita tres valores: (x, y, z)");
    return {ToNum(a, k), ToNum(b, k), ToNum(c, k)};
  }
  void NoMore() const {
    for (const auto& [k, v] : p) if (!used.count(k)) Fail(word + " no tiene ningun parametro " + k);
  }
};

std::vector<Command> Parse(const std::string& text) {
  std::vector<Command> out;
  std::istringstream in(text);
  std::string line;
  for (int n = 1; std::getline(in, line); ++n) {
    if (n == 1 && line.rfind("\xEF\xBB\xBF", 0) == 0) line.erase(0, 3);
    Command c;
    c.line = n;
    size_t i = 0;
    const auto skip = [&] { while (i < line.size() && std::isspace(static_cast<unsigned char>(line[i]))) ++i; };
    const auto word = [&] {
      const size_t a = i;
      while (i < line.size() && (std::isalnum(static_cast<unsigned char>(line[i])) || line[i] == '_')) ++i;
      return Lower(line.substr(a, i - a));
    };
    const auto end = [&] {
      skip();
      return i >= line.size() || line[i] == '#' || line.compare(i, 2, "//") == 0;
    };
    if (end()) continue;
    c.word = word();
    if (c.word.empty()) c.Fail("no se entiende");
    while (!end()) {
      const std::string key = word();
      skip();
      if (key.empty() || i >= line.size() || line[i] != '=') c.Fail("se esperaba nombre = valor");
      ++i;
      skip();
      std::string val;
      const char q = i < line.size() ? line[i] : '\0';
      if (q == '\'' || q == '"' || q == '(') {
        const size_t e = line.find(q == '(' ? ')' : q, i + 1);
        if (e == std::string::npos) c.Fail("falta cerrar " + std::string(1, q));
        val = line.substr(i + 1, e - i - 1);
        i = e + 1;
      } else {
        const size_t a = i;
        while (i < line.size() && !std::isspace(static_cast<unsigned char>(line[i]))) ++i;
        val = line.substr(a, i - a);
      }
      if (val.empty()) c.Fail(key + " esta vacio");
      if (!c.p.emplace(key, val).second) c.Fail(key + " esta dos veces");
    }
    out.push_back(std::move(c));
  }
  return out;
}

struct Move {
  double t = 0;
  Vec3 pos, rot;
};
struct Object {
  std::string kind, asset;
  double t = 0, dur = 0;
  Vec3 pos, rot, rgb{1, 1, 1}, v;
  std::vector<Move> moves;
  char axis = 0;
  double speed = 0;   // grados por segundo
};

Vec3 Mix(const Vec3& a, const Vec3& b, double k) {
  return {a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k, a.z + (b.z - a.z) * k};
}

void Emit(std::ostringstream& o, const Object& ob) {
  const auto pose = [&](const Vec3& p, const Quat& q) {
    o << Num(p.x) << ' ' << Num(p.y) << ' ' << Num(p.z) << ' ' << Num(q.x) << ' ' << Num(q.y) << ' ' << Num(q.z) << ' '
      << Num(q.w);
  };
  o << "native " << ob.kind << ' ' << Ms(ob.t) << ' ' << Ms(ob.dur) << ' ';
  pose(ob.pos, Euler(ob.rot));
  for (const Vec3& v : {ob.rgb, ob.v}) o << ' ' << Num(v.x) << ' ' << Num(v.y) << ' ' << Num(v.z);
  o << ' ' << ob.asset << '\n';
  if (ob.moves.empty() && !ob.axis) return;

  // Entre claves se interpola en linea recta: van las de los movimientos y, cuando gira, una cada 30 grados
  std::vector<Move> m{{ob.t, ob.pos, ob.rot}};
  m.insert(m.end(), ob.moves.begin(), ob.moves.end());
  std::set<long long> times;   // ms
  const auto steps = [&](double a, double b, double degrees) {
    const int n = std::clamp(static_cast<int>(std::ceil(degrees / 30.0)), 1, 5000);
    for (int i = 0; i <= n; ++i) times.insert(Ms(a + (b - a) * i / n));
  };
  if (ob.axis) steps(ob.t, ob.t + ob.dur, std::abs(ob.speed) * ob.dur);
  for (size_t i = 0; i + 1 < m.size(); ++i) {
    const Vec3 &a = m[i].rot, &b = m[i + 1].rot;
    steps(m[i].t, m[i + 1].t, std::max({std::abs(b.x - a.x), std::abs(b.y - a.y), std::abs(b.z - a.z)}));
  }
  Quat last;
  for (const long long ms : times) {
    const double t = static_cast<double>(ms) / 1000.0;
    size_t i = 0;
    while (i + 1 < m.size() && Ms(m[i + 1].t) <= ms) ++i;
    Vec3 p = m[i].pos, r = m[i].rot;
    if (i + 1 < m.size()) {
      const double k = std::clamp((t - m[i].t) / (m[i + 1].t - m[i].t), 0.0, 1.0);
      p = Mix(p, m[i + 1].pos, k);
      r = Mix(r, m[i + 1].rot, k);
    }
    Quat q = Euler(r);
    if (ob.axis) q = Mul(q, Axis(ob.axis, std::fmod(ob.speed * (t - ob.t), 720.0)));
    if (q.x * last.x + q.y * last.y + q.z * last.z + q.w * last.w < 0) q = {-q.x, -q.y, -q.z, -q.w};   // camino corto
    last = q;
    o << "nkey " << ms << ' ';
    pose(p, q);
    o << '\n';
  }
}

Object MakeObject(const SongPackage& s, const Command& c) {
  Object ob;
  ob.t = c.Number("t", 0);
  ob.dur = c.Number("dur", s.duration - ob.t);
  ob.pos = c.Vector("pos");
  ob.rot = c.Vector("rot");
  if (ob.t < 0 || ob.dur <= 0) c.Fail("t no puede ser negativo y dur tiene que ser mayor que 0");
  if (c.word == "model") {
    ob.kind = "model";
    if (c.Has("file") == c.Has("asset")) c.Fail("model necesita file (uno de data/models) o asset (uno del juego)");
    if (c.Has("file")) {
      std::string want = Lower(c.Str("file"));
      if (const auto dot = want.find_last_of('.'); dot != std::string::npos) want.resize(dot);
      const auto it = std::find_if(s.models.begin(), s.models.end(),
                                   [&](const auto& m) { return Lower(m.second.stem().string()) == want; });
      if (it == s.models.end()) c.Fail("no existe data/models/" + want + ".mdl con su .tex");
      ob.asset = "song:" + ModelAsset(s, static_cast<size_t>(it - s.models.begin()), Lower(it->second.extension().string()));
    } else {
      ob.asset = c.Str("asset");
      std::replace(ob.asset.begin(), ob.asset.end(), '/', '\\');
    }
  } else if (c.word == "particles") {
    ob.kind = "pfx";
    ob.asset = c.Str("asset");
  } else {
    ob.kind = "light";
    ob.asset = "foco";
    ob.rgb = c.Vector("color", {1, 1, 1});
    ob.v = {c.Number("range", 8), c.Number("radius", 1.2), c.Number("type", 0)};
  }
  return ob;
}
}  // namespace

std::string ObjectsToEdfx(const SongPackage& s) {
  std::ifstream f(s.objects, std::ios::binary);
  if (!f) throw std::runtime_error("no se puede leer data.q");
  const std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
  std::vector<Object> objects;
  std::map<std::string, size_t> names;
  std::string fx;
  for (const Command& c : Parse(text)) {
    if (c.word == "model" || c.word == "particles" || c.word == "light") {
      objects.push_back(MakeObject(s, c));
      if (c.Has("name") && !names.emplace(Lower(c.Str("name")), objects.size() - 1).second)
        c.Fail("ya hay otro objeto que se llama " + c.Str("name"));
    } else if (c.word == "move" || c.word == "spin") {
      const auto it = names.find(Lower(c.Str("name")));
      if (it == names.end()) c.Fail("no hay ningun objeto llamado " + c.Str("name") + " antes de esta linea");
      Object& ob = objects[it->second];
      if (c.word == "move") {
        const Move prev = ob.moves.empty() ? Move{ob.t, ob.pos, ob.rot} : ob.moves.back();
        const double t = c.Number("t");
        if (Ms(t) <= Ms(prev.t)) c.Fail("los move de un objeto van en orden de tiempo, despues de que aparezca");
        if (t > ob.t + ob.dur) c.Fail("a los " + Num(t) + " s el objeto ya no esta");
        ob.moves.push_back({t, c.Vector("pos", prev.pos), c.Vector("rot", prev.rot)});
      } else {
        const std::string a = c.Has("axis") ? Lower(c.Str("axis")) : "y";
        if (a != "x" && a != "y" && a != "z") c.Fail("axis es x, y o z");
        ob.axis = a[0];
        ob.speed = c.Number("speed", 90);
      }
    } else if (c.word == "fx") {
      const double dur = c.Number("dur");
      if (dur <= 0) c.Fail("dur tiene que ser mayor que 0");
      fx += "fx " + Lower(c.Str("type")) + " " + std::to_string(Ms(c.Number("t"))) + " " + std::to_string(Ms(dur)) + " " +
            Num(c.Number("amount", 1));
      for (const auto& [k, v] : c.p)
        if (!c.used.count(k)) fx += " " + k + "=" + Num(c.Number(k));
      fx += "\n";
    } else {
      c.Fail("orden desconocida: " + c.word + " (model, move, spin, particles, light, fx)");
    }
    c.NoMore();
  }
  std::ostringstream o;
  o << "EDFX 1\nsong " << s.id << '\n';
  for (const auto& ob : objects) Emit(o, ob);
  return o.str() + fx;
}

}  // namespace re_wor::mods
