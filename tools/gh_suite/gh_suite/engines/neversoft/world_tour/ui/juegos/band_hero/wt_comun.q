// Lo que comparten las partes del tema (menus, hud y setlist): se carga con cualquiera de ellas y no envuelve nada de WoR.

int re_wt_fonts_loaded = 0

// imagenes del juego que no caben en los paks de WoR (pak/wt_frontend.pak -> pak/bh_frontend.pak). Se cargan una vez.
script re_wt_load_fonts
    if ($re_wt_fonts_loaded = 1)
        return
    endif
    Change re_dbg_mark = 950
    LoadPak "pak/wt_frontend.pak" heap = heap_global_pak
    Change re_wt_fonts_loaded = 1
    Change re_dbg_mark = 951
endscript

// Pone en marcha una animacion del juego (qb/bh_anim.qb.xen) sobre un alias de la pantalla. Si no esta, no pasa nada
script re_wt_anima
    if NOT ScreenElementExists id = <id>
        return
    endif
    if <id> :Desc_ResolveAlias name = <alias>
        if GotParam con
            RunScriptOnScreenElement id = <resolved_id> <que> params = <con>
        else
            RunScriptOnScreenElement id = <resolved_id> <que>
        endif
    endif
endscript

// Destellos de los titulos
script re_wt_brillos w = 50 maximo = 200
    re_wt_anima id = <id> alias = alias_diamondbling que = anim_bling_horizontal_sm con = { minwidth = <w> maxwidth = <maximo> maxtime = 0.5 }
    re_wt_anima id = <id> alias = alias_diamondbling2 que = anim_bling_horizontal_sm con = { minwidth = <w> maxwidth = <maximo> maxtime = 0.5 }
endscript
