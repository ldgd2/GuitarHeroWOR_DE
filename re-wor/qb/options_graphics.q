// =============================================================================
// Options > Graphics: opciones graficas de PC dentro del menu de opciones del juego.
//
// Se compila con tools/qbc.py (CMake lo hace al compilar re-wor) y re-wor lo registra al arrancar.
// Cada opcion es una global entera re_gfx_v<N>; re-wor (gfx_options.cpp, SyncGameMenu) la lee, la
// guarda en [graphics] de re_wor_de.toml y aplica al momento lo que se puede aplicar en caliente.
// El orden de las opciones es el mismo que en SyncGameMenu: si se cambia aqui, se cambia alli.
// =============================================================================

// Los originales pasan a llamarse re_orig_<nombre>:
//  - ui_create_options: el menu de opciones, al que se anade la entrada Graphics.
//  - options_facebook: la pantalla de Facebook (servicio cerrado) presta su estado de interfaz a la
//    pantalla Graphics. Solo cuando la abre la entrada Graphics (re_gfx_active = 1); si no, se comporta
//    como siempre. Asi la pantalla usa la pila de menus del juego (atras, sonidos, ayuda) sin registrar
//    un estado nuevo en el motor.
hook ui_create_options ui_create_options_facebook ui_destroy_options_facebook ui_return_options_facebook

int re_gfx_v0 = 2       // preset
int re_gfx_v1 = 0       // API grafica
int re_gfx_v2 = 0       // resolucion
int re_gfx_v3 = 0       // modo de pantalla
int re_gfx_v4 = 0       // frecuencia (FPS del juego)
int re_gfx_v5 = 0       // VSync del monitor
int re_gfx_v6 = 0       // contador de FPS (0 no, 1 si, 2 detallado)
int re_gfx_v7 = 2       // antialiasing (0 no, 1 FXAA, 2 MSAA 2x, 3 ambos)
int re_gfx_v8 = 3       // filtrado de texturas
int re_gfx_v9 = 1       // post-proceso
int re_gfx_v10 = 0      // bloom
int re_gfx_v11 = 0      // glow
int re_gfx_v12 = 0      // blur
int re_gfx_v13 = 1      // entradas de famosos (qb/entradas.q): 0 no, 1 si
int re_gfx_v14 = 5      // contraste
int re_gfx_v15 = 5      // saturacion
int re_gfx_v16 = 0      // vineta
int re_gfx_v17 = 0      // grano
int re_gfx_v18 = 3      // publico (0 ninguno .. 3 original)
int re_gfx_v19 = 0      // humo y niebla (0 optimizado .. 3 ultra)
// fila 20, Visual Style: no es una global entera; re-wor (src/de/shader_packs.cpp) escribe el nombre del estilo
int re_shd_req = 0      // 1 anterior, 2 siguiente (re-wor la devuelve a 0)
string re_shd_text = "Warriors of Rock                                               "
int re_gfx_active = 0  // 1 = el estado de options_facebook muestra la pantalla Graphics
int re_gfx_reset = 0   // 1 = valores por defecto (re-wor lo vuelve a 0)
int re_gfx_pending = 0 // 1 = hay cambios que se aplican al reiniciar (lo escribe re-wor)
int re_gfx_confirm_wait = 0 // 1 = se esta probando una resolucion (re-wor muestra el aviso con la cuenta atras)
int re_gfx_confirm = 0 // 1 = mantener la resolucion probada, 2 = volver a la anterior (lo lee re-wor)
int re_gfx_redraw = 0  // 1 = re-wor cambio valores (p. ej. al elegir un preset): repintar las filas
int re_gfx_popup_shown = 0 // 1 = ya se aviso del reinicio en esta visita a la pantalla
int re_lang = 0        // idioma elegido: 0 English, 1 Espanol, 2 Francais, 3 Deutsch, 4 Italiano (re-wor lo guarda)
int re_lang_boot = 0   // idioma con el que arranco el juego (lo escribe re-wor)
int re_lang_popup_shown = 0

