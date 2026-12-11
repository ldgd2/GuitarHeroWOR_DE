// =============================================================================
// wt_lobby.q - la sala de banda de World Tour (ui_band_mode) sobre la de WoR
//
// La logica es la de WoR entera (band_lobby_*): jugadores, instrumentos, dificultad, en linea, guardado. Cambian:
//   - el escenario: z_soundcheck, con los cuatro rockeros en fila en z_Soundcheck_TRG_Waypoint_Player1..4_Start y la
//     camara ui_band_hub_camera de WT, en vez de una ventana por personaje sobre pergamino;
//   - la plantilla: band_lobby / band_lobby_viewport con el cuero, carteles y flechas de WT (tools/wt_ui/descs.py);
//   - las filas: mas a la vista (WoR ensena 3), marrones y la elegida en llamas.
// =============================================================================

int re_wt_lobby = 1        // 0 = sala de WoR (hay que quitar tambien data/pak/band_lobby.pak.xen del tema)
int re_wt_lobby_on = 0

hook ui_create_band_lobby ui_destroy_band_lobby band_lobby_play_viewport_camera band_lobby_update_submenu_scroll_bar
hook band_lobby_submenu_change_focus band_lobby_scroll_submenu ui_init_character_selection

script re_wt_lobby_camera
    KillSpawnedScript name = re_wt_cam_arrive
    Change re_wt_cam_at = none
    KillCamAnim name = modelview_view_cam
    KillCamAnim name = menu_view_cam
    PlayIGCCam {
        id = cs_view_cam_id
        name = menu_view_cam
        viewport = bg_viewport
        LockTo = world
        Pos = @camaras.sala.pos@
        Quat = @camaras.sala.giro@
        FOV = 72.0
        Play_hold = 1
        interrupt_current
    }
endscript

script ui_create_band_lobby
    if ($re_wt_lobby = 0)
        re_orig_ui_create_band_lobby <...>
        return
    endif
    Change re_dbg_mark = 970
    re_wt_load_fonts
    re_wt_destroy_viewport_ui
    destroy_friend_feed
    Change re_wt_lobby_on = 1
    re_wt_load_soundcheck loadingscreen = 1
    Change re_dbg_mark = 971
    re_orig_ui_create_band_lobby <...>
    Change re_dbg_mark = 972
    ScreenFX_ClearFXInstances viewport = bg_viewport
    re_wt_lobby_camera
    @sala.al_crear@
    destroy_loading_screen
    Change re_dbg_mark = 973
endscript

script ui_destroy_band_lobby
    Change re_wt_lobby_on = 0
    re_orig_ui_destroy_band_lobby <...>
endscript

// WoR: camara propia por recuadro y el personaje visible solo en ella. Aqui: a su sitio del escenario y visible siempre.
script band_lobby_play_viewport_camera viewport_index = 0
    if ($re_wt_lobby_on = 0)
        re_orig_band_lobby_play_viewport_camera <...>
        return
    endif
    FormatText checksumname = viewport "band_viewport_%i" i = <viewport_index>
    if ScreenElementExists id = <viewport>
        SetViewportProperties viewport = <viewport> active = false
        // hiddenlocal en su contenedor no lo oculta: se veia la textura sin dibujar (manchas verdes)
        SetScreenElementProps id = <viewport> alpha = 0.0 pos = (0.0, -2000.0)
    endif
    if NOT GotParam lock_to_target
        FormatText checksumname = submenu_data "band_lobby_submenu_data_%i" i = <viewport_index>
        GetPlayerInfo ($<submenu_data>.player) band_member out = lock_to_target
    endif
    if NOT ObjectExists id = <lock_to_target>
        return
    endif
    FormatText checksumname = node "z_Soundcheck_TRG_Waypoint_Player%i_Start" i = (<viewport_index> + 1)
    if DoesWayPointExist name = <node>
        GetWaypointPos name = <node>
        <lock_to_target> :Obj_SetPosition position = <pos>
        <lock_to_target> :Obj_SetOrientation dir = @sala.frente@     // de cara a la camara
    endif
    <lock_to_target> :Obj_SetVisibility all
endscript

// primera fila a la vista para que la elegida quede a la vista
script re_wt_lobby_top index = 0 count = 0
    top = (<index> - (@sala.filas@ / 2))
    if (<top> > (<count> - @sala.filas@))
        top = (<count> - @sala.filas@)
    endif
    if (<top> < 0)
        top = 0
    endif
    return top = <top>
endscript

