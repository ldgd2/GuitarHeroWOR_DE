// =============================================================================
// wt_ui.q - interfaz de la familia de World Tour sobre Warriors of Rock (temas ui/GH_*)
//
// Lo que va entre arrobas es un dato de la ficha del juego (tools/wt_ui/juegos/<id>.toml); lo rellena piezas.py al compilar.
//
// tools/port_gh_ui.py lo compila en el qb/ del tema; re-wor lo carga al
// arrancar solo si el mod esta activo (F1 > Mods). Este archivo no lleva nada del juego: los graficos y
// el escenario salen de la copia de World Tour del usuario (z_soundcheck convertido por el mismo script).
//
// Etapa 1: MENU PRINCIPAL como en World Tour.
//   - Escenario 3D z_soundcheck (multitud, altavoces, humo, luces) como fondo, igual que WT
//     (frontend_load_soundcheck). Va en el hueco de la zona Z_Screenshot de WoR (registrar una zona mas
//     cierra el juego en el splash). Se guarda la zona que tenia WoR y se vuelve a poner antes de entrar en
//     pantallas que necesitan escenario (lobby, carrera, partida rapida, mano a mano, online).
//   - El menu se dibuja en una textura del escenario (pantalla que baja: viewport + CreateViewportTextureOverride
//     sobre tex\zones\Sound_stage\Alpha_texture1.dds), como create_viewport_ui de WT.
//   - Opciones: las de WoR, con sus textos (qs del juego), definidas en frontend/menuPrincipal.txt del tema.
//   - Animacion de entrada de WT (z_soundcheck_UIAnimation: multitud, altavoces, pantalla) la primera vez.
// Ajustes en vivo (puente QB): re_wt_menu_enable, re_wt_text_scale.
// =============================================================================

int   re_wt_menu_enable = 1      // 0 = menu principal de WoR
int   re_wt_intro_done = 0       // la animacion de entrada de WT ya se vio
int   re_wt_zone_fresh = 0       // 1 = zona recien cargada, falta la secuencia de entrada de WT
int   re_wt_zone_swapped = 0     // 1 = z_soundcheck cargado por nosotros (hay que devolver la zona de WoR)
name  re_wt_prev_zone = none     // zona que tenia WoR antes del menu
float re_wt_text_scale = 1.0     // escala del texto de cada opcion (fuente de WoR)
// re_dbg_mark (de battle.q; re-wor lo escribe en el trace si el juego se cae): 9xx = este archivo

hook ui_create_mainmenu_spawned create_main_menu_elements destroy_main_menu Load_Venue

// funciones de WT que WoR no tiene (las llaman los scripts del escenario)
script KillMenuMusic
endscript

script SetShadowDirFromLight
endscript

// ------------------------------------------------------------------------------- escenario
script re_wt_load_soundcheck loadingscreen = 0
    Change re_dbg_mark = 910
    GetPakManCurrent map = zones
    if (<pak> = Z_Screenshot)
        return
    endif
    if ($re_wt_zone_swapped = 0)
        Change re_wt_prev_zone = <pak>
    endif
    if (<loadingscreen> = 1)
        create_loading_screen
    endif
    Change re_dbg_mark = 911
    re_wt_leave_zone
    SetPakManCurrentBlock map = zones pak = Z_Screenshot block_scripts = 1
    Change re_wt_zone_swapped = 1
    Change re_dbg_mark = 912
    // tools/wt_ui renombra los simbolos de zona de z_soundcheck a Z_Screenshot_* (NodeArray, cameras,
    // Init...). Por si el motor ya llamo a Init al cargarla, se paran sus scripts antes de llamarlo otra vez.
    KillSpawnedScript name = Z_Soundcheck_LightShow
    KillSpawnedScript name = Z_Soundcheck_Particles
    if ScriptExists Z_Screenshot_Setup
        Z_Screenshot_Setup
    endif
    if ScriptExists Z_Screenshot_Init
        Z_Screenshot_Init
    endif
    Change re_dbg_mark = 913
    // zona recien cargada: la animacion de entrada de WT se repite (sus objetos vuelven a la posicion inicial)
    Change re_wt_zone_fresh = 1
    Change re_dbg_mark = 915
