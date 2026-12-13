// Como se dibujan los menus en Van Halen: pantallas planas. Detras, el escenario (fotogramas de su video VHstage02); encima, el fondo
// main_menu_layout (franjas de cinta que entran al llegar y luego se mueven de vez en cuando, frontend_background_anim
// del juego); cada opcion es una cinta (menu_tape_01..05) con sus dos spinners, que giran en la elegida.
// Sustituye a tools/wt_ui/wt_front.q.

int re_wt_front_main = 0         // 1 = la lista puesta es la del menu principal
int re_wt_front_rows = 0
int re_wt_fondo_intro = 1        // la entrada de las franjas, solo la primera vez (initial_bg_anim_spawn)

// pantallas de WoR que se dibujan asi (found = 0: la pantalla se queda con el aspecto de WoR)
script re_wt_shell_view screen_id = none
    switch <screen_id>
        case options_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case options_gameplay_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case options_data_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case options_game_setup_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case options_progression_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case training_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case hor_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case art_gallery_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case options_videos_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case leaderboard_inst_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case options_help_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case help_index_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        // menus propios de re-wor (qb/options_graphics.q, options_visual.q) y submenus de WoR. Controls no: su menu va
        // invisible debajo de su panel
        case re_gfx_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case re_vis_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case re_acc_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case re_acc_new_menu_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case mainmenu_play_id
            return found = 1 surface = opciones cam = opciones spacing = 0
        case mainmenu_create_id
            return found = 1 surface = opciones cam = opciones spacing = 0
    endswitch
    return found = 0 surface = principal cam = principal spacing = 0
endscript

// ------------------------------------------------------------------------------- fondo
// El escenario detras: tres fotogramas del video del juego (VHstage02) que se funden uno en otro (ver estilo.py)
script re_wt_escenario_luces
    SetScriptCannotPause
    begin
        re_wt_esc_b :SE_SetProps alpha = 1.0 time = 2.0
        Wait 4 seconds ignoreslomo
        re_wt_esc_c :SE_SetProps alpha = 1.0 time = 2.0
        Wait 4 seconds ignoreslomo
        re_wt_esc_b :SE_SetProps alpha = 0.0
        re_wt_esc_c :SE_SetProps alpha = 0.0 time = 2.0
        Wait 4 seconds ignoreslomo
    repeat
endscript

script re_wt_escenario_on
    if ScreenElementExists id = re_wt_escenario
        return
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_wt_escenario
        pos = (0.0, 0.0)
        dims = (1280.0, 720.0)
        just = [ left top ]
        z_priority = -200
    }
    CreateScreenElement { type = SpriteElement parent = re_wt_escenario id = re_wt_esc_a texture = wt_vh_stage_a
        pos = (640.0, 360.0) dims = (1280.0, 720.0) just = [ center center ] z_priority = -200 }
    CreateScreenElement { type = SpriteElement parent = re_wt_escenario id = re_wt_esc_b texture = wt_vh_stage_b
        pos = (640.0, 360.0) dims = (1280.0, 720.0) just = [ center center ] z_priority = -199 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = re_wt_escenario id = re_wt_esc_c texture = wt_vh_stage_c
        pos = (640.0, 360.0) dims = (1280.0, 720.0) just = [ center center ] z_priority = -198 alpha = 0.0 }
    RunScriptOnScreenElement id = re_wt_escenario re_wt_escenario_luces
endscript

script re_wt_fondo_on main = 0
    re_wt_escenario_on
    // el vigilante siempre: tambien cuando el fondo ya estaba (si no, nadie lo quita al ir a la sala)
    KillSpawnedScript name = re_wt_fondo_watch
    RunScriptOnScreenElement id = root_window re_wt_fondo_watch
    if ScreenElementExists id = re_wt_fondo
        return
    endif
    CreateScreenElement {
        type = descinterface
        parent = root_window
        id = re_wt_fondo
        desc = "wt_main_menu_layout"
        just = [ center center ]
    }
    RunScriptOnScreenElement id = re_wt_fondo re_wt_fondo_anim
endscript