// ---------------------------------------------------------------- menu de opciones: nueva entrada
// nombres de las opciones propias en el idioma del juego (en, es, fr, de, it); en mayusculas, como las de WoR
script re_opt_label which = controls
    switch <which>
        case graphics
            list = [ w"GRAPHICS" w"GRÁFICOS" w"GRAPHISMES" w"GRAFIK" w"GRAFICA" ]
        case visual
            list = [ w"VISUAL" w"VISUAL" w"VISUEL" w"OPTIK" w"ASPETTO" ]
        case language
            list = [ w"LANGUAGE" w"IDIOMA" w"LANGUE" w"SPRACHE" w"LINGUA" ]
        default
            list = [ w"CONTROLS" w"CONTROLES" w"COMMANDES" w"STEUERUNG" w"COMANDI" ]
    endswitch
    FormatText textname = text w"%t" t = (<list> [ ($re_lang_boot) ])
    return text = <text>
endscript

script ui_create_options
    Change re_gfx_active = 0
    Change re_lang_popup_shown = 0
    re_orig_ui_create_options <...>
    if ScreenElementExists id = options_menu_id
        // Controls: teclados, mandos y microfonos por jugador (qb/controls.q)
        re_opt_label which = controls
        mainmenu_setup_option {
            choose_script = re_ctl_open
            back_script = ui_options_pad_back_script
            menu_item_text = <text>
            screen_id = options_menu_id
            helper_text = qs(0x03ac90f0)
        }
        re_opt_label which = graphics
        mainmenu_setup_option {
            choose_script = re_gfx_open
            back_script = ui_options_pad_back_script
            menu_item_text = <text>
            screen_id = options_menu_id
            helper_text = qs(0x03ac90f0)
        }
        // Visual: de que tema sale cada parte de la interfaz (qb/options_visual.q)
        re_opt_label which = visual
        mainmenu_setup_option {
            choose_script = re_vis_open
            back_script = ui_options_pad_back_script
            menu_item_text = <text>
            screen_id = options_menu_id
            helper_text = qs(0x03ac90f0)
        }
        if ScriptExists re_acc_add_option
            re_acc_add_option
        endif
        // Language: los textos traducidos que trae el juego (pak/qs_*). Se aplica al reiniciar.
        re_lang_text
        mainmenu_setup_option {
            choose_script = re_lang_change
            choose_params = { dir = 1 }
            back_script = ui_options_pad_back_script
            menu_item_text = <text>
            screen_id = options_menu_id
            helper_text = qs(0x03ac90f0)
        }
        AssignAlias id = <mainmenu_item_id> alias = re_lang_item
        <mainmenu_item_id> :SE_SetProps event_handlers = [
            { pad_left re_lang_change params = { dir = -1 } }
            { pad_right re_lang_change params = { dir = 1 } }
        ]
        // Miembros de la banda: Vocalista, Guitarrista, Bajista, Baterista
        if ScriptExists re_band_voc_text
            re_band_voc_text
            mainmenu_setup_option {
                choose_script = re_band_voc_change
                choose_params = { dir = 1 }
                back_script = ui_options_pad_back_script
                menu_item_text = <text>
                screen_id = options_menu_id
                helper_text = qs(0x03ac90f0)
            }
            AssignAlias id = <mainmenu_item_id> alias = re_band_voc_item
            <mainmenu_item_id> :SE_SetProps event_handlers = [
                { pad_left re_band_voc_change params = { dir = -1 } }
                { pad_right re_band_voc_change params = { dir = 1 } }
            ]

            re_band_guit_text
            mainmenu_setup_option {
                choose_script = re_band_guit_change
                choose_params = { dir = 1 }
                back_script = ui_options_pad_back_script
                menu_item_text = <text>
                screen_id = options_menu_id
                helper_text = qs(0x03ac90f0)
            }
            AssignAlias id = <mainmenu_item_id> alias = re_band_guit_item
            <mainmenu_item_id> :SE_SetProps event_handlers = [
                { pad_left re_band_guit_change params = { dir = -1 } }
                { pad_right re_band_guit_change params = { dir = 1 } }
            ]

            re_band_bass_text
            mainmenu_setup_option {
                choose_script = re_band_bass_change
                choose_params = { dir = 1 }
                back_script = ui_options_pad_back_script
                menu_item_text = <text>
                screen_id = options_menu_id
                helper_text = qs(0x03ac90f0)
            }
            AssignAlias id = <mainmenu_item_id> alias = re_band_bass_item
            <mainmenu_item_id> :SE_SetProps event_handlers = [
                { pad_left re_band_bass_change params = { dir = -1 } }
                { pad_right re_band_bass_change params = { dir = 1 } }
            ]

            re_band_drum_text
            mainmenu_setup_option {
                choose_script = re_band_drum_change
                choose_params = { dir = 1 }
                back_script = ui_options_pad_back_script
                menu_item_text = <text>
                screen_id = options_menu_id
                helper_text = qs(0x03ac90f0)
            }
            AssignAlias id = <mainmenu_item_id> alias = re_band_drum_item
            <mainmenu_item_id> :SE_SetProps event_handlers = [
                { pad_left re_band_drum_change params = { dir = -1 } }
                { pad_right re_band_drum_change params = { dir = 1 } }
            ]
        endif
        main_menu_finalize
    endif
