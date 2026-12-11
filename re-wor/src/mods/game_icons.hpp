#pragma once
// Juegos de los que salen las canciones: icon/juegos.toml y sus PNG, junto al ejecutable. Cada uno es una categoria de la
// lista de canciones con su icono; los temas no tienen los suyos, usan estos (re_ico_<id>).
// Sin dependencias del motor, como song_packages.
#include <filesystem>
#include <functional>
#include <string>
#include <vector>

#include "mods/qb_data.hpp"

namespace re_wor::mods {

struct GameInfo {
  std::string id, name;
  std::string wor;                                 // fuente de WoR que pone el titulo, ya traducido ("" = name)
  std::filesystem::path png;                       // "" = no tiene
  std::vector<std::string> keys;                   // nombre y alias, normalizados
};

// PNG -> RGBA; vacio si no se entiende
using DecodePng = std::function<std::vector<uint8_t>(const Bytes& file, int& w, int& h)>;

std::vector<GameInfo> ReadGames(const std::filesystem::path& icon_dir);

// El juego de una cancion segun su campo `game`. Si no esta, se anade a la lista.
const GameInfo& FindGame(std::vector<GameInfo>& games, const std::string& game, const std::filesystem::path& icon_dir);

// Nombre de la textura de un juego
std::string IconName(const GameInfo& g);

// Imagen del motor (DXT5 de 128x128) a partir de un RGBA de cualquier tamano: se ajusta sin deformar
Bytes BuildIconImage(const std::vector<uint8_t>& rgba, int w, int h);

// Pak con los iconos de los juegos. A los que no se pueden leer se les quita el png. Vacio = ninguno.
Bytes BuildIconPak(std::vector<GameInfo>& games, const DecodePng& decode, const std::function<void(const std::string&)>& log);

}  // namespace re_wor::mods