// se quita (con el escenario) cuando ya no hay lista nuestra
script re_wt_fondo_watch
    SetScriptCannotPause
    n = 0
    begin
        if ScreenElementExists id = re_wt_front
            n = 0
        else
            n = (<n> + 1)
            if (<n> > 12)
                break
            endif
        endif
        Wait 1 gameframe ignoreslomo
    repeat
    if ScreenElementExists id = re_wt_fondo
        re_wt_fondo :Die
    endif
    if ScreenElementExists id = re_wt_escenario
        re_wt_escenario :Die
    endif
endscript

// frontend_background_anim de Van Halen
script re_wt_fondo_anim
    SetScriptCannotPause
    SE_GetProps
    o_top = <MM_bg_top_pos>
    o_bot = <MM_bg_bot_pos>
    o_bot2 = <MM_bg_bot_02_pos>
    o_w1 = <MM_white_stripe_01_pos>
    o_w1b = <MM_white_stripe_01B_pos>
    o_w2 = <MM_white_stripe_02_pos>
    o_w2b = <MM_white_stripe_02B_pos>
    o_w3 = <MM_white_stripe_03_pos>
    o_w4 = <MM_white_stripe_04_pos>
    o_b1 = <MM_black_stripe_01_pos>
    o_b1b = <MM_black_stripe_01B_pos>
    o_b3 = <MM_black_stripe_03_pos>
    o_t11 = <MM_blacktrans_stripe_11_pos>
    if ($re_wt_fondo_intro = 1)
        Change re_wt_fondo_intro = 0
        SE_SetProps MM_bg_top_pos = (<o_top> + (2000.0, 150.0))
        SE_SetProps MM_bg_bot_pos = (<o_bot> + (-1450.0, 0.0))
        SE_SetProps MM_bg_bot_02_pos = (<o_bot2> + (1060.0, -110.0))
        SE_SetProps MM_white_stripe_01_pos = (<o_w1> + (2056.0, 200.0))
        SE_SetProps MM_white_stripe_01B_pos = (<o_w1b> + (273.0, -277.0))
        SE_SetProps MM_white_stripe_02_pos = (<o_w2> + (162.0, 875.0))
        SE_SetProps MM_white_stripe_02B_pos = (<o_w2b> + (1600.0, 0.0))
        SE_SetProps MM_white_stripe_03_pos = (<o_w3> + (80.0, 442.0))
        SE_SetProps MM_white_stripe_04_pos = (<o_w4> + (893.0, -13.0))
        SE_SetProps MM_black_stripe_01_pos = (<o_b1> + (-1481.0, 242.0))
        SE_SetProps MM_black_stripe_01B_pos = (<o_b1b> + (391.0, 329.0))
        SE_SetProps MM_black_stripe_02_alpha = 0.0
        SE_SetProps MM_black_stripe_03_pos = (<o_b3> + (98.0, -1238.0))
        SE_SetProps MM_blacktrans_stripe_11_pos = (<o_t11> + (98.0, -1238.0))
        SE_SetProps logoGH_VH_alpha = 0.0
        SE_SetProps logoGH_VH_alpha = 1.0 time = 3.5
        Wait 0.33 seconds ignoreslomo
        SE_SetProps MM_bg_top_pos = <o_top> time = 0.06
        Wait 0.21 seconds ignoreslomo
        SE_SetProps MM_bg_bot_pos = <o_bot> time = 0.04
        Wait 0.22 seconds ignoreslomo
        SE_SetProps MM_bg_bot_02_pos = <o_bot2> time = 0.045
        Wait 0.43 seconds ignoreslomo
        SE_SetProps MM_black_stripe_01_pos = <o_b1> time = 0.13
        SE_SetProps MM_black_stripe_01B_pos = <o_b1b> time = 0.2
        Wait 0.23 seconds ignoreslomo
        SE_SetProps MM_white_stripe_01B_pos = <o_w1b> time = 0.05
        SE_SetProps MM_white_stripe_02B_pos = <o_w2b> time = 0.11
        Wait 0.16 seconds ignoreslomo
        SE_SetProps MM_white_stripe_01_pos = <o_w1> time = 0.055
        SE_SetProps MM_white_stripe_02_pos = <o_w2> time = 0.11
        Wait 0.17 seconds ignoreslomo
        SE_SetProps MM_white_stripe_03_pos = <o_w3> time = 0.09
        SE_SetProps MM_white_stripe_04_pos = <o_w4> time = 0.075
        SE_SetProps MM_black_stripe_03_pos = <o_b3> time = 0.08
        SE_SetProps MM_blacktrans_stripe_11_pos = <o_t11> time = 0.08
        SE_SetProps MM_black_stripe_02_alpha = 1.0 time = 1.5
    endif
    Wait 2 seconds ignoreslomo
    // de vez en cuando una franja sale por un lado y vuelve a entrar por el otro
    begin
        GetRandomValue name = cual a = 0 b = 6 integer
        switch <cual>
            case 0
                SE_SetProps MM_white_stripe_01_pos = (<o_w1> + (-1900.0, -150.0)) time = 0.33
                Wait 0.33 seconds ignoreslomo
                SE_SetProps MM_white_stripe_01_pos = (<o_w1> + (1485.0, 88.0))
                SE_SetProps MM_white_stripe_01_pos = <o_w1> time = 0.33
            case 1
                SE_SetProps MM_white_stripe_02_pos = (<o_w2> + (385.0, -980.0)) time = 0.33
                Wait 0.33 seconds ignoreslomo
                SE_SetProps MM_white_stripe_02_pos = (<o_w2> + (162.0, 875.0))
                SE_SetProps MM_white_stripe_02_pos = <o_w2> time = 0.33
            case 2
                SE_SetProps MM_white_stripe_03_pos = (<o_w3> + (-1167.0, -523.0)) time = 0.33
                Wait 0.33 seconds ignoreslomo
                SE_SetProps MM_white_stripe_03_pos = (<o_w3> + (80.0, 442.0))
                SE_SetProps MM_white_stripe_03_pos = <o_w3> time = 0.33
            case 3
                SE_SetProps MM_white_stripe_04_pos = (<o_w4> + (-513.0, 584.0)) time = 0.33
                Wait 0.33 seconds ignoreslomo
                SE_SetProps MM_white_stripe_04_pos = (<o_w4> + (893.0, -13.0))
                SE_SetProps MM_white_stripe_04_pos = <o_w4> time = 0.33
            case 4
                SE_SetProps MM_black_stripe_01_pos = (<o_b1> + (-1473.0, 474.0)) time = 0.33
                Wait 0.33 seconds ignoreslomo
                SE_SetProps MM_black_stripe_01_pos = (<o_b1> + (-1481.0, 242.0))
                SE_SetProps MM_black_stripe_01_pos = <o_b1> time = 0.33
            case 5
                SE_SetProps MM_black_stripe_02_alpha = 0.0 time = 0.5
                Wait 0.66 seconds ignoreslomo
                SE_SetProps MM_black_stripe_02_alpha = 1.0 time = 0.5
            case 6
                SE_SetProps MM_black_stripe_03_pos = (<o_b3> + (602.0, 1199.0)) MM_blacktrans_stripe_11_pos = (<o_t11> + (602.0, 1199.0)) time = 0.33
                Wait 0.33 seconds ignoreslomo
                SE_SetProps MM_black_stripe_03_pos = (<o_b3> + (98.0, -1238.0)) MM_blacktrans_stripe_11_pos = (<o_t11> + (98.0, -1238.0))
                SE_SetProps MM_black_stripe_03_pos = <o_b3> MM_blacktrans_stripe_11_pos = <o_t11> time = 0.33
        endswitch
        Wait 2 seconds ignoreslomo
    repeat