endscript

// Camaras de los menus de WT (menu_cameras.txt: ui_mainmenu/options/game_mode/downloads_camera). Los submenus de
// WT se dibujan en la espalda de un rockero del escenario y la camara se acerca a el (0.35 s, como
// menu_camera_control_script de WT con ccam_domorph). Las pantallas eligen camara con `camara =` en su .txt.
name  re_wt_cam_target = principal
script re_wt_cam_params cam = principal
    switch <cam>
        case opciones
            return pos = @camaras.opciones.pos@ quat = @camaras.opciones.giro@
        case mano_a_mano
            return pos = @camaras.mano_a_mano.pos@ quat = @camaras.mano_a_mano.giro@
        case descargas
            return pos = @camaras.descargas.pos@ quat = @camaras.descargas.giro@
    endswitch
    return pos = @camaras.principal.pos@ quat = @camaras.principal.giro@
endscript

// Cambia la camara del menu. Si ya hay una nuestra puesta, se desliza hasta la nueva en 0,35 s con el fondo
// desenfocandose y el texto entra al llegar (menu_camera_control_script y ui_options_camera de WT); si no, corta.
name re_wt_cam_at = none         // camara nuestra puesta ahora (none: la tiene WoR o el escenario es nuevo)
name re_wt_cam_from = none       // de donde salio el ultimo movimiento (para repetirlo si WoR pone la suya encima)
float re_wt_cam_time = 0.35

script re_wt_cam_apply cam = principal again = 0
    if (<again> = 1)
        from = $re_wt_cam_from
    else
        from = $re_wt_cam_at
    endif
    if (<from> = none)
        from = <cam>
    endif
    Change re_wt_cam_from = <from>
    Change re_wt_cam_at = <cam>
    re_wt_cam_params cam = <cam>
    to_pos = <pos>
    to_quat = <quat>
    re_wt_cam_params cam = <from>
    KillSpawnedScript name = re_wt_cam_arrive
    KillCamAnim name = menu_view_cam
    if (<from> = <cam>)
        PlayIGCCam {
            id = cs_view_cam_id
            name = menu_view_cam
            viewport = bg_viewport
            LockTo = world
            Pos = <to_pos>
            Quat = <to_quat>
            FOV = 72.0
            Play_hold = 1
            interrupt_current
        }
        re_wt_cam_blur cam = <cam>
        return
    endif
    PlayIGCCam {
        id = cs_view_cam_id
        name = menu_view_cam
        viewport = bg_viewport
        LockTo = world
        Pos = <pos>
        Quat = <quat>
        FOV = 72.0
        Play_hold = 1
        interrupt_current
        ControlScript = re_wt_cam_slide
        params = { pos = <to_pos> quat = <to_quat> }
    }
    re_wt_cam_blur cam = viaje
    if ScreenElementExists id = viewport_root
        viewport_root :SE_SetProps alpha = 0.0
    endif
    SpawnScriptNow re_wt_cam_arrive params = { cam = <cam> }
endscript

script re_wt_cam_slide
    ccam_enablehandcam shakeenabled = false driftenabled = false
    ccam_domorph {
        LockTo = world
        screenoffset = (0.0, 0.0)
        motion = smooth
        FOV = 72.0
        Pos = <pos>
        Quat = <quat>
        time = $re_wt_cam_time
    }
    ccam_waitmorph
endscript

script re_wt_cam_arrive cam = principal
    Wait $re_wt_cam_time seconds ignoreslomo
    re_wt_cam_blur cam = <cam>
    if ScreenElementExists id = viewport_root
        viewport_root :SE_SetProps alpha = 1.0 time = 0.1
    endif
