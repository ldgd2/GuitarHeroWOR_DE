// plugins/ui_skin_replacer/ui_skin_replacer.cpp
#include "plugins/ui_skin_replacer/ui_skin_replacer.hpp"

#include <fstream>
#include <iostream>
#include <cstring>
#include "de/de_config.hpp"
#include "core/path_resolver.hpp"

namespace re_wor::plugins {

UiSkinReplacer& UiSkinReplacer::Instance() {
  static UiSkinReplacer s_instance;
  return s_instance;
}

bool UiSkinReplacer::LoadSkinPack(const std::filesystem::path& pack_path) {
  std::ifstream f(pack_path, std::ios::binary);
  if (!f.is_open()) return false;

  char magic[4] = {};
  f.read(magic, 4);
  if (std::memcmp(magic, "SKIN", 4) != 0) return false;

  uint32_t version = 0;
  f.read(reinterpret_cast<char*>(&version), 4);
  if (version != 1) return false;

  uint32_t count = 0;
  f.read(reinterpret_cast<char*>(&count), 4);

  highway_textures_.clear();
  note_textures_.clear();
  hud_textures_.clear();
  menu_textures_.clear();
  sprite_textures_.clear();
  dim_replacements_.clear();

  for (uint32_t i = 0; i < count; ++i) {
    SkinTextureRecord rec;
    f.read(reinterpret_cast<char*>(&rec.key), 4);
    f.read(reinterpret_cast<char*>(&rec.width), 2);
    f.read(reinterpret_cast<char*>(&rec.height), 2);
    f.read(reinterpret_cast<char*>(&rec.format), 1);
    f.read(reinterpret_cast<char*>(&rec.category), 1);
    uint32_t sz = 0;
    f.read(reinterpret_cast<char*>(&sz), 4);

    if (sz > 0 && sz <= 32 * 1024 * 1024) {
      rec.data.resize(sz);
      f.read(reinterpret_cast<char*>(rec.data.data()), sz);

      uint32_t dim_key = (static_cast<uint32_t>(rec.width) << 16) | rec.height;
      if (dim_replacements_.find(dim_key) == dim_replacements_.end()) {
        dim_replacements_[dim_key] = rec.data;
      }

      switch (rec.category) {
        case 0: highway_textures_.push_back(std::move(rec)); break;
        case 1: note_textures_.push_back(std::move(rec)); break;
        case 2: hud_textures_.push_back(std::move(rec)); break;
        case 3: menu_textures_.push_back(std::move(rec)); break;
        case 4: sprite_textures_.push_back(std::move(rec)); break;
        default: break;
      }
    }
  }

  std::cout << "[UiSkinReplacer] Paquete cargado exitosamente (" << count << " texturas: "
            << highway_textures_.size() << " highways, "
            << note_textures_.size() << " notas/gemas, "
            << hud_textures_.size() << " hud, "
            << menu_textures_.size() << " menus, "
            << sprite_textures_.size() << " sprites)\n";
  return true;
}

void UiSkinReplacer::Initialize(const std::filesystem::path& theme_path) {
  current_theme_ = theme_path.filename().string();
  if (current_theme_.empty()) {
    active_ = false;
    return;
  }

  std::vector<std::filesystem::path> candidates = {
      theme_path / "skin_pack.bin",
      theme_path.parent_path().parent_path() / "mods" / "ui" / current_theme_ / "skin_pack.bin",
      re_wor::core::get_base_directory() / "mods" / "ui" / current_theme_ / "skin_pack.bin",
      re_wor::core::get_base_directory().parent_path() / "mods" / "ui" / current_theme_ / "skin_pack.bin",
      std::filesystem::current_path() / "mods" / "ui" / current_theme_ / "skin_pack.bin",
      std::filesystem::current_path().parent_path() / "mods" / "ui" / current_theme_ / "skin_pack.bin"
  };

  for (const auto& pack_file : candidates) {
    if (std::filesystem::exists(pack_file)) {
      if (LoadSkinPack(pack_file)) {
        active_ = true;
        break;
      }
    }
  }

  if (active_) {
    nativegfx::DeviceTracker::Instance().AddListener(this);
    std::cout << "[UiSkinReplacer] Plugin activo y escuchando draws para tema: " << current_theme_ << std::endl;
  } else {
    std::cout << "[UiSkinReplacer] No se pudo activar el plugin para tema: " << current_theme_ << std::endl;
  }
}

void UiSkinReplacer::Shutdown() {
  nativegfx::DeviceTracker::Instance().RemoveListener(this);
  active_ = false;
  highway_textures_.clear();
  note_textures_.clear();
  hud_textures_.clear();
  menu_textures_.clear();
  sprite_textures_.clear();
  dim_replacements_.clear();
  patched_addresses_.clear();
}

void UiSkinReplacer::OnSwap() {
  ++frame_count_;
  // Si la cantidad de direcciones parcheadas crece demasiado entre canciones, liberar la cache
  if ((frame_count_ % 600) == 0 && patched_addresses_.size() > 2048) {
    patched_addresses_.clear();
  }
}

void UiSkinReplacer::InterceptDraw(nativegfx::DrawCommand& cmd, uint8_t* guest_memory) {
  if (!active_ || !guest_memory) return;

  constexpr uint32_t kMaxGuestPhys = 512u << 20;

  for (uint32_t i = 0; i < 32; ++i) {
    const auto& tex = cmd.state.bound_textures[i];
    if (tex.width == 0 || tex.height == 0) continue;

    uint32_t phys_addr = tex.guest_physical_address & 0x1FFFFFFF;
    if (phys_addr < 0x00010000 || phys_addr >= kMaxGuestPhys) continue;

    // Ya parcheada en esta sesion
    if (patched_addresses_.find(phys_addr) != patched_addresses_.end()) continue;

    // 1. Deteccion de Highway (512x1024 o 256x1024)
    if (tex.width == 512 && tex.height == 1024 && !highway_textures_.empty()) {
      const auto& hw = highway_textures_[current_highway_idx_ % highway_textures_.size()];
      if (phys_addr + hw.data.size() <= kMaxGuestPhys) {
        std::memcpy(guest_memory + phys_addr, hw.data.data(), hw.data.size());
        patched_addresses_.insert(phys_addr);
        std::cout << "[UiSkinReplacer] Highway de World Tour sustituida en RAM fisica: 0x" 
                  << std::hex << phys_addr << std::dec << "\n";
      }
      continue;
    }

    // 2. Deteccion de Fretboard base (1024x512)
    if (tex.width == 1024 && tex.height == 512) {
      uint32_t dim_key = (1024u << 16) | 512u;
      auto it = dim_replacements_.find(dim_key);
      if (it != dim_replacements_.end() && phys_addr + it->second.size() <= kMaxGuestPhys) {
        std::memcpy(guest_memory + phys_addr, it->second.data(), it->second.size());
        patched_addresses_.insert(phys_addr);
        std::cout << "[UiSkinReplacer] Fretboard de World Tour sustituido en RAM fisica: 0x"
                  << std::hex << phys_addr << std::dec << "\n";
      }
      continue;
    }

    // 3. Deteccion de Gemas / Notas (128x64)
    if (tex.width == 128 && tex.height == 64) {
      uint32_t dim_key = (128u << 16) | 64u;
      auto it = dim_replacements_.find(dim_key);
      if (it != dim_replacements_.end() && phys_addr + it->second.size() <= kMaxGuestPhys) {
        std::memcpy(guest_memory + phys_addr, it->second.data(), it->second.size());
        patched_addresses_.insert(phys_addr);
        std::cout << "[UiSkinReplacer] Gema de nota sustituida en RAM fisica: 0x"
                  << std::hex << phys_addr << std::dec << "\n";
      }
      continue;
    }

    // 4. Otras texturas por dimension registradas (HUD, menus, iconos)
    uint32_t dim_key = (static_cast<uint32_t>(tex.width) << 16) | tex.height;
    auto it = dim_replacements_.find(dim_key);
    if (it != dim_replacements_.end() && phys_addr + it->second.size() <= kMaxGuestPhys) {
      std::memcpy(guest_memory + phys_addr, it->second.data(), it->second.size());
      patched_addresses_.insert(phys_addr);
    }
  }
}

}  // namespace re_wor::plugins