endscript

// ------------------------------------------------------------------------------- lista
// crea la lista vacia; current_menu pasa a ser ella
script re_wt_frontend_begin surface = opciones cam = opciones spacing = 0 title = w"" exclusive = 0
    main = 0
    if (<surface> = principal)
        main = 1
    endif
    re_wt_destroy_viewport_ui
    Change re_wt_cur_surface = <surface>
    Change re_wt_front_main = <main>
    Change re_wt_front_rows = 0
    re_wt_fondo_on main = <main>
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_wt_front
        dims = (1280.0, 720.0)
        pos = (0.0, 0.0)
        just = [ left top ]
        z_priority = 50
    }
    // solo las pantallas de WoR: en nuestros submenus vale cualquier mando, como en el menu principal
    if (<exclusive> = 1)
        SetScreenElementProps id = re_wt_front exclusive_device = ($primary_controller)
    endif
    CreateScreenElement {
        type = vmenu
        parent = re_wt_front
        id = current_menu
        dims = (475.0, 400.0)
        pos = @menu.lista@
        just = [ center center ]
        internal_just = [ center center ]
        spacing_between = @menu.entre@
        z_priority = 51
    }
    SetScreenElementProps {
        id = current_menu
        event_handlers = [
            { pad_up generic_menu_up_or_down_sound params = { up } }
            { pad_down generic_menu_up_or_down_sound params = { down } }
        ]
    }
    if NOT (<title> = w"")
        re_wt_front_title_surface text = <title> surface = <surface>
    endif
