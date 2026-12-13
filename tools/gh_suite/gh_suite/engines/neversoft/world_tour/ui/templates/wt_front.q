// Como se dibuja una lista de opciones en World Tour: un cartel y las filas en la espalda de un rockero del escenario.
// Lo llaman wt_shell.q (menus de WoR) y wt_ui.q (submenus propios). Un juego con otro menu trae el suyo con los mismos
// nombres en juegos/<id>/wt_front.q.

float re_wt_shell_item_scale = 2.0    // add_menu_frontend_item de WT

// pantalla de WoR -> superficie y camara de WT (found = 0: la pantalla se queda con el aspecto de WoR)
script re_wt_shell_view screen_id = none
    switch <screen_id>
        case options_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = -15
        case options_gameplay_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_data_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_game_setup_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_progression_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case training_menu_id
            return found = 1 surface = bateria cam = mano_a_mano spacing = 0
        case hor_menu_id
            return found = 1 surface = bajista cam = descargas spacing = 0
        case art_gallery_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_videos_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case leaderboard_inst_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_help_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case help_index_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case re_gfx_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = -15
        case re_vis_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = -15
        case re_acc_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = -15
        case re_acc_new_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = -15
        case mainmenu_play_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case mainmenu_create_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
    endswitch
    return found = 0 surface = principal cam = principal spacing = 0
endscript

// make_menu_frontend de WT: crea cartel + lista en la superficie; current_menu pasa a ser la lista
script re_wt_frontend_begin surface = guitarrista cam = opciones spacing = 0 title = w"" exclusive = 0
    re_wt_create_viewport_ui surface = <surface>
    Change re_wt_cur_surface = <surface>
    if NOT ((<cam> = $re_wt_cam_at) and (<cam> = $re_wt_cam_target))
        Change re_wt_cam_target = <cam>
        re_wt_cam_apply cam = <cam>
    endif
    desc = "viewport_guitarist"
    if (<surface> = bateria)
        desc = "viewport_drummer"
    elseif (<surface> = bajista)
        desc = "viewport_bassist"
    endif
    CreateScreenElement {
        parent = viewport_root
        id = re_wt_front
        type = descinterface
        desc = <desc>
    }
    // solo las pantallas de WoR: en nuestros submenus vale cualquier mando, como en el menu principal
    if (<exclusive> = 1)
        SetScreenElementProps id = re_wt_front exclusive_device = ($primary_controller)
    endif
    if NOT (<title> = w"")
        re_wt_front_title_surface text = <title> surface = <surface>
    endif
    if re_wt_front :desc_resolvealias name = alias_body param = body_id
        GetScreenElementDims id = <body_id>
        CreateScreenElement {
            type = descinterface
            parent = <body_id>
            id = re_wt_front_menu
            desc = "menu_frontend"
            menu_dims = (((1.0, 0.0) * <width>) + ((0.0, 1.0) * <height>))
        }
        if re_wt_front_menu :desc_resolvealias name = alias_menu param = menu_id
            AssignAlias id = <menu_id> alias = current_menu
            SetScreenElementProps {
                id = current_menu
                event_handlers = [
                    { pad_up generic_menu_up_or_down_sound params = { up } }
                    { pad_down generic_menu_up_or_down_sound params = { down } }
                ]
                spacing_between = <spacing>
                internal_just = [ left center ]
            }
        endif
    endif
endscript

// tamano y color del cartel segun el rockero (make_menu_frontend de WT)
script re_wt_front_title_surface text = w"" surface = guitarrista
    switch <surface>
        case bateria
            re_wt_front_title text = <text> dims = (550.0, 200.0) rgba = [ 220 200 200 255 ]
        case bajista
            re_wt_front_title text = <text> dims = (600.0, 300.0) rgba = [ 195 70 75 255 ]
        default
            re_wt_front_title text = <text> dims = (550.0, 125.0) rgba = [ 195 70 75 255 ]
    endswitch
endscript

// cartel: letras sueltas de tamano alterno, como hace WT con split_text_into_menu
script re_wt_front_title text = w"" dims = (550.0, 125.0) rgba = [ 195 70 75 255 ]
    if NOT re_wt_front :desc_resolvealias name = alias_title_container param = title_id
        return
    endif
    font = fontgrid_text_A11_Large
    if ($re_wt_fonts_loaded = 0)
        font = fontgrid_title_a1
    endif
    split_text_into_menu {
        text = <text>
        dims = <dims>
        fit_major = #0x367b228a
        fit_minor = #0x367b228a
        text_params = {
            z_priority = 525.0
            rgba = <rgba>
            font = <font>
            use_shadow = true
            shadow_rgba = [ 0 0 0 255 ]
            shadow_offs = (-3.0, -3.0)
        }
        pos_anchor = [ center center ]
        just = [ center center ]
        internal_just = [ center center ]
        parent = <title_id>
        spacing_between = -10
        pos = (0.0, 15.0)
    }
    if (<text_element_array_size> < 1)
        return
    endif
    letter_scale = [ 1.8 1.5 1.2 1.5 ]
    s = 0
    i = 0
    begin
        SetScreenElementProps id = (<text_element_array> [ <i> ]) internal_scale = (<letter_scale> [ <s> ])
        s = (<s> + 1)
        if (<s> > 3)
            s = 0
        endif
        i = (<i> + 1)
    repeat <text_element_array_size>
endscript

// add_menu_frontend_item de WT. Devuelve item_id (la fila).
script re_wt_frontend_item text = w"" rgba = [ 100 88 71 255 ] handlers = [ ] pos = (0.0, 0.0)
    GetScreenElementDims id = current_menu
    s = $re_wt_shell_item_scale
    CreateScreenElement {
        type = descinterface
        parent = current_menu
        desc = "menu_item"
        autosizedims = false
        scale = <s>
        item_dims = (((1.0, 0.0) * (<width> / <s>)) + (0.0, 50.0))
        dims = (((1.0, 0.0) * (<width> / <s>)) + (0.0, 50.0))
        item_text = <text>
        text_rgba = <rgba>
        text_pos = <pos>
        text_internal_just = [ center center ]
        event_handlers = <handlers>
        tags = { rgba = <rgba> }
    }
    return item_id = <id>
endscript

// todas las filas puestas (los juegos con menu plano las reparten aqui)
script re_wt_front_done
endscript

// foco: letras en llamas (retail_menu_focus de WT); sin foco: marron de WT
script re_wt_front_focus
    Obj_GetID
    if <ObjID> :desc_resolvealias name = alias_text param = text_id
        if ($re_wt_fonts_loaded = 1)
            SetScreenElementProps id = <text_id> font = fontgrid_text_a6_fire rgba = [ 255 255 255 255 ]
        else
            SetScreenElementProps id = <text_id> rgba = [ 255 186 40 255 ]
        endif
    endif
endscript

script re_wt_front_unfocus
    Obj_GetID
    if <ObjID> :desc_resolvealias name = alias_text param = text_id
        if ($re_wt_fonts_loaded = 1)
            SetScreenElementProps id = <text_id> font = fontgrid_text_a6 rgba = [ 100 88 71 255 ]
        else
            SetScreenElementProps id = <text_id> rgba = [ 100 88 71 255 ]
        endif
    endif
endscript
