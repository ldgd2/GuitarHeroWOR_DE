// =============================================================================
// Menu principal de los juegos con menu plano (Smash Hits, Van Halen, Metallica) sobre WoR. Sustituye a templates/wt_ui.q
// en los juegos cuyo estilo dice PLANTILLAS_DE = ("plano",).
//
// En estos juegos el menu es plano: no hay escenario ni camaras. Las opciones salen de frontend/*.txt, como en World Tour,
// y se dibujan con el wt_front.q del juego. El escenario (z_soundcheck) solo se usa en la sala de banda.
// =============================================================================

int re_wt_menu_enable = 1        // 0 = menu principal de WoR

hook ui_create_mainmenu_spawned create_main_menu_elements destroy_main_menu

// lo que usan los demas scripts de la familia y aqui no existe: las camaras del escenario
name re_wt_cam_target = principal
name re_wt_cam_at = none

script re_wt_cam_apply cam = principal again = 0
endscript

script re_wt_cam_arrive
endscript

name re_wt_cur_screen = mainmenu
name re_wt_cur_surface = none
name re_wt_return_screen = mainmenu   // submenu al que se vuelve desde una pantalla de WoR

script re_wt_destroy_viewport_ui
    Change re_wt_cur_surface = none
    if ScreenElementExists id = re_wt_front
        re_wt_front :Die
    endif
endscript

// una opcion de frontend/*.txt
script re_wt_add_item text = w"" index = 0 choose = none
    re_wt_frontend_item text = <text> handlers = [
        { focus re_wt_front_focus }
        { unfocus re_wt_front_unfocus }
        { pad_choose UI_SFX params = { menustate = generic uitype = select } }
        { pad_choose <choose> params = { index = <index> } }
    ]
endscript

// el color y la letra de las filas los pone wt_front.q
script re_wt_item_style
endscript

script re_wt_set_title text = w""
    if (<text> = w"")
        return
    endif
    if ($re_wt_front_main = 1)
        return
    endif
    re_wt_front_title_surface text = <text>
endscript

script re_wt_show_screen screen = mainmenu focus = 1
    // la lista pasa a ser nuestra: el vigilante de la pantalla de WoR que se cierra no debe borrarla
    Change re_wt_shell_owner = none
    Change re_wt_shell_on = 0
    destroy_friend_feed
    re_fe_view screen = <screen>
    if (<found> = 0)
        screen = mainmenu
        re_fe_view screen = mainmenu
    endif
    re_wt_frontend_begin surface = <surface>
    SetScreenElementProps id = current_menu event_handlers = [ { pad_back re_wt_back } ]
    Change re_wt_cur_screen = <screen>
    re_fe_build_screen screen = <screen>
    re_wt_front_done
    re_wt_update_helpers
    if (<focus> = 1)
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
endscript

// ------------------------------------------------------------------------------- enganches de WoR
script create_main_menu_elements do_not_add_friend_feed = 0
    if NOT ScriptExists re_fe_build_screen
        Change re_wt_menu_enable = 0
    endif
    if ($re_wt_menu_enable = 0)
        re_orig_create_main_menu_elements <...>
        return
    endif
    if NOT ($invite_controller = -1)
        return
    endif
    re_wt_load_fonts
    // por una variable: `screen = $global` pasa una referencia (ver LEEME.md)
    back_to = $re_wt_return_screen
    re_wt_show_screen screen = <back_to> focus = 0
    Change re_wt_return_screen = mainmenu
endscript

script destroy_main_menu
    re_orig_destroy_main_menu <...>
    re_wt_destroy_viewport_ui
endscript

script ui_create_mainmenu_spawned selected_index = 0
    if NOT ScriptExists re_fe_build_screen
        Change re_wt_menu_enable = 0
    endif
    if ($re_wt_menu_enable = 0)
        re_orig_ui_create_mainmenu_spawned <...>
        return
    endif
    if NOT ($invite_controller = -1)
        re_orig_ui_create_mainmenu_spawned <...>
        return
    endif
    Change re_dbg_mark = 901
    SetPlayerInfo 1 in_game = 0
    SetPlayerInfo 2 in_game = 0
    SetPlayerInfo 3 in_game = 0
    SetPlayerInfo 4 in_game = 0
    reset_stances_for_frontend
    setup_sessionfuncs
    NetSessionFunc func = live_settings_init
    NetSessionFunc obj = live_settings func = get_settings
    NetSessionFunc func = friends_init
    Change g_current_band = default_band
    if ScriptIsRunning handle_signin_changed
        PopUnsafeForShutdown context = gameplay type = unchecked
        return
    endif
    KillSpawnedScript name = persistent_band_cancel_lobby
    SpawnScriptNow persistent_band_cancel_lobby
    Change game_mode = quickplay
    NetSessionFunc func = removeallcontrollers
    clean_up_user_control_helpers
    Change re_dbg_mark = 903
    fadetoblack off no_wait
    // siempre: al volver de una pantalla de WoR, current_menu aun es la lista de esa pantalla, que se esta cerrando
    create_main_menu_elements
    destroy_mainmenu_bg
    Change re_dbg_mark = 905
    create_main_menu
    // WoR entra solo en el modo libre tras un rato en el menu; estos juegos no
    KillSpawnedScript name = mainmenu_freeplay_timer
    KillSpawnedScript name = mainmenu_freeplay_timer_pause
    re_wt_update_helpers
    LaunchEvent type = focus target = current_menu data = { child_index = <selected_index> }
    destroy_loading_screen
    Change g_current_music_dsp_snapshot_setting = "game"
    if ScreenElementExists id = root_window
        SetScreenElementProps id = root_window unhide alpha = 1.0
    endif
    Change re_dbg_mark = 902
endscript
