// Lo que comparten las partes del tema (menus, hud y setlist): se carga con cualquiera de ellas y no envuelve nada de WoR.

int re_wt_fonts_loaded = 0

// imagenes del juego que no caben en los paks de WoR (pak/wt_frontend.pak). Se cargan una vez.
script re_wt_load_fonts
    if ($re_wt_fonts_loaded = 1)
        return
    endif
    Change re_dbg_mark = 950
    LoadPak "pak/wt_frontend.pak" heap = heap_global_pak
    Change re_wt_fonts_loaded = 1
    Change re_dbg_mark = 951
endscript

// Los temblores y brillos de los dibujos del juego: sus scripts (ui_shakey, ui_frazzmatazz...) siguen en WoR
script re_wt_anima
    if NOT ScreenElementExists id = <id>
        return
    endif
    if <id> :Desc_ResolveAlias name = <alias>
        RunScriptOnScreenElement id = <resolved_id> <que>
    endif
endscript
