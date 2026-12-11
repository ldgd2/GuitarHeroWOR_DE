// Entrada de Guitar Hero 5: el fondo de su menu y "pulsa un boton", en el sitio del aviso de guardado automatico de WoR.

hook ui_create_save_icon_warning

script ui_create_save_icon_warning
    re_wt_load_fonts
    re_orig_ui_create_save_icon_warning <...>
    if NOT ScreenElementExists id = mainmenu_background_image
        return
    endif
    clean_up_user_control_helpers
    autosave_boot_message :SE_SetProps alpha = 0.0
    p = { device_num = <device_num> }
    autosave_boot_message :SE_SetProps event_handlers = [ { pad_start save_icon_warning_accept params = <p> } { pad_back save_icon_warning_accept params = <p> } { pad_option save_icon_warning_accept params = <p> } { pad_option2 save_icon_warning_accept params = <p> } { pad_l1 save_icon_warning_accept params = <p> } ]
    mainmenu_background_image :SE_SetProps mainmenu_helper_text_text = w""
    re_wt_anima id = mainmenu_background_image alias = alias_skull_add_container que = ui_shakey
    re_wt_anima id = mainmenu_background_image alias = alias_skull_add_container que = ui_frazzmatazz
    re_wt_anima id = mainmenu_background_image alias = alias_logo_container que = ui_alphaflight
    texts = [ w"PRESS ANY BUTTON TO ROCK" w"PULSA UN BOTÓN PARA ROCKEAR" w"APPUIE SUR UNE TOUCHE POUR JOUER" w"DRÜCK EINE TASTE UND ROCK LOS" w"PREMI UN TASTO PER SUONARE" ]
    text = (<texts> [ ($re_lang_boot) ])
    CreateScreenElement {
        type = TextBlockElement
        parent = mainmenu_background_image
        id = re_wt_pulsa
        font = fontgrid_title_a1
        text = <text>
        dims = (600.0, 90.0)
        pos = (392.0, 430.0)
        just = [ center center ]
        internal_just = [ center center ]
        fit_width = #0xd87251d6
        fit_height = #0x044f94fb
        rgba = [ 255 193 50 255 ]
        use_shadow = true
        shadow_rgba = [ 0 0 0 255 ]
        shadow_offs = (3.0, 3.0)
        z_priority = 20.0
    }
    RunScriptOnScreenElement id = <id> re_wt_pulsa_luz
endscript

script re_wt_pulsa_luz
    SetScriptCannotPause
    begin
        SE_SetProps alpha = 0.45 time = 0.8 ignoreslomo
        Wait 0.8 seconds ignoreslomo
        SE_SetProps alpha = 1.0 time = 0.8 ignoreslomo
        Wait 0.8 seconds ignoreslomo
    repeat
endscript