endscript

// desenfoque de WT: en viaje, al llegar a una espalda y ninguno en el menu principal. Los perfiles son de WoR.
script re_wt_cam_blur cam = principal
    if NOT ViewportExists id = bg_viewport
        return
    endif
    switch <cam>
        case principal
            fx = ($DOF_Off_tod_manager.screen_FX)
        case viaje
            fx = ($DOF_CloseUp02_tod_manager.screen_FX)
        default
            fx = ($DOF_UIblur_tod_manager.screen_FX)
    endswitch
    dof = (<fx> [ 0 ])
    if ScreenFX_FXInstanceExists viewport = bg_viewport name = Depth_of_Field__simplified_
        ScreenFX_UpdateFXInstanceParams viewport = bg_viewport <dof>
    else
        ScreenFX_AddFXInstance viewport = bg_viewport <dof>
    endif
endscript

// humo del frente (lo crea z_soundcheck_UIAnimation de WT solo en la animacion de entrada; al volver al menu
// se crea aqui). Necesita GP_FX_SoundCheck_FrontFog_01/02, que tools/wt_ui trae de WT a qb/.
script re_wt_front_fog
    DestroyParticlesByGroupID groupid = re_wt_fog
    GetUniqueCompositeObjectID preferredid = FrontFog_01
    CreateParticleSystem name = <uniqueid> pos = (-26.5936, -0.543919, 5.09667) params_script = $GP_FX_SoundCheck_FrontFog_01 groupid = re_wt_fog
    GetUniqueCompositeObjectID preferredid = FrontFog_02
    CreateParticleSystem name = <uniqueid> pos = (-28.3767, -0.543919, 3.8573) params_script = $GP_FX_SoundCheck_FrontFog_02 groupid = re_wt_fog
endscript

// postprocesado de pantalla de WT (Default_TOD_Manager de tod_profiles de WT: bloom fuerte, grano). WoR pone el
// suyo en create_main_menu (TOD_Proxim_Update_LightFX_Viewport en bg_viewport); este va despues.
float re_wt_bloom = 0.0          // bloom de WT (WT usa 5); 0 = no tocar el de WoR. Con 5 la pantalla dejo de dibujarse (2026-12-01): probar en vivo con qb.py
script re_wt_screen_fx
    if ($re_wt_bloom = 0)
        return
    endif
    b = $re_wt_bloom
    TOD_Proxim_Update_LightFX_Viewport viewport = bg_viewport time = 0 fxParam = {
        screen_FX = [
            {
                name = Bloom__simplified_
                scefName = Bloom__simplified_
                type = bloom2
                on = 1
                materialfilter = 1
                subtract = [ 0.2 0.2 0.2 1.0 ]
                colormodulate = [ <b> <b> <b> 15.0 ]
                saturation = 1.0
                Thickness = 40.0
                equation = eq2
            }
            {
                name = Noise_Lite
                scefName = Noise_Lite
                type = noise2
                on = 1
                intensity = 0.08
                color = [ 0.5 0.5 0.5 0.5 ]
                uv = [ 8.0 6.0 0.0 0.0 ]
            }
            {
                name = uberscreenfx
                scefName = uberscreenfx
                type = uberscreenfx
            }
        ]
    }
endscript

// limpieza del escenario actual antes de cambiarlo, como Load_Venue de WoR. Sin ella quedaban publico, luces y objetos
// apuntando a la zona descargada y el juego se cerraba al entrar en partida rapida (sub_82538610, 2026-12-02).
script re_wt_leave_zone
    LightShow_SetMapping clear
    destroy_crowd_models
    destroy_movie_viewport
    EngineCleanupLevel
endscript