script re_wt_lobby_row_style id = none on = 0
    ResolveScreenElementID id = { <id> child = text }
    if NOT ScreenElementExists id = <resolved_id>
        // fila de unirse (band_lobby_update_menu, menu join): un hmenu con el boton (su letra lleva el icono del mando)
        // y la frase; solo cambia la frase
        if NOT GetScreenElementChildren id = <id>
            return
        endif
        hm = (<children> [ 0 ])
        if NOT GetScreenElementChildren id = <hm>
            return
        endif
        GetArraySize <children>
        if (<array_size> < 2)
            return
        endif
        resolved_id = (<children> [ (<array_size> - 1) ])
    endif
    font = @sala.letra@
    if (<on> = 1)
        font = @sala.letra_foco@
        rgba = @sala.color_foco@
    else
        rgba = @colores.sala@
    endif
    if ($re_wt_fonts_loaded = 1)
        SetScreenElementProps id = <resolved_id> font = <font> rgba = <rgba>
    else
        SetScreenElementProps id = <resolved_id> rgba = <rgba>
    endif
endscript

// WoR la llama al terminar de crear las filas de un recuadro
script band_lobby_update_submenu_scroll_bar submenu_index = 0
    re_orig_band_lobby_update_submenu_scroll_bar <...>
    if ($re_wt_lobby_on = 0)
        return
    endif
    if NOT GetScreenElementChildren id = <vmenu>
        return
    endif
    GetArraySize <children>
    i = 0
    begin
        row = (<children> [ <i> ])
        if ScreenElementExists id = { <row> child = highlight_bar }
            DestroyScreenElement id = { <row> child = highlight_bar }
        endif
        if ScreenElementExists id = { <row> child = highlight_bar2 }
            DestroyScreenElement id = { <row> child = highlight_bar2 }
        endif
        if IsScreenElementInFocus id = <row>
            re_wt_lobby_row_style id = <row> on = 1
        else
            re_wt_lobby_row_style id = <row> on = 0
        endif
        i = (<i> + 1)
    repeat <array_size>
    FormatText checksumname = submenu_data "band_lobby_submenu_data_%d" d = <submenu_index>
    index = ($<submenu_data>.menu_indices [ 0 ])
    re_wt_lobby_top index = <index> count = <array_size>
    GetScreenElementProps id = <vmenu>
    x = (<pos> [ 0 ])
    SetScreenElementProps id = <vmenu> pos = (((1.0, 0.0) * <x>) - ((0.0, 1.0) * (<top> * $g_submenu_element_y)))
    @sala.al_actualizar@
endscript

script band_lobby_submenu_change_focus focus_type = focus
    re_orig_band_lobby_submenu_change_focus <...>
    if ($re_wt_lobby_on = 0)
        return
    endif
    Obj_GetID
    if (<focus_type> = focus)
        re_wt_lobby_row_style id = <ObjID> on = 1
    else
        re_wt_lobby_row_style id = <ObjID> on = 0
    endif
endscript

// como la de WoR, con mas filas a la vista
script band_lobby_scroll_submenu dir = down
    if ($re_wt_lobby_on = 0)
        re_orig_band_lobby_scroll_submenu <...>
        return
    endif
    Obj_GetID
    <ObjID> :menu_getselectedindex
    if NOT GetScreenElementChildren id = <ObjID>
        return
    endif
    GetArraySize <children>
    new = (<selected_index> + 1)
    if (<dir> = up)
        new = (<selected_index> - 1)
    endif
    if (<new> < 0)
        return
    endif
    if NOT (<new> < <array_size>)
        return
    endif
    if (<dir> = up)
        audio_ui_band_lobby_sfx_logic player_num = <player> up = 1
    else
        audio_ui_band_lobby_sfx_logic player_num = <player> down = 1
    endif
    LaunchEvent type = unfocus target = <ObjID>
    Wait 2 gameframes
    re_wt_lobby_top index = <new> count = <array_size>
    <ObjID> :se_setprops pos = ((0.0, -1.0) * (<top> * $g_submenu_element_y)) time = 0.1
    Wait 0.1 seconds
    if band_lobby_does_popup_exist
        return
    endif
    if ui_event_exists_in_stack above = "band_lobby" name = "band_lobby_popup"
        return
    endif
    if ScreenElementExists id = <ObjID>
        LaunchEvent type = focus target = <ObjID> data = { child_index = <new> }
    endif
endscript

// la pantalla de elegir personaje usa los puntos y la camara del escenario de WoR: antes de empezarla, no al crearla
// (asi el rockero salia hundido en el amplificador)
script ui_init_character_selection
    if ($re_wt_zone_swapped = 1)
        re_wt_restore_zone
    endif
    re_orig_ui_init_character_selection <...>
endscript
