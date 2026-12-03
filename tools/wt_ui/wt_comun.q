// Lo que comparten las partes del tema (menus, hud y setlist). Se carga con cualquiera de ellas y no envuelve nada de
// WoR: asi dos temas de juegos distintos pueden estar cargados a la vez, cada uno con su prefijo.

int re_wt_set_on = 0             // 1 = la lista de canciones de este tema esta abierta

// imagenes y fuentes del tema (pak/wt_frontend.pak). Se cargan una vez.
int re_wt_fonts_loaded = 0
int re_wt_use_wt_fonts = 1       // 0 = usar la fuente de WoR (si el pak diera problemas)
script re_wt_load_fonts
    if ($re_wt_use_wt_fonts = 0)
        return
    endif
    if ($re_wt_fonts_loaded = 1)
        return
    endif
    // comparte memoria con las canciones de mas de 9 MB: sin la ampliacion de sub_820D0430 (src/de/engine_fixes.cpp)
    // no caben las dos cosas y el juego se cierra al empezar la cancion
    Change re_dbg_mark = 950
    LoadPak "pak/wt_frontend.pak" heap = heap_global_pak
    Change re_wt_fonts_loaded = 1
    Change re_dbg_mark = 951
endscript
