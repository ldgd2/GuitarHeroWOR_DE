// Sala de banda de Guitar Hero 5: el marco grande y los cuatro de los musicos tiemblan como en el juego.

hook ui_create_band_lobby make_character_selection_menu make_generic_menu

script ui_create_band_lobby
    re_wt_load_fonts
    re_orig_ui_create_band_lobby <...>
    re_wt_anima id = band_lobby_desc_id alias = alias_frame_anim que = ui_shakey
    // WoR los deja detras de su fondo, que tiene huecos; aqui van delante del panel oscuro del marco
    i = 0
    begin
        FormatText checksumname = viewport "band_viewport_%i" i = <i>
        if ScreenElementExists id = <viewport>
            SetScreenElementProps id = <viewport> z_priority = 1.5 dims = (220.0, 405.0) pos = (4.0, 0.0)
        endif
        i = (<i> + 1)
    repeat 4
endscript

script make_character_selection_menu
    re_wt_load_fonts
    re_orig_make_character_selection_menu <...>
    return <...>
endscript

script make_generic_menu
    re_wt_load_fonts
    re_orig_make_generic_menu <...>
    return <...>
endscript
