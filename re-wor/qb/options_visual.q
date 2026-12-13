// =============================================================================
// Options > Visual: de que juego sale cada parte de la interfaz (menus, HUD en la cancion y lista de canciones).
//
// Las opciones son Warriors of Rock (por defecto) y los temas de mods/ui que tengan esa parte; las busca re-wor
// (src/de/visual_menu.cpp), que guarda la eleccion en [visual] de re_wor_de.toml. Se aplica al reiniciar.
// La pantalla usa el estado de options_facebook, como Graphics (re_gfx_active = 3, ver options_graphics.q).
// =============================================================================

int re_vis_req = 0        // peticion para re-wor: 1 + parte * 2 + (1 si es hacia delante); la devuelve a 0
int re_vis_pending = 0    // 1 = lo elegido no es lo que esta cargado
int re_vis_new0 = 0
int re_vis_new1 = 0
int re_vis_new2 = 0
int re_vis_new3 = 0
int re_vis_popup_shown = 0
// re-wor escribe encima el nombre del tema: 63 letras de sitio
string re_vis_text0 = "Warriors of Rock                                               "
string re_vis_text1 = "Warriors of Rock                                               "
string re_vis_text2 = "Warriors of Rock                                               "
string re_vis_text3 = "Xbox One                                                       "

script re_vis_open
    Change re_gfx_active = 3
    generic_event_choose state = UIstate_options_facebook
endscript

script re_vis_row_text part = 0
    // orden de re_lang: English, Espanol, Francais, Deutsch, Italiano
    switch <part>
        case 0
            labels = [ w"Menus" w"Menús" w"Menus" w"Menüs" w"Menu" ]
            value = ($re_vis_text0)
            changed = ($re_vis_new0)
        case 1
            labels = [ w"HUD" w"HUD" w"HUD" w"HUD" w"HUD" ]
            value = ($re_vis_text1)
            changed = ($re_vis_new1)
        case 2
            labels = [ w"Setlist" w"Lista de canciones" w"Liste des morceaux" w"Songliste" w"Scaletta" ]
            value = ($re_vis_text2)
            changed = ($re_vis_new2)
        case 3
            labels = [ w"Achievements" w"Logros" w"Succes" w"Erfolge" w"Obiettivi" ]
            value = ($re_vis_text3)
            changed = ($re_vis_new3)
    endswitch
    FormatText textname = text w"%a:   %b" a = (<labels> [ ($re_lang_boot) ]) b = <value>
    if (<changed> = 1)
        FormatText textname = text w"%t  *" t = <text>
    endif
    return text = <text>
endscript

script re_vis_create_screen
    Change re_vis_popup_shown = 0
    Change rich_presence_context = presence_menus
    re_opt_label which = visual
    UIStack_CreateBoundScreenElement {
        parent = root_window
        id = re_vis_menu_id
        type = DescInterface
        desc = "mainmenu"
        tags = { }
        event_handlers = [ { pad_back re_vis_back } ]
        exclusive_device = ($primary_controller)
        menu_header_cont_alpha = 1
        menu_header_text_text = <text>
    }
    mainmenu_setup_physics_elements screen_id = re_vis_menu_id
    UIStack_SpawnBoundScriptNow fg_objects_1 params = { desc_id = re_vis_menu_id }
    UIStack_SpawnBoundScriptNow ampzilla_anim params = { desc_id = re_vis_menu_id }
    UIStack_SpawnBoundScriptNow anim_clouds params = { desc_id = re_vis_menu_id }
    i = 0
    begin
        re_vis_row_text part = <i>
        mainmenu_setup_option {
            choose_script = re_vis_change
            choose_params = { part = <i> dir = 1 }
            back_script = re_vis_back
            menu_item_text = <text>
            screen_id = re_vis_menu_id
            helper_text = qs(0x03ac90f0)
        }
        <mainmenu_item_id> :SE_SetProps event_handlers = [
            { pad_left re_vis_change params = { part = <i> dir = 0 } }
            { pad_right re_vis_change params = { part = <i> dir = 1 } }
        ]
        i = (<i> + 1)
    repeat 4
    notes = [
        w"*  Applies after restarting the game"
        w"*  Se aplica al reiniciar el juego"
        w"*  Appliqué au redémarrage du jeu"
        w"*  Wird nach einem Neustart wirksam"
        w"*  Si applica al riavvio del gioco"
    ]
    FormatText textname = text w"%t" t = (<notes> [ ($re_lang_boot) ])
    mainmenu_setup_option menu_item_text = <text> screen_id = re_vis_menu_id helper_text = qs(0x03ac90f0) not_focusable
    main_menu_finalize
    LaunchEvent type = focus target = current_menu data = { child_index = 0 }
    add_gamertag_helper exclusive_device = ($primary_controller)
    add_user_control_helper text = qs(0xc18d5e76) button = green z = 100000 all_buttons
    add_user_control_helper text = qs(0xaf4d5dd2) button = red z = 100000 all_buttons
endscript

script re_vis_destroy_screen
    Change re_gfx_active = 0
    clean_up_user_control_helpers
    if ScreenElementExists id = re_vis_menu_id
        DestroyScreenElement id = re_vis_menu_id
    endif
endscript

script re_vis_back
    if ($re_vis_pending = 1)
        if ($re_vis_popup_shown = 0)
            Change re_vis_popup_shown = 1
            re_restart_popup
            return
        endif
    endif
    UI_SFX menustate = generic uitype = back
    generic_event_back
endscript

script re_vis_change part = 0 dir = 1
    if NOT ($re_vis_req = 0)
        return
    endif
    UI_SFX menustate = generic uitype = select
    Change re_vis_req = (1 + (<part> * 2) + <dir>)
    SpawnScriptNow re_vis_refresh params = { part = <part> }
endscript

// re-wor contesta en un par de frames
script re_vis_refresh part = 0
    begin
        if ($re_vis_req = 0)
            break
        endif
        Wait 1 gameframe
    repeat 60
    if NOT ScreenElementExists id = re_vis_menu_id
        return
    endif
    if GetScreenElementChildren id = current_menu
        re_vis_row_text part = <part>
        (<children> [ <part> ]) :SE_SetProps menurow_txt_item_text = <text>
    endif
endscript