// nada puede seguir usando las texturas ni los objetos del escenario de WT cuando se descarga
script re_wt_release_soundcheck
    re_wt_destroy_viewport_ui
    re_wt_kill_soundcheck_scripts
    KillSpawnedScript name = re_wt_keep_ui_visible
    KillSpawnedScript name = re_wt_shell_watch
    stop_cameracut
    KillSpawnedScript name = re_wt_cam_arrive
    KillCamAnim name = menu_view_cam
    Change re_wt_cam_at = none
    DestroyParticlesByGroupID groupid = re_wt_fog
    DestroyParticlesByGroupID groupid = zoneparticles
    Change re_wt_shell_on = 0
    Change re_wt_zone_swapped = 0
endscript

// cualquier pantalla de WoR que cargue su escenario pasa por aqui
script Load_Venue
    if ($re_wt_zone_swapped = 1)
        Change re_dbg_mark = 922
        re_wt_release_soundcheck
    endif
    re_orig_Load_Venue <...>
endscript

// devuelve el escenario de WoR (el de $current_level) antes de pantallas que cuentan con el
script re_wt_restore_zone
    if ($re_wt_zone_swapped = 0)
        return
    endif
    Change re_dbg_mark = 920
    create_loading_screen
    Load_Venue block_scripts = 1
    // los puntos del escenario (waypoints) no existen hasta unos fotogramas despues de cargar: sin esto el rockero de
    // "elegir personaje" quedaba en (0, 0, 0)
    Wait 10 gameframes
    destroy_loading_screen
    Change re_dbg_mark = 921
endscript

// scripts que lanza la animacion del escenario (z_soundcheck_UIAnimation / Z_soundcheck_Init)
script re_wt_kill_soundcheck_scripts
    KillSpawnedScript name = Z_Soundcheck_LightShow
    KillSpawnedScript name = Z_Soundcheck_Particles
    KillSpawnedScript name = z_soundcheck_door_move_left
    KillSpawnedScript name = z_soundcheck_door_move_right
    KillSpawnedScript name = Z_soundCheck_GHBoard_GH4logoMove
    KillSpawnedScript name = z_soundcheck_LeftCrowdMove
    KillSpawnedScript name = z_soundcheck_leftguyMove
    KillSpawnedScript name = z_soundcheck_MainCrowdMove
    KillSpawnedScript name = z_soundcheck_MidCrowdMove
    KillSpawnedScript name = z_soundcheck_MidFistMove
    KillSpawnedScript name = z_soundcheck_MidGirlMove
    KillSpawnedScript name = z_soundcheck_Move_restart
    KillSpawnedScript name = z_soundcheck_RightCrowdMove
    KillSpawnedScript name = z_soundcheck_RightguyMove
    KillSpawnedScript name = z_soundcheck_speakers_closed
    KillSpawnedScript name = z_soundcheck_speakers_move_right
    KillSpawnedScript name = z_soundcheck_speakers_opened
    KillSpawnedScript name = z_soundcheck_UIMainMove
endscript

// ------------------------------------------------------------------------------- menu en la pantalla 3D
// superficies del escenario donde WT dibuja menus (make_menu_frontend de WT: Screen = guitarist/drummer/bassist)
script re_wt_surface_texture surface = principal
    switch <surface>
        case guitarrista
            return texture = #@escenario.superficies.guitarrista@     // tex\zones\Sound_stage\Alpha_texture_guitarist.dds
        case bateria
            return texture = #@escenario.superficies.bateria@     // Alpha_texture_drummer.dds
        case bajista
            return texture = #@escenario.superficies.bajista@     // Alpha_texture_basist.dds
    endswitch
    return texture = #@escenario.superficies.principal@             // Alpha_texture1.dds (pantalla grande del menu principal)
endscript

