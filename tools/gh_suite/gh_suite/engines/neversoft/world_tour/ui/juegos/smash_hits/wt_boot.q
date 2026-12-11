// La entrada de Smash Hits (ui_boot_iis): los rayos rojos, el logotipo grande y "pulsa un boton". Como en World Tour, ocupa el
// sitio del aviso de guardado automatico de WoR; al aceptar sigue WoR. Sustituye a tools/wt_ui/wt_boot.q.

int re_wt_boot = 1

hook create_mainmenu_bg ui_create_save_icon_warning

// fondo de las pantallas de WoR que piden el de su menu (lecciones, avisos)
script create_mainmenu_bg z_priority = 0
    if ($re_wt_boot = 0)
        re_orig_create_mainmenu_bg <...>
        return
    endif
    if ScreenElementExists id = mainmenu_background_image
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
    re_wt_sprite parent = mainmenu_background_image texture = wt_bg_a pos = (640.0, 360.0) z = <z_priority>
    re_wt_sprite parent = mainmenu_background_image texture = wt_bg_b pos = (640.0, 360.0) z = (<z_priority> + 0.5)
    RunScriptOnScreenElement id = <id> re_wt_bg_swap
endscript

script ui_create_save_icon_warning
    re_orig_ui_create_save_icon_warning <...>
    if ($re_wt_boot = 0)
        return
    endif
    if NOT ScreenElementExists id = mainmenu_background_image
        return
    endif
    if ($re_wt_fonts_loaded = 0)
        return
    endif
    clean_up_user_control_helpers
    autosave_boot_message :SE_SetProps alpha = 0.0
    p = { device_num = <device_num> }
    autosave_boot_message :SE_SetProps event_handlers = [ { pad_start save_icon_warning_accept params = <p> } { pad_back save_icon_warning_accept params = <p> } { pad_option save_icon_warning_accept params = <p> } { pad_option2 save_icon_warning_accept params = <p> } { pad_l1 save_icon_warning_accept params = <p> } ]
    re_wt_sprite parent = mainmenu_background_image texture = wt_logo pos = (650.0, 330.0) dims = (1100.0, 550.0) z = 4.0
    texts = @idiomas.entrada@
    text = (<texts> [ ($re_lang_boot) ])
    CreateScreenElement {
        type = TextBlockElement
        parent = mainmenu_background_image
        font = fontgrid_text_a6
        text = <text>
        dims = (750.0, 60.0)
        pos = (640.0, 632.0)
        just = [ center center ]
        internal_just = [ center center ]
        rgba = [ 230 230 230 255 ]
        use_shadow = true
        shadow_rgba = [ 20 20 20 255 ]
        shadow_offs = (3.0, 3.0)
        fit_width = #0xd87251d6
        fit_height = #0x044f94fb
        z_priority = 5.0
    }
endscript
