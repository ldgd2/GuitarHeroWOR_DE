// =============================================================================
// Menu principal de Guitar Hero 5 sobre WoR.
//
// La pantalla es la plantilla "mainmenu" del propio juego (estilo.py): la lista se mueve por detras de una barra de luz
// fija. Las opciones salen de frontend/*.txt. Los submenus de WoR que usan la misma plantilla (opciones, lecciones,
// guardar...) se ven igual sin tocarlos: solo cambian como se monta la lista y el color de las filas.
// =============================================================================

int re_wt_menu_enable = 1        // 0 = menu principal de WoR
int re_wt_fila_i = 0

name re_wt_cur_screen = mainmenu
name re_wt_return_screen = mainmenu   // submenu al que se vuelve desde una pantalla de WoR

hook create_main_menu_elements mainmenu_setup_physics_elements mainmenu_setup_option mainmenu_do_smart_arrow_logic
hook mainmenu_item_focus mainmenu_item_unfocus create_mainmenu_bg attempt_to_add_friend_feed

// ------------------------------------------------------------------------------- lista de "mainmenu"
script mainmenu_setup_physics_elements
    re_wt_load_fonts
    create_2D_spring_system desc_id = <screen_id> num_springs = 2 stiffness = 50 rest_length = 1
    re_wt_anima id = <screen_id> alias = alias_skull_add_container que = ui_shakey
    re_wt_anima id = <screen_id> alias = alias_skull_add_container que = ui_frazzmatazz
    re_wt_anima id = <screen_id> alias = alias_logo_container que = ui_alphaflight
    if <screen_id> :Desc_ResolveAlias name = alias_mainmenu_up_arrow
        AssignAlias id = <resolved_id> alias = mainmenu_up_arrow
    endif
    if <screen_id> :Desc_ResolveAlias name = alias_mainmenu_down_arrow
        AssignAlias id = <resolved_id> alias = mainmenu_down_arrow
    endif
    if <screen_id> :Desc_ResolveAlias name = alias_mainmenu_vmenu
        AssignAlias id = <resolved_id> alias = current_menu
        current_menu :SetTags smooth_morph_time = 0.1
        current_menu :SE_SetProps event_handlers = [
            { pad_up mainmenu_pad_up }
            { pad_up SmoothMenuScroll params = { dir = -1 isvertical = true } }
            { pad_down SmoothMenuScroll params = { dir = 1 isvertical = true } }
            { pad_down mainmenu_pad_down }
            { menu_selection_changed UI_SFX params = { menustate = generic uitype = ScrollUp } }
        ]
    endif
endscript

// la lista da la vuelta: las flechas estan siempre
script mainmenu_do_smart_arrow_logic
endscript

script mainmenu_setup_option
    re_orig_mainmenu_setup_option <...>
    re_wt_fila id = <mainmenu_item_id>
    if NOT GotParam not_focusable
        <mainmenu_item_id> :SE_SetProps menurow_txt_item_rgba = ($menu_unfocus_color)
    endif
    return mainmenu_item_id = <mainmenu_item_id>
endscript

// a la derecha, como en el juego
script re_wt_fila
    <id> :SE_SetProps {
        just = [ right center ]
        menurow_just = [ right center ]
        menurow_internal_just = [ right center ]
        menurow_txt_item_internal_just = [ right center ]
    }
endscript

script mainmenu_item_focus time = 0.05
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_orig_mainmenu_item_focus <...>
    <id> :SE_SetProps menurow_scale = 1.5 menurow_txt_item_rgba = ($menu_focus_color) menurow_highlight_bar_alpha = 0.0 motion = ease_in time = <time>
endscript

script mainmenu_item_unfocus time = 0.05
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_orig_mainmenu_item_unfocus <...>
    <id> :SE_SetProps menurow_scale = 1.0 menurow_txt_item_rgba = ($menu_unfocus_color) menurow_highlight_bar_alpha = 0.0 motion = ease_in time = <time>
