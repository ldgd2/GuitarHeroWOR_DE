// =============================================================================
// Iconos de los juegos en la lista de canciones (icon/, ver src/mods/game_icons.hpp)
//
// Las categorias son las fuentes de gh_songlist, que re-wor completa al arrancar. Aqui solo se cargan sus imagenes
// (re_ico_<id>), una vez, la primera vez que se entra en la lista. Valen para cualquier tema.
// =============================================================================

int re_icons_loaded = 0

hook ui_init_songlist

script re_icons_load
    if ($re_icons_loaded = 1)
        return
    endif
    if NOT GlobalExists name = re_icons_pak
        return
    endif
    if ($re_icons_pak = 1)
        Change re_icons_loaded = 1
        LoadPak "pak/re_icons.pak" heap = heap_global_pak
    endif
endscript

script ui_init_songlist
    re_icons_load
    re_orig_ui_init_songlist <...>
endscript