endscript

// titulo de un submenu, sobre la lista
script re_wt_front_title_surface text = w"" surface = opciones
    CreateScreenElement {
        type = TextBlockElement
        parent = re_wt_front
        id = re_wt_title
        font = fontgrid_text_A11_Large
        text = <text>
        pos = @menu.titulo@
        dims = (520.0, 64.0)
        just = [ center center ]
        internal_just = [ center center ]
        fit_width = #0xd87251d6    // scale each line if larger
        fit_height = #0x044f94fb   // scale down if larger
        rgba = @colores.cinta_foco@
        use_shadow = true
        shadow_rgba = [ 0 0 0 255 ]
        shadow_offs = (3.0, 3.0)
        z_priority = 52
    }
endscript

// Una fila: una cinta, por orden 1..5 como en el juego. En las pantallas de WoR (opciones...), su fila (wt_menurow_plano):
// sus scripts la cambian por propiedades que la cinta no tiene, y con la cinta se cerraba el juego al entrar en Ajustes.
script re_wt_frontend_item text = w"" rgba = @colores.cinta@ handlers = [ ] pos = (0.0, 0.0)
    if ($re_wt_shell_on = 1)
        CreateScreenElement {
            type = descinterface
            parent = current_menu
            desc = "wt_menurow_plano"
            just = [ center center ]
            autosizedims = false
            dims = (475.0, 46.0)
            menurow_just = [ center center ]
            menurow_internal_just = [ center center ]
            menurow_txt_item_text = <text>
            menurow_txt_item_font = wt_text_a1
            menurow_txt_item_rgba = <rgba>
            menurow_txt_item_dims = (440.0, 44.0)
            menurow_highlight_bar_alpha = 0.0
            event_handlers = <handlers>
            tags = { rgba = <rgba> cinta = 0 }
        }
        item_id = <id>
        Change re_wt_front_rows = ($re_wt_front_rows + 1)
        return item_id = <item_id>
    endif
    n = ($re_wt_front_rows + 1)
    begin
        if (<n> > 5)
            n = (<n> - 5)
        else
            break
        endif
    repeat
    switch <n>
        case 1
            desc = "wt_menu_tape_01"
        case 2
            desc = "wt_menu_tape_02"
        case 3
            desc = "wt_menu_tape_03"
        case 4
            desc = "wt_menu_tape_04"
        default
            desc = "wt_menu_tape_05"
    endswitch
    CreateScreenElement {
        type = descinterface
        parent = current_menu
        desc = <desc>
        just = [ center center ]
        pos = <pos>
        autosizedims = true
        item_text = <text>
        item_color = <rgba>
        event_handlers = <handlers>
        tags = { rgba = <rgba> cinta = 1 }
    }
    item_id = <id>
    re_wt_cinta_ancho id = <item_id>
    Change re_wt_front_rows = ($re_wt_front_rows + 1)
    return item_id = <item_id>
endscript