endscript

// ---------------------------------------------------------------- idioma
script re_lang_text
    names = [ w"English" w"Español" w"Français" w"Deutsch" w"Italiano" ]
    re_opt_label which = language
    FormatText textname = text w"%a:   %b" a = <text> b = (<names> [ ($re_lang) ])
    if ($re_lang != $re_lang_boot)
        FormatText textname = text w"%t  *" t = <text>
    endif
    return text = <text>
endscript

script re_lang_change dir = 1
    v = ($re_lang + <dir>)
    if (<v> < 0)
        v = 4
    endif
    if (<v> > 4)
        v = 0
    endif
    Change re_lang = <v>
    UI_SFX menustate = generic uitype = select
    re_lang_text
    if ScreenElementExists id = re_lang_item
        re_lang_item :SE_SetProps menurow_txt_item_text = <text>
    endif
    // el aviso, una vez por visita al menu y solo si el idioma elegido no es el actual
    if ($re_lang != $re_lang_boot)
        if ($re_lang_popup_shown = 0)
            Change re_lang_popup_shown = 1
            re_restart_popup
        endif
    endif
endscript

// ---------------------------------------------------------------- aviso de reinicio
// Al salir de Graphics con cambios que necesitan reiniciar (o del menu de opciones con otro idioma)
script re_restart_texts
    // orden de re_lang: English, Espanol, Francais, Deutsch, Italiano
    titles = [ w"Restart required" w"Reinicio necesario" w"Redémarrage requis" w"Neustart erforderlich" w"Riavvio necessario" ]
    bodies = [
        w"Some changes will be applied when you restart the game."
        w"Algunos cambios se aplicarán cuando reinicies el juego."
        w"Certains changements prendront effet au redémarrage du jeu."
        w"Einige Änderungen werden erst nach einem Neustart des Spiels wirksam."
        w"Alcune modifiche verranno applicate al riavvio del gioco."
    ]
    FormatText textname = heading w"%t" t = (<titles> [ ($re_lang_boot) ])
    FormatText textname = body w"%t" t = (<bodies> [ ($re_lang_boot) ])
    return heading = <heading> body = <body>
endscript

script re_restart_popup
    re_restart_texts
    create_dialog_box {
        heading_text = <heading>
        body_text = <body>
        player_device = ($primary_controller)
        back_button_script = re_restart_popup_ok
        options = [
            { func = re_restart_popup_ok text = qs(0x0e41fe46) }
        ]
    }
    if GotParam menu_id
        AssignAlias id = <menu_id> alias = re_restart_popup_menu
        LaunchEvent type = focus target = re_restart_popup_menu
    endif
endscript

script re_restart_popup_ok
    destroy_dialog_box
    if ($re_gfx_active = 3)
        generic_event_back
    elseif ScreenElementExists id = re_gfx_menu_id
        generic_event_back
    elseif ScreenElementExists id = re_lang_item
        LaunchEvent type = focus target = current_menu
    endif
endscript

script re_gfx_open
    Change re_gfx_active = 1
    generic_event_choose state = UIstate_options_facebook
endscript

script ui_create_options_facebook
    if ($re_gfx_active = 1)
        re_gfx_create_screen
    elseif ($re_gfx_active = 2)
        re_ctl_create_screen
    elseif ($re_gfx_active = 3)
        re_vis_create_screen
    else
        re_orig_ui_create_options_facebook <...>
    endif
endscript

