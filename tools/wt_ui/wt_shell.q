// =============================================================================
// wt_shell.q - los menus de WoR dentro del cascaron de World Tour
//
// Los menus de lista de WoR (opciones, configuracion, cargar/guardar, compartir, lecciones, mis cosas) se montan
// todos igual: descinterface "mainmenu" + mainmenu_setup_physics_elements + mainmenu_setup_option por fila +
// main_menu_finalize. Aqui esos tres pasos crean la lista en la espalda de un rockero del escenario, con las
// plantillas de WT (uidesc_viewport_guitarist/drummer/bassist, uidesc_menu_frontend y uidesc_menu_item, sacadas de
// z_frontend.pak por tools/wt_ui) y como las rellena WT (make_menu_frontend / add_menu_frontend_item).
// La pantalla de WoR se crea igual pero invisible: sus estados, guardado y "atras" no cambian.
// =============================================================================

int  re_wt_shell = 1                  // 0 = menus de WoR con su aspecto
int  re_wt_shell_on = 0               // 1 = la pantalla que se esta montando va en el cascaron
name re_wt_shell_owner = none         // pantalla de WoR dibujada ahora en el cascaron
float re_wt_shell_item_scale = 2.0    // add_menu_frontend_item de WT

hook mainmenu_setup_physics_elements mainmenu_setup_option main_menu_finalize mainmenu_do_smart_arrow_logic
hook attempt_to_add_friend_feed reset_mainmenu_camera task_menu_default_anim_in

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

// ------------------------------------------------------------------------------- enganches
script mainmenu_setup_physics_elements
    re_orig_mainmenu_setup_physics_elements <...>
    Change re_wt_shell_on = 0
    if ($re_wt_shell = 0)
        return
    endif
    if ($re_wt_zone_swapped = 0)
        return
    endif
    re_wt_shell_view screen_id = <screen_id>
    if (<found> = 0)
        return
    endif
    Change re_dbg_mark = 960
    title = w""
    GetScreenElementProps id = <screen_id>
    if GotParam menu_header_text_text
        title = <menu_header_text_text>
    endif
    SetScreenElementProps id = <screen_id> alpha = 0.0
    re_wt_load_fonts
    re_wt_frontend_begin surface = <surface> cam = <cam> spacing = <spacing> title = <title> exclusive = 1
    Change re_wt_shell_on = 1
    Change re_wt_shell_owner = <screen_id>
    KillSpawnedScript name = re_wt_shell_watch
    SpawnScriptNow re_wt_shell_watch params = { screen_id = <screen_id> cam = <cam> }
    Change re_dbg_mark = 961
endscript

// cuando WoR destruye su pantalla, se quita la lista de la espalda. Los primeros frames se repone la camara: algunas
// pantallas de WoR ponen la suya al final de crearse (play_cameracut).
script re_wt_shell_watch screen_id = none cam = opciones
    n = 0
    begin
        if NOT ScreenElementExists id = <screen_id>
            break
        endif
        n = (<n> + 1)
        if (<n> = 3)
            re_wt_cam_apply cam = <cam> again = 1
        endif
        Wait 1 gameframe
    repeat
    Change re_wt_shell_on = 0
    if ($re_wt_shell_owner = <screen_id>)
        Change re_wt_shell_owner = none
        re_wt_destroy_viewport_ui
    endif
endscript

script mainmenu_setup_option
    if ($re_wt_shell_on = 0)
        re_orig_mainmenu_setup_option <...>
        return mainmenu_item_id = <mainmenu_item_id>
    endif
    re_wt_shell_option <...>
    return mainmenu_item_id = <item_id>
endscript

