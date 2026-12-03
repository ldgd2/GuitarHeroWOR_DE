// plugins/ui_skin_replacer/ui_skin_replacer.hpp
// Plugin de sustitucion de texturas y skins en tiempo real para re-wor.
// Intercepta las texturas y datos de dibujo en el pipeline nativo de la GPU
// y los reemplaza en vivo con los recursos de la carpeta mods/ui/<tema>/
#pragma once

#include <cstdint>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include <filesystem>

#include "nativegfx/device/draw_command.hpp"
#include "nativegfx/device/resolve_command.hpp"
#include "nativegfx/device/device_tracker.hpp"

namespace re_wor::plugins {

struct SkinTextureRecord {
  uint32_t key = 0;
  uint16_t width = 0;
  uint16_t height = 0;
  uint8_t format = 0;
  uint8_t category = 0; // 0=highway, 1=notes, 2=hud, 3=menus, 4=sprites
  std::vector<uint8_t> data;
};

class UiSkinReplacer final : public nativegfx::IDeviceEventListener {
 public:
  static UiSkinReplacer& Instance();

  void Initialize(const std::filesystem::path& theme_path);
  void Shutdown();

  bool IsActive() const { return active_; }
  const std::string& GetThemeName() const { return current_theme_; }

  // Intercepta los comandos de dibujo y reemplaza en tiempo real las texturas en la memoria del huésped
  void InterceptDraw(nativegfx::DrawCommand& cmd, uint8_t* guest_memory);

  // Implementacion de IDeviceEventListener
  void OnDraw(const nativegfx::DrawCommand& cmd) override {}
  void OnResolve(const nativegfx::ResolveCommand& cmd) override {}
  void OnSwap() override;

 private:
  UiSkinReplacer() = default;
  ~UiSkinReplacer() = default;

  bool LoadSkinPack(const std::filesystem::path& pack_path);

  bool active_ = false;
  std::string current_theme_;

  // Texturas maestras de reemplazo
  std::vector<SkinTextureRecord> highway_textures_;
  std::vector<SkinTextureRecord> note_textures_;
  std::vector<SkinTextureRecord> hud_textures_;
  std::vector<SkinTextureRecord> menu_textures_;
  std::vector<SkinTextureRecord> sprite_textures_;

  // Reemplazo rapido por tamano (width << 16 | height)
  std::unordered_map<uint32_t, std::vector<uint8_t>> dim_replacements_;

  // Direcciones fisicas ya parcheadas para evitar sobreescrituras redundantes
  std::unordered_set<uint32_t> patched_addresses_;
  uint32_t current_highway_idx_ = 0;
  uint32_t frame_count_ = 0;
};

}  // namespace re_wor::plugins
