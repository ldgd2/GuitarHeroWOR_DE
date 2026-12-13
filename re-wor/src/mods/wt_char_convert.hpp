#pragma once
// Conversion en C++ de personajes de GHWT / GHWT:DE (.skin.xen y .tex.xen de PC) al formato de WoR (X360),
// para que el ejecutable importe mods de mods/characters/ sin depender de Python.

#include <cstdint>
#include <vector>

namespace re_wor::mods {

using Bytes = std::vector<uint8_t>;

// True si d es un .skin/.mdl de GHWT (X360/NXTools) sin convertir a WoR.
bool IsWtSkin(const Bytes& d);

// True si d es un .skin/.mdl ya en formato WoR.
bool IsWorSkin(const Bytes& d);

// Convierte una escena .skin.xen de GHWT (incluidos customs de PC/NXTools) a WoR. Devuelve {} si no es valida.
Bytes ConvertSkinWtToWor(const Bytes& wt);

// True si d es un .tex de PC (FACECAA7 con DDS dentro).
bool IsPcTex(const Bytes& d);

// Convierte un .tex de PC (DDS DXT1/DXT5/ARGB8888) a .tex de X360 (tiled + swapped) con tope max_size.
Bytes ConvertTexPcToX360(const Bytes& d, uint32_t max_size = 1024);

}  // namespace re_wor::mods