script ui_destroy_options_facebook
    if ScreenElementExists id = re_gfx_menu_id
        re_gfx_destroy_screen
    elseif ($re_gfx_active = 3)
        re_vis_destroy_screen
    elseif ($re_gfx_active = 2)
        // el juego puede haber quitado ya el menu (va atado a la pila de la interfaz); el panel no
        re_ctl_destroy_screen
    else
        re_orig_ui_destroy_options_facebook <...>
    endif
endscript

script ui_return_options_facebook
    if ($re_gfx_active = 0)
        re_orig_ui_return_options_facebook <...>
    endif
endscript

// ---------------------------------------------------------------- pantalla
script re_gfx_create_screen
    Change re_gfx_popup_shown = 0
    Change rich_presence_context = presence_menus
    re_opt_label which = graphics
    title = <text>
    UIStack_CreateBoundScreenElement {
        parent = root_window
        id = re_gfx_menu_id
        type = DescInterface
        desc = "mainmenu"
        tags = { }
        event_handlers = [ { pad_back re_gfx_back } ]
        exclusive_device = ($primary_controller)
        menu_header_cont_alpha = 1
        menu_header_text_text = <title>
    }
    mainmenu_setup_physics_elements screen_id = re_gfx_menu_id
    UIStack_SpawnBoundScriptNow fg_objects_1 params = { desc_id = re_gfx_menu_id }
    UIStack_SpawnBoundScriptNow ampzilla_anim params = { desc_id = re_gfx_menu_id }
    UIStack_SpawnBoundScriptNow anim_clouds params = { desc_id = re_gfx_menu_id }
    i = 0
    begin
        re_gfx_opt_of_row row = <i>
        re_gfx_row_text opt = <opt>
        mainmenu_setup_option {
            choose_script = re_gfx_change
            choose_params = { opt = <opt> dir = 1 choose = 1 }
            back_script = re_gfx_back
            menu_item_text = <text>
            screen_id = re_gfx_menu_id
            helper_text = qs(0x03ac90f0)
        }
        <mainmenu_item_id> :SE_SetProps event_handlers = [
            { pad_left re_gfx_change params = { opt = <opt> dir = -1 } }
            { pad_right re_gfx_change params = { opt = <opt> dir = 1 } }
        ]
        i = (<i> + 1)
    repeat 18
    FormatText textname = text w"*  Applies after restarting the game"
    mainmenu_setup_option menu_item_text = <text> screen_id = re_gfx_menu_id helper_text = qs(0x03ac90f0) not_focusable
    main_menu_finalize
    LaunchEvent type = focus target = current_menu data = { child_index = 0 }
    add_gamertag_helper exclusive_device = ($primary_controller)
    add_user_control_helper text = qs(0xc18d5e76) button = green z = 100000 all_buttons
    add_user_control_helper text = qs(0xaf4d5dd2) button = red z = 100000 all_buttons
endscript

script re_gfx_destroy_screen
    Change re_gfx_active = 0
    clean_up_user_control_helpers
    if ScreenElementExists id = re_gfx_menu_id
        DestroyScreenElement id = re_gfx_menu_id
    endif
endscript

script re_gfx_back
    if ($re_gfx_confirm_wait = 1)
        Change re_gfx_confirm = 2
        UI_SFX menustate = generic uitype = back
        return
    endif
    if ($re_gfx_pending = 1)
        if ($re_gfx_popup_shown = 0)
            Change re_gfx_popup_shown = 1
            re_restart_popup
            return
        endif
    endif
    UI_SFX menustate = generic uitype = back
    generic_event_back
endscript

