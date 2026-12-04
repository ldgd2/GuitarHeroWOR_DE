// El escenario 3D de los menus (z_soundcheck de cada juego): se carga en el hueco de la zona Z_Screenshot de WoR y se
// devuelve la de WoR antes de las pantallas que cuentan con ella. Lo usan el menu 3D de World Tour y la sala de banda.

int   re_wt_zone_fresh = 0       // 1 = zona recien cargada, falta la secuencia de entrada de WT
int   re_wt_zone_swapped = 0     // 1 = z_soundcheck cargado por nosotros (hay que devolver la zona de WoR)
name  re_wt_prev_zone = none     // zona que tenia WoR antes del menu

hook Load_Venue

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
