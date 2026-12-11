#pragma once
// Precargador unificado de mods al inicio de cada ejecucion (songs, venues, characters).
// Escanea una sola vez al arrancar Guitar Hero Warriors of Rock.exe y mantiene el catalogo en memoria.

#include <filesystem>
#include <string>
#include <vector>

namespace re_wor::mods {

struct PreloadedCharacter {
  std::string id;
  std::string label;
  std::filesystem::path dir;
};

struct PreloadedVenue {
  std::string id;
  std::string title;
  std::filesystem::path dir;
};

struct PreloadedUiTheme {
  std::string id;
  std::string title;
  std::filesystem::path dir;
};

struct PreloadCatalog {
  bool loaded = false;
  size_t song_count = 0;
  std::vector<PreloadedVenue> venues;
  std::vector<PreloadedCharacter> characters;
  std::vector<PreloadedUiTheme> ui_themes;
};

// Escanea mods/songs, mods/venues y mods/characters una sola vez al iniciar el juego.
void PreloadAllMods(const std::filesystem::path& mods_dir);

const PreloadCatalog& GetPreloadedMods();

}  // namespace re_wor::mods
