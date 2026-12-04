#pragma once
// Interno de song_packages: traduccion de data.q (ver song_objects.cpp)
#include <string>

#include "mods/song_packages.hpp"

namespace re_wor::mods {
// Ruta del modelo i de la cancion tal como la pide el motor (sin el "models\" del pak)
std::string ModelAsset(const SongPackage& s, size_t i, const std::string& ext);
}  // namespace re_wor::mods