script re_wt_create_viewport_ui surface = principal
    re_wt_destroy_viewport_ui
    re_wt_surface_texture surface = <surface>
    CreateViewport {
        priority = 6
        id = menu_viewport
        style = viewport_ui_texture
        has_ui = true
        has_ui_only = true
        no_resolve_depthstencilbuffer = true
    }
    setsearchallassetcontexts
    // tex\zones\Sound_stage\Alpha_texture1.dds en zones\z_screenshot\z_screenshot.tex (tools/wt_ui/zona.py renombra el pak)
    CreateViewportTextureOverride {
        id = menu_viewport_override
        viewportid = menu_viewport
        texture = <texture>
        texdict = #0x8430c172
    }
    setsearchallassetcontexts off
    CreateScreenElement {
        type = windowelement
        parent = root_window
        id = viewport_root
        viewport = menu_viewport
        dims = (1280, 720)
    }
    if ScriptIsRunning re_wt_cam_arrive
        viewport_root :SE_SetProps alpha = 0.0
    endif
endscript

script re_wt_destroy_viewport_ui
    Change re_wt_cur_surface = none
    if ScreenElementExists id = viewport_root
        viewport_root :Die
    endif
    if ViewportExists id = menu_viewport
        setsearchallassetcontexts
        DestroyViewportTextureOverride id = menu_viewport_override
        setsearchallassetcontexts off
        DestroyViewport id = menu_viewport
    endif
endscript

// estilo de una opcion (foco/sin foco): color, fuente y material del texto, como mainmenu_item_focus de WT
script re_wt_item_style id = none rgba = [ 200 200 200 250 ] font = fontgrid_title_a1 material = null
    if ($re_wt_fonts_loaded = 0)
        SetScreenElementProps id = { <id> child = text } rgba = <rgba>
        return
    endif
    // el material sys_<fuente>_sys_<fuente> de WT no existe en WoR: con el se dibujaban bloques negros (2026-12-01);
    // la fuente de fuego ya trae sus colores sin el
    if (<material> = null)
        SetScreenElementProps id = { <id> child = text } rgba = <rgba> font = <font>
    else
        SetScreenElementProps id = { <id> child = text } rgba = <rgba> font = <font> material = <material>
    endif
endscript

// una opcion: contenedor + texto, como add_mainmenu_item de WT. Lo llaman las pantallas generadas desde
// frontend/*.txt (tools/wt_ui/frontend.py): re_fe_<pantalla>_build / _choose / _focus / _unfocus.
script re_wt_add_item pos = (640, 100) text = w"" index = 0 choose = none focus = none unfocus = none font = fontgrid_title_a1 text_scale = 1.0 item_scale = (1.0, 1.0) rgba = [ 200 200 200 250 ]
    // fuentes de WT (pak/wt_frontend.pak): si no estan, la de WoR, para no dibujar con una fuente que no existe
    if NOT ($re_wt_cur_surface = principal)
        re_wt_frontend_item text = <text> handlers = [
            { focus re_wt_front_focus }
            { unfocus re_wt_front_unfocus }
            { pad_choose UI_SFX params = { menustate = generic uitype = select } }
            { pad_choose <choose> params = { index = <index> } }
            { pad_back re_wt_back }
        ]
        return
    endif
    if ($re_wt_fonts_loaded = 0)
        font = fontgrid_title_a1
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = current_menu
        pos = <pos>
        dims = (200, 50)
        child_anchor = [ center top ]
        scale = <item_scale>
        event_handlers = [
            { focus <focus> }
            { unfocus <unfocus> }
            { pad_choose UI_SFX params = { menustate = generic uitype = select } }
            // directo: generic_blocking_execute_script no llama al script si Is_ui_event_running (no entraba)
            { pad_choose <choose> params = { index = <index> } }
        ]
    }
    container_id = <id>
    CreateScreenElement {
        type = TextElement
        parent = <container_id>
        local_id = text
        font = <font>
        text = <text>
        scale = (<text_scale> * $re_wt_text_scale)
        rgba = <rgba>
        just = [ center center ]
    }
endscript

