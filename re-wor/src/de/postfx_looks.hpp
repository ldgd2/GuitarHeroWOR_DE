#pragma once
// Looks de post-proceso de otros juegos de la saga (mods/postfx/*.toml, los exporta gh_suite screen_looks.py desde
// su scripts/engine/tod_profiles.qb): bright_sat, bloom, vineta, grano (noise2 y el noise antiguo) y las rayas y
// manchas de pelicula (inkblotch) de Metallica / Smash Hits, que Warriors of Rock no tiene.
//
// Quien los pide:
//   - una cancion, en su .edfx: `fx sh_metal_bw_grainy <ms> <dur> <intensidad>` (y claves fk para animarlo);
//   - una cancion convertida que llama a los scripts TOD_Proxim_Apply_* de Metallica / Smash Hits
//     (qb/postfx_looks.q los define y dejan el perfil en re_postfx_look);
//   - el estilo visual activo (mods/shaders/<estilo>/shaders.toml, [postproceso] look = "sh_default").
// Los pinta la pasada propia (render_sandbox.cpp). Se leen al arrancar y se recargan si cambia un archivo.
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace re_wor::de::postfx {

struct Look {
  std::string name;              // sh_metal_bw_grainy
  uint32_t profile = 0;          // clave del perfil original (Metal_BW_Grainy_tod_manager)
  // bright_sat: x' = mezclador * x, luego saturacion, contraste (alrededor de 0.5) y brillo
  bool bright_sat = false;
  float brightness = 1, contrast = 1, saturation = 1;
  float mix[3][3] = {{1, 0, 0}, {0, 1, 0}, {0, 0, 1}};
  float bloom = 0;               // intensidad del resplandor (0..1), de bloom2 colormodulate
  // vineta: radios desde el centro (0) al borde (1; la esquina ~1.41), color y opacidad
  float vig_alpha = 0, vig_inner = 0.5f, vig_outer = 1, vig_color[3] = {0, 0, 0};
  float grain = 0;               // noise2 / noise -> grano 0..1
  // inkblotch (rayas y manchas): colores rgba, segundos entre cambios, cuantas rayas y manchas
  bool ink = false;
  float scratch[4] = {0, 0, 0, 1}, blotch[4] = {0, 0, 0, 0.05f};
  float ink_interval = 0.08f, ink_scratches = 2, ink_blotches = 3;
};

using Looks = std::vector<Look>;

// Todos los looks cargados (se recargan si cambia un .toml de mods/postfx). Hilo seguro.
std::shared_ptr<const Looks> All();
const Look* Find(const Looks& all, const std::string& name);
const Look* FindProfile(const Looks& all, uint32_t profile_key);
// Hilo logico: mira re_postfx_look (scripts TOD_Proxim_Apply_*) y lo pone a none al cambiar de cancion.
void Tick(uint8_t* base);
// Perfil pedido por los scripts de la cancion (0 = ninguno)
uint32_t ScriptProfile();

}  // namespace re_wor::de::postfx
