// Prueba de las canciones en carpeta (src/mods/song_packages.cpp) sin abrir el juego.
//   song_packages_test scan  <mods>                        lista las canciones y sus errores
//   song_packages_test list  <mods> <carpeta pak> <cache> [icon]  registra la lista partiendo de <carpeta pak>/qb.pak.xen...
//   song_packages_test edfx  <mods> <id>                   data.q traducido
//   song_packages_test pak   <mods> <id> <cache>           pak con los modelos dentro
// tools/wtde2wor/tests/test_song_packages.py lo compara con las herramientas de Python.
#include <iostream>

#define STB_IMAGE_IMPLEMENTATION
#include <stb_image.h>

#include "mods/song_packages.hpp"

using namespace re_wor::mods;
namespace fs = std::filesystem;

int main(int argc, char** argv) {
  if (argc < 3) return 2;
  const std::string cmd = argv[1];
  try {
    const auto songs = ScanSongs({argv[2]});
    if (cmd == "scan") {
      int bad = 0;
      for (const auto& s : songs) {
        for (const auto& e : s.errors) std::cout << s.dir.filename().string() << ": " << e << "\n";
        bad += !s.errors.empty();
      }
      std::cout << songs.size() << " canciones, " << bad << " con errores\n";
      return bad != 0;
    }
    if (cmd == "list" && argc > 4) {
      const fs::path dir = argv[3], cache = argv[4];
      std::map<std::string, fs::path> base;
      for (const char* n : {"qb.pak.xen", "qb.pab.xen", "qs.pak.xen", "qs_f.pak.xen", "qs_g.pak.xen", "qs_i.pak.xen",
                            "qs_s.pak.xen"})
        if (fs::exists(dir / n)) base[n] = dir / n;
      const auto out = RegisterSongs(
          songs, base, cache, cache / "orden.txt",
          [](size_t n) { std::cout << "copia de la partida (" << n << " nuevas)\n"; },
          [](const std::string& m) { std::cout << m << "\n"; }, argc > 5 ? fs::path(argv[5]) : fs::path(),
          [](const Bytes& f, int& w, int& h) {
            std::vector<uint8_t> out;
            if (uint8_t* px = stbi_load_from_memory(f.data(), static_cast<int>(f.size()), &w, &h, nullptr, 4)) {
              out.assign(px, px + size_t(w) * h * 4);
              stbi_image_free(px);
            }
            return out;
          });
      std::cout << out.size() << " archivos\n";
      return 0;
    }
    for (const auto& s : songs) {
      if (argc < 4 || s.id != argv[3]) continue;
      if (cmd == "edfx") std::cout << ObjectsToEdfx(s);
      if (cmd == "pak" && argc > 4) std::cout << BuildSongPak(s, argv[4]).string() << "\n";
      return 0;
    }
  } catch (const std::exception& e) {
    std::cout << "ERROR " << e.what() << "\n";
    return 1;
  }
  std::cout << "no encontrado\n";
  return 1;
}