// ------------------------------------------------------------------------------- pantallas y submenus
// Todas las pantallas (frontend/*.txt) se dibujan en la misma pantalla 3D del escenario: cambiar de pantalla
// vacia current_menu y crea las opciones de la nueva (re_fe_build_screen, generado). El boton rojo vuelve al padre.
name re_wt_cur_screen = mainmenu

name re_wt_cur_surface = none
name re_wt_return_screen = mainmenu   // submenu al que se vuelve desde una pantalla de WoR

script re_wt_create_menu_container
    CreateScreenElement {
        type = vmenu
        parent = viewport_root
        id = current_menu
        dims = (1280, 720)
        just = [ left top ]
        pos = (0, 0)
        internal_just = [ center bottom ]
        event_handlers = [
            { pad_up generic_menu_up_or_down_sound params = { up } }
            { pad_down generic_menu_up_or_down_sound params = { down } }
            { pad_back re_wt_back }
        ]
        position_children = false
    }
endscript

script re_wt_show_screen screen = mainmenu focus = 1
    // la superficie pasa a ser nuestra: el vigilante de la pantalla de WoR que se cierra no debe borrarla
    Change re_wt_shell_owner = none
    Change re_wt_shell_on = 0
    destroy_friend_feed      // consejos y novedades de WoR: se quedaban encima al volver de la sala
    re_fe_view screen = <screen>
    if (<found> = 0)
        screen = mainmenu
        re_fe_view screen = mainmenu
    endif
    if NOT (<surface> = principal)
        re_wt_frontend_begin surface = <surface> cam = <cam>
    else
        if ((<surface> = $re_wt_cur_surface) AND ScreenElementExists id = current_menu)
            DestroyScreenElement id = current_menu preserve_parent
        else
            re_wt_create_viewport_ui surface = <surface>
            re_wt_create_menu_container
            Change re_wt_cur_surface = <surface>
        endif
        if NOT (<cam> = $re_wt_cam_target)
            Change re_wt_cam_target = <cam>
            re_wt_cam_apply cam = <cam>
        endif
    endif
    Change re_wt_cur_screen = <screen>
    re_fe_build_screen screen = <screen>
    if (<found> = 0)
        re_fe_build_screen screen = mainmenu
        Change re_wt_cur_screen = mainmenu
    endif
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

// titulo de la pantalla (arriba de la pantalla 3D); text = w"" lo quita
script re_wt_set_title text = w"" pos = (640, 60) font = fontgrid_title_a1
    if ScreenElementExists id = re_wt_title
        DestroyScreenElement id = re_wt_title
    endif
    if (<text> = w"")
        return
    endif
    if NOT ($re_wt_cur_surface = principal)
        re_wt_front_title_surface text = <text> surface = $re_wt_cur_surface
        return
    endif
    if ($re_wt_fonts_loaded = 0)
        font = fontgrid_title_a1
    endif
    CreateScreenElement {
        type = TextElement
        parent = viewport_root
        id = re_wt_title
        font = <font>
        text = <text>
        pos = <pos>
        scale = (1.3 * $re_wt_text_scale)
        rgba = [ 255 186 40 255 ]
        just = [ center center ]
    }
endscript

// ------------------------------------------------------------------------------- enganches de WoR
script create_main_menu_elements do_not_add_friend_feed = 0
    if ($re_wt_menu_enable = 0)
        re_orig_create_main_menu_elements <...>
        return
    endif
    if NOT ($invite_controller = -1)
        return
    endif
    Change re_dbg_mark = 930
    Change re_wt_cur_surface = none
    // opciones: frontend/*.txt del tema (qb/frontend_<pantalla>.qb.xen); se empieza en mainmenu
    re_wt_load_fonts
    // por una variable: `screen = $global` pasa una referencia, y guardada en re_wt_cur_screen cambiaba con la linea de
    // abajo (al volver de la sala, el submenu se creia el menu principal y "atras" no hacia nada, 2026-12-03)
    back_to = $re_wt_return_screen
    re_wt_show_screen screen = <back_to> focus = 0
    Change re_wt_return_screen = mainmenu
    Change re_dbg_mark = 931