// ---------------------------------------------------------------- opciones
// devuelve label, kind (0 lista, 1 numero, 2 accion), values, value, count, offset, restart
script re_gfx_info opt = 0
    kind = 0
    restart = 0
    offset = 0
    values = [ "" ]
    value = 0
    switch <opt>
        case 0
            label = "Quality Preset"
            values = [ "Low" "Medium" "High" "Ultra" "Custom" ]
            value = ($re_gfx_v0)
        case 1
            label = "Graphics API"
            values = [ "Direct3D 12" "Vulkan" "Direct3D 11" ]
            value = ($re_gfx_v1)
            restart = 1
        case 2
            label = "Resolution"
            values = [ "Desktop" "1280 x 720" "1920 x 1080" "2560 x 1440" "3840 x 2160" ]
            value = ($re_gfx_v2)
        case 3
            label = "Display Mode"
            values = [ "Windowed" "Borderless" "Fullscreen" ]
            value = ($re_gfx_v3)
        case 4
            label = "Frame Rate"
            values = [ "60 FPS" "75 FPS" "120 FPS" "144 FPS" "165 FPS" "240 FPS" ]
            value = ($re_gfx_v4)
        case 5
            label = "VSync"
            values = [ "Off" "On" ]
            value = ($re_gfx_v5)
        case 6
            label = "Show FPS"
            values = [ "Off" "On" "Detailed" ]
            value = ($re_gfx_v6)
        case 7
            label = "Anti-Aliasing"
            values = [ "Off" "FXAA" "MSAA 2x" "MSAA 2x + FXAA" ]
            value = ($re_gfx_v7)
            restart = 1
        case 8
            label = "Texture Filtering"
            values = [ "Trilinear" "Anisotropic 2x" "Anisotropic 4x" "Anisotropic 8x" "Anisotropic 16x" ]
            value = ($re_gfx_v8)
            restart = 1
        case 9
            label = "Post-Processing"
            values = [ "Off" "On" ]
            value = ($re_gfx_v9)
        case 10
            label = "Bloom"
            kind = 1
            value = ($re_gfx_v10)
        case 11
            label = "Glow"
            kind = 1
            value = ($re_gfx_v11)
        case 12
            label = "Blur"
            kind = 1
            value = ($re_gfx_v12)
        case 13
            label = "Celebrity Intros"
            values = [ "Off" "On" ]
            value = ($re_gfx_v13)
        case 14
            label = "Contrast"
            kind = 1
            offset = -5
            value = ($re_gfx_v14)
        case 15
            label = "Saturation"
            kind = 1
            offset = -5
            value = ($re_gfx_v15)
        case 16
            label = "Vignette"
            kind = 1
            value = ($re_gfx_v16)
        case 17
            label = "Film Grain"
            kind = 1
            value = ($re_gfx_v17)
        case 18
            label = "Crowd"
            values = [ "None" "Low" "Medium" "High" ]
            value = ($re_gfx_v18)
        case 19
            label = "Stage Smoke & Fog"
            values = [ "Optimized" "Medium" "High" "Ultra" ]
            value = ($re_gfx_v19)
        case 20
            label = "Visual Style"
            kind = 3
        default
            label = "Reset to Defaults"
            kind = 2
    endswitch
    count = 11
    if (<kind> = 0)
        GetArraySize <values>
        count = <array_size>
    endif
    return label = <label> kind = <kind> values = <values> value = <value> count = <count> offset = <offset> restart = <restart>
endscript

script re_gfx_set opt = 0 value = 0
    switch <opt>
        case 0
            Change re_gfx_v0 = <value>
        case 1
            Change re_gfx_v1 = <value>
        case 2
            Change re_gfx_v2 = <value>
        case 3
            Change re_gfx_v3 = <value>
        case 4
            Change re_gfx_v4 = <value>
        case 5
            Change re_gfx_v5 = <value>
        case 6
            Change re_gfx_v6 = <value>
        case 7
            Change re_gfx_v7 = <value>
        case 8
            Change re_gfx_v8 = <value>
        case 9
            Change re_gfx_v9 = <value>
        case 10
            Change re_gfx_v10 = <value>
        case 11
            Change re_gfx_v11 = <value>
        case 12
            Change re_gfx_v12 = <value>
        case 13
            Change re_gfx_v13 = <value>
        case 14
            Change re_gfx_v14 = <value>
        case 15
            Change re_gfx_v15 = <value>
        case 16
            Change re_gfx_v16 = <value>
        case 17
            Change re_gfx_v17 = <value>
        case 18
            Change re_gfx_v18 = <value>
        case 19
            Change re_gfx_v19 = <value>
    endswitch
endscript

