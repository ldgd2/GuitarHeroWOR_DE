// Estilos visuales (mods/shaders/<Juego>/shaders.toml): el post-proceso de otro juego de la saga sobre WoR.
// Se elige en Options > Graphics > Visual Style ([graphics] shaders de re_wor_de.toml; vacio = Warriors of Rock) y se
// aplica al momento. No se toca ningun archivo ni material del juego: native_fx.cpp ajusta los efectos de pantalla
// del motor (ScreenFX del viewport del escenario) y render_sandbox.cpp aplica la LUT del estilo en la pasada propia.
//
// shaders.toml:
//   nombre = "Band Hero"
//   [postproceso]
//   oclusion_ambiental = false   # el AO de WoR (oscurece la escena); GH5 y Band Hero no lo tienen
//   tonemap_wor = false          # la LUT de WoR (lut_default_dnc: satura y sube el contraste)
//   lut = "lut.png"              # opcional: LUT del juego, tira de 1024x32 (x = r + 32*b, y = g); sin ella, identidad
//   [momentos]                   # opcional: LUT segun el momento del lightshow (LightShow_SetParams mood = ...)
//   climax = "luts/super_saturated.png"   # intro prelude exposition tension climax resolution fallingaction
//   starpower = "luts/starpower.png"      # starpower blackout; los que no esten usan la LUT de arriba
//   fundido = 0.4                # segundos de transicion entre LUT
//   [luces]
//   saturacion = 1.07            # color de las luces de los snapshots de WoR (1 = como WoR, 0 = blancas)
//   intensidad = 0.69            # multiplica la intensidad (y la especular) de cada luz
#pragma once

#include <cstdint>
#include <filesystem>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace re_wor::de::shader_packs {

struct Style {
  std::string id;                  // carpeta ("" = Warriors of Rock)
  bool ambient_occlusion = true;   // dejar el AO de WoR
  bool wor_tonemap = true;         // dejar la LUT de WoR
  int lut_size = 0;                // 32 si hay LUT propia
  std::vector<uint8_t> lut_rgba;   // lut_size^3 texeles RGBA8, indice (b * n + g) * n + r
  std::vector<std::pair<uint32_t, std::vector<uint8_t>>> moods;   // {QBKey del mood, LUT del mismo tamano}
  float fade_s = 0.4f;
  std::string look;                // [postproceso] look: un look de mods/postfx como base (sh_default...)
  float light_saturation = 1.f;    // [luces] saturacion
  float light_intensity = 1.f;     // [luces] intensidad
  uint32_t version = 0;            // cambia con cada estilo cargado
};

// {carpeta, nombre a mostrar}: primero Warriors of Rock ("") y despues los estilos instalados validos
std::vector<std::pair<std::string, std::string>> List();
// Carpeta del estilo elegido, o vacia si es Warriors of Rock o ya no esta instalado
std::filesystem::path ActiveDir();
// Estilo elegido ahora mismo (se recarga cuando cambia la eleccion). Cualquier hilo.
std::shared_ptr<const Style> Current();
// Ultimo mood pedido al lightshow (QBKey; 0 = ninguno todavia). Lo escribe el gancho de LightShow_SetParams.
uint32_t CurrentMood();
// Fila Visual Style del menu Options > Graphics (re_shd_req / re_shd_text). Hilo del juego, cada frame logico.
void Tick(uint8_t* base);
// Lista de entradas de un pak que el juego va a registrar (sub_82400540): ajusta los bancos de luces (.snp).
void ScanPakEntries(uint8_t* base, uint32_t list);

}  // namespace re_wor::de::shader_packs