endscript

script destroy_main_menu
    re_orig_destroy_main_menu <...>
    re_wt_destroy_viewport_ui
endscript

script ui_create_mainmenu_spawned selected_index = 0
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
    destroy_mainmenu_bg
    // escenario de WT (con pantalla de carga si hay que cargarlo)
    re_wt_load_soundcheck loadingscreen = 1
    // el menu raiz de WoR es 2D y deja el render 3D parado (sus submenus llaman a startrendering, y WT lo
    // llama en ui_mainmenu_intro_anim_out); sin esto el escenario y la pantalla del menu salen en negro
    startrendering
    if ($re_wt_zone_fresh = 1)
        Change re_wt_cam_at = none
    endif
    // la de la pantalla que se va a abrir: el menu principal o el submenu desde el que se salio
    back_to = $re_wt_return_screen
    re_fe_view screen = <back_to>
    Change re_wt_cam_target = <cam>
    re_wt_cam_apply cam = <cam>
    Change re_dbg_mark = 903
    // secuencia de WT (ui_create_mainmenu_intro_spawned): UIResetPos quita los objetos de apoyo (temp_blocker:
    // la barra negra del centro) y deja a la multitud fuera; UIanimationPre la coloca; UIAnimation la mete.
    // Los objetos de la zona tardan unos frames en existir: antes, UIResetPos no quitaba nada.
    if ($re_wt_zone_fresh = 1)
        Wait 3 gameframes
        if ScriptExists z_soundcheck_UIResetPos
            z_soundcheck_UIResetPos
        endif
        Wait 2 gameframes
        if ScriptExists z_soundcheck_UIanimationPre
            z_soundcheck_UIanimationPre
        endif
        Wait 0.1 seconds
    endif
    Change re_dbg_mark = 904
    fadetoblack off no_wait
    // siempre: al volver de una pantalla de WoR, current_menu aun es la lista de esa pantalla, que se esta cerrando
    create_main_menu_elements
    Change re_dbg_mark = 905
    create_main_menu
    re_wt_screen_fx
    if NOT ScriptIsRunning re_wt_cam_arrive
        now_at = $re_wt_cam_at
        re_wt_cam_blur cam = <now_at>
    endif
    Change re_dbg_mark = 906
    // WoR entra solo en el modo libre tras un rato en el menu; World Tour no
    KillSpawnedScript name = mainmenu_freeplay_timer
    KillSpawnedScript name = mainmenu_freeplay_timer_pause
    re_wt_update_helpers
    Change re_dbg_mark = 907
    if ($re_wt_zone_fresh = 1)
        Change re_wt_zone_fresh = 0
        Change re_wt_intro_done = 1
        if ScriptExists z_soundcheck_UIAnimation
            z_soundcheck_UIAnimation     // tambien crea el humo del frente
        endif
    endif
    Change re_dbg_mark = 908
    LaunchEvent type = focus target = current_menu data = { child_index = <selected_index> }
    destroy_loading_screen
    Change g_current_music_dsp_snapshot_setting = "game"
    KillSpawnedScript name = re_wt_keep_ui_visible
    SpawnScriptNow re_wt_keep_ui_visible
    Change re_dbg_mark = 902
endscript

// Tras cargar la zona con pantalla de carga la ventana raiz de la interfaz quedaba oculta: el menu (que existia, con
// sus 8 opciones) y la ayuda de botones no se dibujaban (2026-12-01; en vivo, unhide + alpha 1 en root_window lo
// arreglo). Se fuerza visible al terminar y durante unos segundos, por si la transicion de WoR la oculta despues.
script re_wt_keep_ui_visible
    begin
        if ScreenElementExists id = root_window
            SetScreenElementProps id = root_window unhide alpha = 1.0
        endif
        Wait 0.25 seconds
    repeat 16
endscript