endscript

// novedades de amigos: el juego no las tiene
script attempt_to_add_friend_feed
endscript

script create_mainmenu_bg
    re_wt_load_fonts
    re_orig_create_mainmenu_bg <...>
endscript

// ------------------------------------------------------------------------------- menu principal
// una opcion de frontend/*.txt
script re_wt_add_item text = w"" ayuda = w"" index = 0 choose = none
    CreateScreenElement {
        type = DescInterface
        parent = current_menu
        desc = "menurow_txt_desc"
        autosizedims = true
        menurow_txt_item_text = <text>
        menurow_txt_item_font = fontgrid_title_a1
        menurow_txt_item_rgba = ($menu_unfocus_color)
        menurow_highlight_bar_alpha = 0.0
    }
    re_wt_fila id = <id>
    <id> :SetTags helper_text = <ayuda>
    <id> :Obj_SetIntegerTag tag_name = focusable integer_value = 1
    <id> :SE_SetProps event_handlers = [
        { focus re_wt_item_focus }
        { unfocus mainmenu_item_unfocus }
        { pad_choose UI_SFX params = { menustate = generic uitype = select } }
        { pad_choose <choose> params = { index = <index> } }
    ]
endscript

script re_wt_item_focus
    Obj_GetID
    id = <ObjID>
    <id> :GetSingleTag helper_text
    if GotParam helper_text
        mainmenu_id :SE_SetProps mainmenu_helper_text_text = <helper_text>
    endif
    <id> :SE_SetProps menurow_scale = 1.5 menurow_txt_item_rgba = ($menu_focus_color) motion = ease_in time = 0.05
endscript

script re_wt_item_style
endscript

script re_wt_set_title
endscript

script re_wt_restore_zone
endscript

script re_wt_show_screen screen = mainmenu focus = 1
    re_fe_view screen = <screen>
    if (<found> = 0)
        screen = mainmenu
    endif
    if ScreenElementExists id = mainmenu_id
        DestroyScreenElement id = mainmenu_id
    endif
    CreateScreenElement parent = root_window id = mainmenu_id type = DescInterface desc = "mainmenu" tags = { motd_id = none }
    mainmenu_setup_physics_elements screen_id = mainmenu_id
    Change re_wt_cur_screen = <screen>
    re_fe_build_screen screen = <screen>
    current_menu :SE_SetProps event_handlers = [ { pad_option2 main_menu_select_freeplay } { pad_back re_wt_back } ]
    main_menu_finalize
    set_focus_color
    set_unfocus_color
    if (<focus> = 1)
        re_wt_update_helpers
        LaunchEvent type = focus target = current_menu data = { child_index = 0 }
    endif
endscript

script re_wt_back
    re_fe_parent screen = $re_wt_cur_screen
    if (<parent> = none)
        return
    endif
    UI_SFX menustate = generic uitype = back
    re_wt_show_screen screen = <parent>
endscript

script re_wt_update_helpers
    clean_up_user_control_helpers
    add_user_control_helper text = qs(0xc18d5e76) button = green z = 100 all_buttons
    re_fe_parent screen = $re_wt_cur_screen
    if NOT (<parent> = none)
        add_user_control_helper text = qs(0xaf4d5dd2) button = red z = 100 all_buttons
    endif
    add_user_control_helper text = qs(0x8a778398) button = yellow z = 100 all_buttons
endscript

script create_main_menu_elements do_not_add_friend_feed = 0
    if ($re_wt_menu_enable = 0)
        re_orig_create_main_menu_elements <...>
        return
    endif
    if NOT ($invite_controller = -1)
        return
    endif
    re_wt_load_fonts
    back_to = $re_wt_return_screen
    re_wt_show_screen screen = <back_to> focus = 0
    Change re_wt_return_screen = mainmenu
endscript
