// CAPTURAS DE PANTALLA (tecla C). Toma la imagen del juego y la guarda como PNG sin perdida en
// <juego>/capturas/. Primero intenta la salida nativa del guest (CaptureGuestOutput del presenter,
// resolucion interna, sin menus); si el presenter no tiene frame disponible, captura la ventana
// directamente con BitBlt (lo que se ve en pantalla, a resolucion de ventana).
// La tecla se registra como bind "bind_screenshot" (CVAR de Keybinds: se puede cambiar en los
// ajustes o por config). El PNG se codifica con WIC (windowscodecs), el mismo metodo que usa
// tools/xfcplay para exportar imagenes.
#pragma once

namespace rex {
class Runtime;
}

namespace re_wor::de::screenshot {

// Registra la tecla (por defecto C) y deja listo el guardado. Llamar una vez tras el setup.
// native_window es el HWND de la ventana del juego (para la captura de respaldo).
void Install(rex::Runtime* runtime, void* native_window);

}  // namespace re_wor::de::screenshot
