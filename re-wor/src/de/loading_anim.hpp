#pragma once
// =============================================================================
// La pantalla de carga de un tema no se para mientras el juego carga.
//
// Mientras se cambia de escenario los scripts apagan el dibujado (si no, el juego se cierra) y a ratos el hilo del juego
// se queda dentro de la carga: el video se congela unos segundos y parece que el juego se ha colgado. El hilo de la
// ventana sigue pintando, asi que mientras tanto esta capa repite encima lo que se mueve del video.
//
// Un tema lo pide trayendo mods/ui/<tema>/carga/<prefijo>.png (los fotogramas en rejilla, transparentes donde el video
// no se mueve) y <prefijo>.txt: "x y ancho alto columnas fotogramas fps", en pixeles de 1280x720. Sus scripts ponen
// re_<prefijo>_loading_on = 1 (hay pantalla), re_<prefijo>_loading_video = 1 (el video ya se ve) y
// re_<prefijo>_loading_stop = 1 (dibujado apagado). Sin esos archivos no cambia nada.
// =============================================================================
#include <cstdint>

#include <rex/ui/imgui_dialog.h>

namespace re_wor::de::loading_anim {

// Hilo del juego, cada frame logico
void OnLogicFrame(uint8_t* base);

class LoadingAnimOverlay final : public rex::ui::ImGuiDialog {
 public:
  explicit LoadingAnimOverlay(rex::ui::ImGuiDrawer* drawer);

 protected:
  void OnDraw(ImGuiIO& io) override;
};

}  // namespace re_wor::de::loading_anim
