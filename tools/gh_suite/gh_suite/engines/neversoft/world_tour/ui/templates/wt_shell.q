// =============================================================================
// wt_shell.q - los menus de WoR dentro del cascaron de World Tour
//
// Los menus de lista de WoR (opciones, configuracion, cargar/guardar, compartir, lecciones, mis cosas) se montan
// todos igual: descinterface "mainmenu" + mainmenu_setup_physics_elements + mainmenu_setup_option por fila +
// main_menu_finalize. Aqui esos tres pasos crean la lista con wt_front.q: en la espalda de un rockero del escenario en
// World Tour, en una pantalla plana en los juegos que la tienen asi (re_wt_plano).
// La pantalla de WoR se crea igual pero invisible: sus estados, guardado y "atras" no cambian.
// =============================================================================

int  re_wt_shell = 1                  // 0 = menus de WoR con su aspecto
int  re_wt_shell_on = 0               // 1 = la pantalla que se esta montando va en el cascaron
name re_wt_shell_owner = none         // pantalla de WoR dibujada ahora en el cascaron
int  re_wt_plano = @menu.plano@                  // 1 = los menus de este juego no usan el escenario 3D

hook mainmenu_setup_physics_elements mainmenu_setup_option main_menu_finalize mainmenu_do_smart_arrow_logic
hook attempt_to_add_friend_feed reset_mainmenu_camera task_menu_default_anim_in

// ------------------------------------------------------------------------------- enganches
script mainmenu_setup_physics_elements
    re_orig_mainmenu_setup_physics_elements <...>
    Change re_wt_shell_on = 0
    if ($re_wt_shell = 0)
        return
    endif
    if (($re_wt_zone_swapped = 0) and ($re_wt_plano = 0))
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
        re_wt_front_done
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
        if ($re_wt_plano = 1)
            if GotParam menu
                if ((<menu> = main) or (<menu> = main_play) or (<menu> = main_generic))
                    return
                endif
            endif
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
        elseif (($re_wt_plano = 1) and ($re_wt_shell_on = 1))
            skip = 1        // su lista tapa el escenario: no hay camara que esperar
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