script re_wt_shell_option
    if GotParam menu_item
        menu_item_text = (($g_mainmenu_text).<menu_item>.menu_item_text)
    endif
    if GotParam blank_entry
        re_wt_frontend_item text = w""
        SetScreenElementProps id = <item_id> not_focusable
        <item_id> :Obj_SetIntegerTag tag_name = focusable integer_value = 0
        return item_id = <item_id>
    endif
    // ACTUALIZAR BIBLIOTECA vuelve a escanear las canciones y eso rompe la partida guardada: se ve pero no se elige
    if GotParam choose_script
        if (<choose_script> = ui_options_setlist_warning)
            not_focusable = 1
        endif
    endif
    if GotParam not_focusable
        re_wt_frontend_item text = <menu_item_text> rgba = [ 50 44 35 255 ]
        SetScreenElementProps id = <item_id> not_focusable
        <item_id> :Obj_SetIntegerTag tag_name = focusable integer_value = 0
        return item_id = <item_id>
    endif
    array = [
        { focus re_wt_front_focus }
        { unfocus re_wt_front_unfocus }
    ]
    if GotParam choose_state
        AddArrayElement array = <array> element = { pad_choose generic_blocking_execute_script params = { pad_script = generic_event_choose pad_params = { state = <choose_state> data = { <choose_params> } } } }
        AddArrayElement array = <array> element = { pad_choose UI_SFX params = { menustate = generic uitype = select } }
    elseif GotParam choose_script
        AddArrayElement array = <array> element = { pad_choose generic_blocking_execute_script params = { pad_script = <choose_script> pad_params = { <choose_params> } } }
        AddArrayElement array = <array> element = { pad_choose UI_SFX params = { menustate = generic uitype = select } }
    endif
    if GotParam back_state
        AddArrayElement array = <array> element = { pad_back generic_event_back params = { state = <back_state> } }
        AddArrayElement array = <array> element = { pad_back UI_SFX params = { menustate = generic uitype = back } }
    elseif GotParam back_script
        AddArrayElement array = <array> element = { pad_back <back_script> }
    else
        AddArrayElement array = <array> element = { pad_back generic_event_back }
    endif
    if GotParam additional_focus_script
        AddArrayElement array = <array> element = { focus <additional_focus_script> params = { <additional_focus_params> } }
    endif
    pos = (0.0, 0.0)
    if GotParam icon
        pos = (20.0, 0.0)
    endif
    re_wt_frontend_item text = <menu_item_text> handlers = <array> pos = <pos>
    <item_id> :Obj_SetIntegerTag tag_name = focusable integer_value = 1
    if GotParam icon
        CreateScreenElement {
            type = SpriteElement
            parent = <item_id>
            local_id = check
            texture = <icon>
            dims = (26.0, 26.0)
            pos = (0.0, 25.0)
            just = [ center center ]
            z_priority = 20
        }
    endif
    return item_id = <item_id>
endscript

script main_menu_finalize
    if ($re_wt_shell_on = 1)
        return
    endif
    re_orig_main_menu_finalize <...>
endscript

script mainmenu_do_smart_arrow_logic
    if ($re_wt_shell_on = 1)
        return
    endif
    re_orig_mainmenu_do_smart_arrow_logic <...>
endscript

// novedades de amigos: WT no las tiene
script attempt_to_add_friend_feed
    if ($re_wt_set_on = 1)
        return
    endif
    if ($re_wt_shell = 1)
        if ($re_wt_zone_swapped = 1)
            return
        endif
    endif
    re_orig_attempt_to_add_friend_feed <...>
endscript

script reset_mainmenu_camera
    if ($re_wt_shell = 1)
        if ($re_wt_zone_swapped = 1)
            return
        endif
    endif
    re_orig_reset_mainmenu_camera <...>
endscript

// Entrada de cada pantalla de WoR: oculta root_window y espera a que menu_camera_finished = 1, que pone el
// ControlScript de SU camara menu_view_cam. La nuestra usa ese nombre sin ese script: esperaba para siempre, el gestor
// quedaba ocupado (Is_ui_event_running) y al elegir una opcion se iba la seleccion y no pasaba nada (2026-12-02).
script task_menu_default_anim_in base_name = "none"
    if ($re_wt_shell = 1)
        // el menu principal entra aqui antes de que su escenario termine de cargar (re_wt_zone_swapped aun es 0)
        skip = $re_wt_zone_swapped
        if (<base_name> = "mainmenu")
            skip = $re_wt_menu_enable
        endif
        if (<skip> = 1)
            Change menu_camera_finished = 1
            Change generic_menu_block_input = 0
            SetScreenElementProps id = root_window alpha = 1.0
            SpawnScriptNow menu_soundevent_in params = { <...> }
            return
        endif
    endif
    re_orig_task_menu_default_anim_in <...>
endscript
