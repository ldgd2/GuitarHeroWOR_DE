#pragma once
// Archivo virtual cas_pieces.pak.xen / cas_pieces.pab.xen en memoria.
// Lee los 611 MB base directo de assets/data/pak/archive/cas_pieces.pab.xen sin copiarlos en disco,
// y anexa al vuelo las piezas .skin.xen / .tex.xen desde mods/characters/.

#include <filesystem>
#include <memory>

namespace rex::filesystem {
class Device;
class Entry;
}  // namespace rex::filesystem

namespace re_wor::mods {

struct VirtualCasEntries {
  std::unique_ptr<rex::filesystem::Entry> pak_entry;
  std::unique_ptr<rex::filesystem::Entry> pab_entry;
};

VirtualCasEntries BuildVirtualCasEntries(rex::filesystem::Device* device,
                                         const std::filesystem::path& assets_dir,
                                         const std::filesystem::path& mods_dir,
                                         rex::filesystem::Entry* parent = nullptr);

}  // namespace re_wor::mods