script re_gfx_row_text opt = 0
    re_gfx_info opt = <opt>
    if (<kind> = 1)
        FormatText textname = text w"%a:   %d" a = <label> d = (<value> + <offset>)
    elseif (<kind> = 0)
        FormatText textname = text w"%a:   %b" a = <label> b = (<values> [ <value> ])
    elseif (<kind> = 3)
        FormatText textname = text w"%a:   %b" a = <label> b = ($re_shd_text)
    else
        FormatText textname = text w"%a" a = <label>
    endif
    if (<restart> = 1)
        FormatText textname = text w"%t  *" t = <text>
    endif
    return text = <text>
endscript

// izquierda / derecha / aceptar sobre una fila
script re_gfx_change opt = 0 dir = 1 choose = 0
    // probando una resolucion: A la mantiene (B vuelve, ver re_gfx_back); el resto de botones no hace nada
    if ($re_gfx_confirm_wait = 1)
        if (<choose> = 1)
            Change re_gfx_confirm = 1
            UI_SFX menustate = generic uitype = select
        endif
        return
    endif
    re_gfx_info opt = <opt>
    if (<kind> = 3)
        if NOT ($re_shd_req = 0)
            return
        endif
        if (<dir> > 0)
            Change re_shd_req = 2
        else
            Change re_shd_req = 1
        endif
        UI_SFX menustate = generic uitype = select
        SpawnScriptNow re_shd_refresh params = { opt = <opt> }
        return
    endif
    if (<kind> = 2)
        Change re_gfx_reset = 1
        UI_SFX menustate = generic uitype = select
        SpawnScriptNow re_gfx_refresh_after_reset
        return
    endif
    v = (<value> + <dir>)
    if (<opt> = 0)
        // el preset da la vuelta por Low..Ultra; Custom solo se muestra
        count = 4
        if (<value> = 4)
            if (<dir> > 0)
                v = 0
            else
                v = 3
            endif
        endif
    endif
    if (<kind> = 0)
        // las listas dan la vuelta
        if (<v> < 0)
            v = (<count> - 1)
        endif
        if (<v> >= <count>)
            v = 0
        endif
    else
        if (<v> < 0)
            v = 0
        endif
        if (<v> > 10)
            v = 10
        endif
    endif
    re_gfx_set opt = <opt> value = <v>
    re_gfx_refresh_row opt = <opt>
    UI_SFX menustate = generic uitype = select
    if not ScriptIsRunning re_gfx_watch_redraw
        SpawnScriptNow re_gfx_watch_redraw
    endif
endscript

// re-wor aplica un preset (o lo pasa a Custom) unas decimas despues: entonces se repintan todas las filas
script re_gfx_watch_redraw
    begin
        if ($re_gfx_redraw = 1)
            Change re_gfx_redraw = 0
            re_gfx_refresh_all
            return
        endif
        Wait 1 gameframe
    repeat 30
endscript

// re-wor contesta en un par de frames con el nombre del paquete de shaders
script re_shd_refresh opt = 20
    begin
        if ($re_shd_req = 0)
            break
        endif
        Wait 1 gameframe
    repeat 60
    re_gfx_refresh_row opt = <opt>
endscript

// Filas del menu: las opciones 13..17 (brillo, contraste, saturacion, vineta, grano) ya no existen; las que van
// detras suben 5 filas.
script re_gfx_opt_of_row row = 0
    opt = <row>
    if (<row> > 13)
        opt = (<row> + 4)
    endif
    return opt = <opt>
endscript

script re_gfx_refresh_all
    i = 0
    begin
        re_gfx_opt_of_row row = <i>
        re_gfx_refresh_row opt = <opt>
        i = (<i> + 1)
    repeat 18
endscript

script re_gfx_refresh_row opt = 0
    if not ScreenElementExists id = re_gfx_menu_id
        return
    endif
    if (<opt> > 13 and <opt> < 18)
        return
    endif
    row = <opt>
    if (<opt> > 17)
        row = (<opt> - 4)
    endif
    if GetScreenElementChildren id = current_menu
        re_gfx_row_text opt = <opt>
        (<children> [ <row> ]) :SE_SetProps menurow_txt_item_text = <text>
    endif
endscript

// re-wor pone los valores por defecto y devuelve re_gfx_reset a 0; despues se redibujan las filas
script re_gfx_refresh_after_reset
    begin
        if ($re_gfx_reset = 0)
            break
        endif
        Wait 1 gameframe
    repeat 60
    re_gfx_refresh_all
endscript
