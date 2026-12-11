// =============================================================================
// Menu principal de Band Hero sobre WoR.
//
// La pantalla es la plantilla "mainmenu" de Band Hero (estilo.py): la lista se mueve por detras de la barra de luz.
// Las opciones salen de frontend/menuPrincipal.txt.
// =============================================================================

int re_wt_menu_enable = 1        // 0 = menu principal de WoR
int re_wt_fila_i = 0

name re_wt_cur_screen = mainmenu
name re_wt_return_screen = mainmenu   // submenu al que se vuelve desde una pantalla de WoR

hook create_main_menu_elements mainmenu_setup_physics_elements mainmenu_setup_option mainmenu_do_smart_arrow_logic
hook mainmenu_item_focus mainmenu_item_unfocus create_mainmenu_bg attempt_to_add_friend_feed
hook ui_additional_create ui_shakey ui_shakey_02

// en Band Hero no tiembla nada: estos dos estan vacios
script ui_shakey
endscript

script ui_shakey_02
endscript

// ------------------------------------------------------------------------------- dibujo vivo de los fondos
// Cada pantalla dice que visualizador lleva. Los de Band Hero en las suyas; las demas, lo que diga WoR
int re_wt_visual_listo = 0

script ui_additional_create
    re_orig_ui_additional_create <...>
    re_wt_visual base_name = <base_name>
endscript

script re_wt_visual
    if NOT GotParam base_name
        return
    endif
    re_wt_load_fonts
    preset = none
    if (<base_name> = "band_lobby")
        preset = TB_UI_Band_Lobby_4
    elseif (<base_name> = "pausemenu")
        preset = TB_UI_Mainmenu_Pause_A
    elseif (<base_name> = "mainmenu")
        preset = TB_UI_Mainmenu
    elseif (<base_name> = "options")
        preset = TB_UI_Mainmenu
    elseif (<base_name> = "game_rules")
        preset = TB_UI_Mainmenu
    endif
    if (<preset> = none)
        return
    endif
    if ($re_wt_visual_listo = 0)
        Change re_wt_visual_listo = 1
        CreateMaterial {
            name = TB_Mat_Mainstar1_Blend
            template = ImmediateMode
            technique = _2D_Col_Tex_NoViewport
            BlendMode = Blend
            materialprops = [ { name = m_samp0 textureproperty = #0x799ce556 } ]
            texdicts = [ bh_visual_tex ]
        }
        CreateMaterial {
            name = TB_Mat_Mainstar2_Blend
            template = ImmediateMode
            technique = _2D_Col_Tex_NoViewport
            BlendMode = Blend
            materialprops = [ { name = m_samp0 textureproperty = #0x3e3c9f86 } ]
            texdicts = [ bh_visual_tex ]
        }
    endif
    maybe_create_ui_visualizer preset = <preset>
endscript

// la barra de luz corre sin parar y un brillo la cruza
script re_wt_fondo_vivo
    if <id> :Desc_ResolveAlias name = alias_grad_bar_overlay1
        RunScriptOnScreenElement id = <resolved_id> anim_1280_loop_L params = { time = 30.0 startpos = (0.0, 0.0) }
    endif
    re_wt_anima id = <id> alias = alias_gleam que = ui_anim_gleam
endscript

// ------------------------------------------------------------------------------- lista de "mainmenu"
script mainmenu_setup_physics_elements
    re_wt_load_fonts
    create_2D_spring_system desc_id = <screen_id> num_springs = 2 stiffness = 50 rest_length = 1
    re_wt_fondo_vivo id = <screen_id>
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
        re_wt_apagada id = <mainmenu_item_id>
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
    re_wt_encendida id = <id>
endscript

script mainmenu_item_unfocus time = 0.05
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_orig_mainmenu_item_unfocus <...>
    re_wt_apagada id = <id>
endscript

// la opcion elegida: letra de bombillas, crece y le pasa un brillo. Las demas: letra fina morada
script re_wt_encendida
    <id> :SE_SetProps menurow_txt_item_char_spacing = 0 menurow_txt_item_font = bh_title_a1 menurow_txt_item_rgba = [ 225 225 225 255 ] menurow_highlight_bar_alpha = 0.0
    // crece la fila entera, no solo su texto: asi la lista aparta a las de al lado (en Band Hero lo hace
    // desc_refreshcontentdims, pero con la fila de WoR esa orden la deja de 3000 de alto y desaparece la lista)
    <id> :SE_SetProps menurow_scale = 1.0 scale = 1.0
    <id> :SE_SetProps scale = 1.8 time = 0.1 motion = ease_in
    RunScriptOnScreenElement id = <id> ui_anim_gleam params = { rep = 3 }
endscript

script re_wt_apagada
    <id> :SE_SetProps menurow_txt_item_char_spacing = 6 menurow_txt_item_font = fontgrid_text_a1 menurow_txt_item_rgba = [ 100 84 164 255 ] menurow_highlight_bar_alpha = 0.0
    <id> :SE_SetProps menurow_scale = 1.0 scale = 1.0 time = 0.1 motion = ease_in
endscript

// novedades de amigos: el juego no las tiene
script attempt_to_add_friend_feed
endscript

script create_mainmenu_bg
    re_wt_load_fonts
    re_orig_create_mainmenu_bg <...>
endscript

// ------------------------------------------------------------------------------- menu principal
script re_wt_add_item text = w"" ayuda = w"" index = 0 choose = none
    CreateScreenElement {
        type = DescInterface
        parent = current_menu
        desc = "menurow_txt_desc"
        autosizedims = true
        menurow_txt_item_text = <text>
        menurow_highlight_bar_alpha = 0.0
    }
    re_wt_fila id = <id>
    re_wt_apagada id = <id>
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
    re_wt_encendida id = <id>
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
