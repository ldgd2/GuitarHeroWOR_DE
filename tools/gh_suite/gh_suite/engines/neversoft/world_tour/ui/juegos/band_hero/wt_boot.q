// Entrada de Band Hero: el fondo del menu principal con animaciones y "pulsa un boton" en el sitio del aviso de guardado.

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
    re_wt_fondo_vivo id = mainmenu_background_image
    re_wt_visual base_name = "mainmenu"
    texts = [ w"PRESS ANY BUTTON TO PLAY" w"PULSA UN BOTÓN PARA TOCAR" w"APPUIE SUR UNE TOUCHE POUR JOUER" w"DRÜCK EINE TASTE ZUM SPIELEN" w"PREMI UN TASTO PER SUONARE" ]
    text = (<texts> [ ($re_lang_boot) ])
    CreateScreenElement {
        type = TextBlockElement
        parent = mainmenu_background_image
        id = re_wt_pulsa
        font = bh_title_a1
        text = <text>
        dims = (640.0, 80.0)
        pos = (1150.0, 330.0)
        just = [ right center ]
        internal_just = [ right center ]
        fit_width = #0xd87251d6
        fit_height = #0x044f94fb
        rgba = [ 225 225 225 255 ]
        z_priority = 30.0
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