// la cinta, del ancho del texto (add_menu_frontend_item del juego)
script re_wt_cinta_ancho id = none
    if NOT <id> :desc_resolvealias name = alias_text_item param = text_id
        return
    endif
    if NOT <id> :desc_resolvealias name = alias_sprite_item param = sprite_id
        return
    endif
    GetScreenElementDims id = <text_id>
    w = (<width> + 30)
    GetScreenElementDims id = <sprite_id>
    <sprite_id> :SE_SetProps dims = (((1.0, 0.0) * <w>) + ((0.0, 1.0) * <height>))
    <id> :desc_refreshcontentdims
endscript

// las cintas tienen su tamano; con muchas filas se aprietan
script re_wt_front_done
    if NOT ScreenElementExists id = current_menu
        return
    endif
    if NOT GetScreenElementChildren id = current_menu
        return
    endif
    GetArraySize <children>
    (<children> [ 0 ]) :GetSingleTag cinta
    if (<cinta> = 0)
        // pantalla de WoR: filas mas bajas cuanto mas haya, la lista debajo del titulo
        SetScreenElementProps id = current_menu pos = @menu.lista_opciones@
        h = (@menu.alto_opciones@ / (<array_size> * 1.0))
        if (<h> > 46.0)
            h = 46.0
        endif
        i = 0
        begin
            row = (<children> [ <i> ])
            <row> :SE_SetProps {
                dims = (((1.0, 0.0) * 475.0) + ((0.0, 1.0) * <h>))
                menurow_txt_item_dims = (((1.0, 0.0) * 440.0) + ((0.0, 1.0) * (<h> * 0.95)))
            }
            i = (<i> + 1)
        repeat <array_size>
        return
    endif
    if (<array_size> > @menu.filas@)
        s = (@menu.filas@ / (<array_size> * 1.0))
        i = 0
        begin
            row = (<children> [ <i> ])
            <row> :SE_SetProps scale = <s>
            i = (<i> + 1)
        repeat <array_size>
    endif
endscript

script re_wt_front_focus
    Obj_GetID
    <ObjID> :GetSingleTag cinta
    if (<cinta> = 1)
        <ObjID> :SE_SetProps item_color = @colores.cinta_foco@
        re_wt_hl_on id = <ObjID>
    else
        <ObjID> :SE_SetProps menurow_txt_item_rgba = @colores.cinta_foco@ menurow_highlight_bar_alpha = 0.0
    endif
endscript

script re_wt_front_unfocus
    Obj_GetID
    <ObjID> :GetSingleTag rgba
    <ObjID> :GetSingleTag cinta
    if (<cinta> = 1)
        <ObjID> :SE_SetProps item_color = <rgba>
        re_wt_hl_off id = <ObjID>
    else
        <ObjID> :SE_SetProps menurow_txt_item_rgba = <rgba> menurow_highlight_bar_alpha = 0.0
    endif
endscript

// ------------------------------------------------------------------------------- spinners
// animate_spinners del juego: los dos giran en sentidos contrarios
script re_wt_hl_spin left = none right = none
    SetScriptCannotPause
    begin
        if NOT ScreenElementExists id = <left>
            break
        endif
        <left> :SE_GetProps rot_angle
        <left> :SE_SetProps rot_angle = (<rot_angle> + @menu.giro@) time = 0.5
        <right> :SE_GetProps rot_angle
        <right> :SE_SetProps rot_angle = (<rot_angle> - @menu.giro@) time = 0.5
        Wait 5 gameframes ignoreslomo
    repeat
endscript

script re_wt_hl_on id = none
    row_id = <id>
    if NOT <row_id> :desc_resolvealias name = alias_left_spinner param = left
        return
    endif
    if NOT <row_id> :desc_resolvealias name = alias_right_spinner param = right
        return
    endif
    <left> :SE_SetProps alpha = 1.0
    <right> :SE_SetProps alpha = 1.0
    KillSpawnedScript name = re_wt_hl_spin
    SpawnScriptNow re_wt_hl_spin params = { left = <left> right = <right> }
endscript

script re_wt_hl_off id = none
    if <id> :desc_resolvealias name = alias_left_spinner param = left
        <left> :SE_SetProps alpha = 0.0
    endif
    if <id> :desc_resolvealias name = alias_right_spinner param = right
        <right> :SE_SetProps alpha = 0.0
    endif
endscript
