// =============================================================================
// wt_boot.q - la entrada de World Tour ("pulsa un boton para darle cana", ui_boot_iis) y su fondo rojo
//
// WoR no tiene esa pantalla: su entrada es el aviso de guardado automatico (ui_save_icon_warning). Aqui ese paso ensena el
// pulpo de WT parpadeando y acepta cualquier boton; lo que hace al aceptar es lo de WoR. Las demas pantallas que piden el
// fondo del menu de WoR (create_mainmenu_bg: lecciones, dialogos, avisos) reciben el mismo fondo, quieto.
// =============================================================================

int re_wt_boot = 1

hook create_mainmenu_bg ui_create_save_icon_warning ui_destroy_save_icon_warning

script re_wt_bg_flicker
    begin
        SE_SetProps alpha = 0.0 time = 0.0
        Wait 0.25 seconds
        SE_SetProps alpha = 1.0 time = 0.0
        Wait 0.4 seconds
    repeat
endscript

script create_mainmenu_bg z_priority = 0
    if ($re_wt_boot = 0)
        re_orig_create_mainmenu_bg <...>
        return
    endif
    if ScreenElementExists id = mainmenu_background_image
        if ScreenElementExists id = { mainmenu_background_image child = boot_press_text }
            DestroyScreenElement id = { mainmenu_background_image child = boot_press_text }
        endif
        return
    endif
    GetPakManCurrent map = ui_paks
    if (<pak> = songlist)
        re_orig_create_mainmenu_bg <...>
        return
    endif
    re_wt_load_fonts
    if ($re_wt_fonts_loaded = 0)
        re_orig_create_mainmenu_bg <...>
        return
    endif
    CreateScreenElement type = ContainerElement parent = root_window id = mainmenu_background_image pos = (0.0, 0.0) just = [ left top ] z_priority = <z_priority>
    CreateScreenElement {
        type = SpriteElement
        parent = mainmenu_background_image
        local_id = bg1
        texture = boot_copyright_bg_1
        pos = (0.0, 0.0)
        dims = (1280.0, 720.0)
        just = [ left top ]
        z_priority = <z_priority>
    }
    CreateScreenElement {
        type = SpriteElement
        parent = mainmenu_background_image
        local_id = bg2
        texture = boot_copyright_bg_2
        pos = (0.0, 0.0)
        dims = (1280.0, 720.0)
        just = [ left top ]
        z_priority = (<z_priority> + 0.5)
    }
endscript

script ui_create_save_icon_warning
    re_orig_ui_create_save_icon_warning <...>
    if ($re_wt_boot = 0)
        return
    endif
    if NOT ScreenElementExists id = { mainmenu_background_image child = bg2 }
        return
    endif
    RunScriptOnScreenElement id = { mainmenu_background_image child = bg2 } re_wt_bg_flicker
    clean_up_user_control_helpers
    autosave_boot_message :SE_SetProps alpha = 0.0
    p = { device_num = <device_num> }
    autosave_boot_message :SE_SetProps event_handlers = [ { pad_start save_icon_warning_accept params = <p> } { pad_back save_icon_warning_accept params = <p> } { pad_option save_icon_warning_accept params = <p> } { pad_option2 save_icon_warning_accept params = <p> } { pad_l1 save_icon_warning_accept params = <p> } ]
    texts = @idiomas.entrada@
    text = (<texts> [ ($re_lang_boot) ])
    CreateScreenElement {
        type = TextBlockElement
        parent = mainmenu_background_image
        local_id = boot_press_text
        font = fontgrid_text_a6
        text = <text>
        dims = (450.0, 240.0)
        pos = (755.0, 450.0)
        just = [ left top ]
        internal_just = [ center center ]
        rgba = [ 220 220 220 255 ]
        scale = 0.6
        fit_width = wrap
        fit_height = #0x044f94fb
        z_priority = 5.0
    }
endscript

script ui_destroy_save_icon_warning
    if ScreenElementExists id = { mainmenu_background_image child = boot_press_text }
        DestroyScreenElement id = { mainmenu_background_image child = boot_press_text }
    endif
    re_orig_ui_destroy_save_icon_warning <...>
endscript
