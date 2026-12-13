// Como se dibujan los menus en Metallica: pantallas planas, como en el juego. El principal es su main_menu_layout (hormigon,
// logotipo y calavera) con las opciones debajo del logotipo; los submenus, su menu_frontend (la mano con la calavera a la
// derecha) con la lista a la izquierda. Letras negras; la elegida, blanca sobre su garabato granate, que da un saltito al
// llegar (mainmenu_focus). Sustituye a templates/wt_front.q.
//
// El fondo (re_wt_fondo) va aparte de la lista (re_wt_front): entre una pantalla y la siguiente pasan unos fotogramas y
// sin el se veia el escenario de WoR.

int re_wt_front_main = 0         // 1 = la lista puesta es la del menu principal
int re_wt_front_rows = 0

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
script re_wt_fondo_on main = 0
    if ScreenElementExists id = re_wt_fondo
        re_wt_fondo :GetSingleTag main_bg
        if (<main_bg> = <main>)
            return
        endif
        re_wt_fondo :Die
    endif
    if (<main> = 1)
        desc = "wt_main_menu"
    else
        desc = "wt_menu_frontend"
    endif
    CreateScreenElement {
        type = descinterface
        parent = root_window
        id = re_wt_fondo
        desc = <desc>
        just = [ center center ]
        z_priority = -100
        tags = { main_bg = <main> }
    }
    if (<main> = 1)
        RunScriptOnScreenElement id = re_wt_fondo re_wt_m_calavera
    else
        RunScriptOnScreenElement id = re_wt_fondo re_wt_m_mandibula
    endif
    KillSpawnedScript name = re_wt_fondo_watch
    SpawnScriptNow re_wt_fondo_watch
endscript

// menu_transition_in_spawned del juego: al entrar a un menu la pantalla entera aparece grande (1.4), da un tiron y
// vuelve a su tamano en un cuarto de segundo (su desenfoque no existe en WoR)
script re_wt_m_entra
    SetScriptCannotPause
    GetScreenElementProps id = <id>
    org_pos = <pos>
    SetScreenElementProps id = <id> scale = 1.4
    Wait 0.05 seconds ignoreslomo
    if NOT ScreenElementExists id = <id>
        return
    endif
    SetScreenElementProps id = <id> scale = 1.45
    Wait 0.05 seconds ignoreslomo
    if NOT ScreenElementExists id = <id>
        return
    endif
    SetScreenElementProps id = <id> pos = (<org_pos> + (0.0, 10.0))
    Wait 0.05 seconds ignoreslomo
    if NOT ScreenElementExists id = <id>
        return
    endif
    SetScreenElementProps id = <id> pos = (<org_pos> + (-5.0, 10.0))
    Wait 0.05 seconds ignoreslomo
    if NOT ScreenElementExists id = <id>
        return
    endif
    SetScreenElementProps id = <id> scale = 1.1
    Wait 0.05 seconds ignoreslomo
    if NOT ScreenElementExists id = <id>
        return
    endif
    SetScreenElementProps id = <id> scale = 1.0 pos = <org_pos>
endscript

script re_wt_m_entrada
    KillSpawnedScript name = re_wt_m_entra
    if ScreenElementExists id = re_wt_fondo
        SpawnScriptNow re_wt_m_entra params = { id = re_wt_fondo }
    endif
    if ScreenElementExists id = re_wt_front
        SpawnScriptNow re_wt_m_entra params = { id = re_wt_front }
    endif
endscript

// ui_mainmenu_anim_in_spawned del juego: cada pocos segundos el hormigon da un golpe (crece y se mueve) y la calavera
// tiembla. Sus valores al azar van aqui en orden.
script re_wt_m_calavera
    SetScriptCannotPause
    SE_GetProps
    org_scale = <main_menu_bg_scale>
    org_pos = <main_menu_bg_pos>
    escalas = [ 1.65 1.0 1.45 1.56 1.49 ]
    saltos = [ 10.0 6.0 2.0 7.0 1.0 ]
    esperas = [ 5.0 7.0 8.0 6.0 10.0 ]
    i = 0
    begin
        // la entrada (re_wt_m_entra) dura 0.25 s; el primer golpe va justo despues, luego cada pocos segundos
        if (<i> = 0)
            Wait 0.35 seconds ignoreslomo
        else
            Wait (<esperas> [ <i> ]) seconds ignoreslomo
        endif
        s = ((1.0, 1.0) * (<escalas> [ <i> ]))
        b = ((1.0, 1.0) * (<saltos> [ <i> ]))
        SE_SetProps main_menu_bg_scale = <s> main_menu_skull_scale = (1.67, 1.67) main_menu_skull_pos = (980.412, 249.894)
        Wait 0.08 seconds ignoreslomo
        SE_SetProps main_menu_bg_pos = (<org_pos> + <b>)
        Wait 0.08 seconds ignoreslomo
        SE_SetProps main_menu_bg_scale = <s> main_menu_skull_scale = (1.72, 1.72)
        Wait 0.08 seconds ignoreslomo
        SE_SetProps main_menu_bg_scale = <org_scale> main_menu_bg_pos = <org_pos> main_menu_skull_pos = (1018.21, 251.457) main_menu_skull_scale = (1.6, 1.66)
        Wait 0.08 seconds ignoreslomo
        SE_SetProps main_menu_bg_scale = <s>
        Wait 0.08 seconds ignoreslomo
        SE_SetProps main_menu_bg_scale = <org_scale> main_menu_bg_pos = <org_pos> main_menu_skull_pos = (980.412, 249.894) main_menu_skull_scale = (1.5, 1.55)
        i = (<i> + 1)
        if (<i> > 4)
            i = 0
        endif
    repeat
endscript

// career_menu_jaw_anim del juego: la mano aprieta, la mandibula muerde, la calavera crece un poco y vuelve
script re_wt_m_mandibula
    SetScriptCannotPause
    esperas = [ 3.0 2.0 5.0 ]
    i = 0
    primera = 1
    begin
        // career_menu_jaw_anim: 0.3 s tras entrar (despues de la entrada), luego cada pocos segundos
        if (<primera> = 1)
            Wait 0.35 seconds ignoreslomo
            primera = 0
        else
            Wait (<esperas> [ <i> ]) seconds ignoreslomo
        endif
        SE_SetProps career_menu_jaw_rot_angle = 0.0
        SE_SetProps career_menu_jaw_pos = (404.861, -99.4854) time = 0.02 motion = linear
        SE_SetProps career_menu_hand_pos = (80.5975, 63.7822) time = 0.01
        SE_SetProps career_menu_jaw_rot_angle = 17.0 time = 0.02 motion = linear
        SE_WaitProps
        SE_SetProps career_skull_anim_scale = (1.1, 1.1) time = 0.02
        SE_WaitProps
        SE_SetProps career_menu_hand_pos = (47.5975, 50.7822) time = 0.05 motion = linear
        SE_SetProps career_menu_jaw_pos = (340.861, -70.4854) time = 0.05 motion = linear
        SE_WaitProps
        SE_SetProps career_skull_anim_scale = (1.0, 1.0) time = 0.02
        SE_SetProps career_menu_jaw_rot_angle = -15.0 time = 0.01 motion = ease_in
        SE_WaitProps
        SE_SetProps career_menu_hand_pos = (80.5975, 63.7822) time = 0.01
        SE_SetProps career_menu_jaw_pos = (404.861, -99.4854) time = 0.01
        SE_WaitProps
        SE_SetProps career_menu_jaw_rot_angle = -10.0 time = 0.02 motion = ease_in
        SE_WaitProps
        SE_SetProps career_menu_jaw_rot_angle = -12.0 time = 0.01 motion = ease_out
        SE_WaitProps
        SE_SetProps career_menu_jaw_rot_angle = 0.0 time = 1.5 motion = ease_out
        SE_WaitProps
        SE_SetProps career_menu_jaw_rot_angle = 2.0 time = 0.02 motion = ease_in
        SE_WaitProps
        SE_SetProps career_menu_jaw_rot_angle = -1.0 time = 0.02 motion = ease_in
        SE_WaitProps
        SE_SetProps career_menu_jaw_rot_angle = 0.0 time = 0.02 motion = linear
        i = (<i> + 1)
        if (<i> > 2)
            i = 0
        endif
    repeat
endscript

// se quita cuando ya no hay lista nuestra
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
        pos = (640.0, 360.0)
        just = [ center center ]
        z_priority = 5
    }
    // solo las pantallas de WoR: en nuestros submenus vale cualquier mando, como en el menu principal
    if (<exclusive> = 1)
        SetScreenElementProps id = re_wt_front exclusive_device = ($primary_controller)
    endif
    if (<main> = 1)
        // menu_items de su main_menu_layout: debajo del logotipo, de y 292 a 620
        CreateScreenElement {
            type = vmenu
            parent = re_wt_front
            id = current_menu
            dims = (450.0, 330.0)
            pos = (385.6, 292.0)
            just = [ center top ]
            internal_just = [ center top ]
            z_priority = 6
        }
    else
        // menu_items de su menu_frontend
        CreateScreenElement {
            type = vmenu
            parent = re_wt_front
            id = current_menu
            dims = (480.0, 400.0)
            pos = (350.0, 380.0)
            just = [ center center ]
            internal_just = [ center center ]
            z_priority = 6
        }
    endif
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
    re_wt_m_entrada
endscript

// titulo de un submenu, encima de la lista
script re_wt_front_title_surface text = w"" surface = opciones
    CreateScreenElement {
        type = TextBlockElement
        parent = re_wt_front
        id = re_wt_title
        font = fontgrid_text_A11_Large
        text = <text>
        pos = (350.0, 118.0)
        dims = (520.0, 70.0)
        just = [ center center ]
        internal_just = [ center center ]
        fit_width = #0xd87251d6    // scale each line if larger
        fit_height = #0x044f94fb   // scale down if larger
        rgba = @colores.titulo@
        z_priority = 6
    }
endscript

// Una fila: la de WoR (menurow_plano; sus pantallas cambian el texto y el color por sus propiedades) con su letra y, de
// barra del foco, su garabato.
script re_wt_frontend_item text = w"" rgba = @colores.menu@ handlers = [ ] pos = (0.0, 0.0)
    h = 48.0
    if ($re_wt_front_main = 1)
        h = 44.0
    endif
    CreateScreenElement {
        type = descinterface
        parent = current_menu
        desc = "menurow_plano"
        just = [ center center ]
        autosizedims = false
        dims = (((1.0, 0.0) * 450.0) + ((0.0, 1.0) * <h>))
        menurow_just = [ center center ]
        menurow_internal_just = [ center center ]
        menurow_txt_item_text = <text>
        menurow_txt_item_font = fontgrid_text_a6
        menurow_txt_item_rgba = <rgba>
        menurow_txt_item_dims = (((1.0, 0.0) * 450.0) + ((0.0, 1.0) * (<h> * 1.25)))
        menurow_highlight_bar_alpha = 0.0
        event_handlers = <handlers>
        tags = { rgba = <rgba> }
    }
    Change re_wt_front_rows = ($re_wt_front_rows + 1)
    return item_id = <id>
endscript

// todas las filas puestas: si no caben, se aprietan
script re_wt_front_done
    if NOT ScreenElementExists id = current_menu
        return
    endif
    if NOT GetScreenElementChildren id = current_menu
        return
    endif
    GetArraySize <children>
    max_h = 48.0
    room = 400.0
    if ($re_wt_front_main = 1)
        max_h = 44.0
        room = 330.0
    endif
    if (<array_size> > 11)
        if ($re_wt_front_main = 0)
            re_wt_front_scroll
            return
        endif
    endif
    h = (<room> / <array_size>)
    if (<h> > <max_h>)
        h = <max_h>
    endif
    i = 0
    begin
        row = (<children> [ <i> ])
        <row> :SE_SetProps {
            autosizedims = false
            dims = (((1.0, 0.0) * 450.0) + ((0.0, 1.0) * <h>))
            menurow_txt_item_dims = (((1.0, 0.0) * 450.0) + ((0.0, 1.0) * (<h> * 1.25)))
        }
        i = (<i> + 1)
    repeat <array_size>
endscript

// Lista larga (videos, indice de la ayuda): once filas a la vista, con la elegida hacia el centro
script re_wt_front_scroll focus_id = none
    if NOT GetScreenElementChildren id = current_menu
        return
    endif
    GetArraySize <children>
    sel = 0
    i = 0
    begin
        if ((<children> [ <i> ]) = <focus_id>)
            sel = <i>
        endif
        i = (<i> + 1)
    repeat <array_size>
    top = (<sel> - 5)
    if (<top> > (<array_size> - 11))
        top = (<array_size> - 11)
    endif
    if (<top> < 0)
        top = 0
    endif
    y = (380.0 + (35.0 * (((<array_size> - 1) * 0.5) - (<top> + 5))))
    SetScreenElementProps id = current_menu pos = (((1.0, 0.0) * 350.0) + ((0.0, 1.0) * <y>)) dims = (((1.0, 0.0) * 480.0) + ((0.0, 1.0) * (35.0 * <array_size>)))
    i = 0
    begin
        row_a = 1.0
        if (<i> < <top>)
            row_a = 0.0
        elseif (<i> > (<top> + 10))
            row_a = 0.0
        endif
        row = (<children> [ <i> ])
        <row> :SE_SetProps {
            autosizedims = false
            dims = (450.0, 35.0)
            menurow_txt_item_dims = (450.0, 40.0)
            alpha = <row_a>
        }
        i = (<i> + 1)
    repeat <array_size>
endscript

script re_wt_front_focus
    Obj_GetID
    if ($re_wt_front_main = 0)
        if ($re_wt_front_rows > 11)
            re_wt_front_scroll focus_id = <ObjID>
        endif
    endif
    <ObjID> :SE_SetProps menurow_txt_item_rgba = @colores.menu_foco@
    re_wt_hl_on id = <ObjID>
endscript

script re_wt_front_unfocus
    Obj_GetID
    <ObjID> :GetSingleTag rgba
    <ObjID> :SE_SetProps menurow_txt_item_rgba = <rgba> menurow_highlight_bar_alpha = 0.0
    KillSpawnedScript name = re_wt_hl_jump
endscript

// ------------------------------------------------------------------------------- garabato
// mainmenu_focus del juego: el garabato, del ancho de las letras mas 100, baja 10 y vuelve
script re_wt_hl_on id = none
    row_id = <id>
    <row_id> :SE_GetProps
    bh = (<menurow_txt_item_dims> [ 1 ])
    if NOT ScreenElementExists id = re_wt_hl_ruler
        row_text = <menurow_txt_item_text>
        CreateScreenElement {
            type = TextElement
            parent = root_window
            id = re_wt_hl_ruler
            font = fontgrid_text_a6
            text = <row_text>
            pos = (0.0, -3000.0)
            alpha = 0.0
        }
    else
        SetScreenElementProps id = re_wt_hl_ruler text = <menurow_txt_item_text>
    endif
    GetScreenElementDims id = re_wt_hl_ruler
    tw = (<width> * 1.0)
    th = (<height> * 1.0)
    if (<th> > <bh>)
        tw = (<tw> * (<bh> / <th>))
    endif
    if (<tw> > 450.0)
        tw = 450.0
    endif
    // la barra cuelga de la esquina de arriba a la izquierda del texto (450 de ancho): su centro, en el del texto
    cy = (<bh> * 0.5)
    <row_id> :SE_SetProps {
        menurow_highlight_bar_dims = (((1.0, 0.0) * (<tw> + 100.0)) + ((0.0, 1.0) * (<bh> * 1.75)))
        menurow_highlight_bar_pos = (((1.0, 0.0) * 225.0) + ((0.0, 1.0) * <cy>))
        menurow_highlight_bar_alpha = 1.0
    }
    KillSpawnedScript name = re_wt_hl_jump
    SpawnScriptNow re_wt_hl_jump params = { id = <row_id> cy = <cy> }
endscript

script re_wt_hl_jump id = none cy = 27.0
    SetScriptCannotPause
    if NOT ScreenElementExists id = <id>
        return
    endif
    <id> :SE_SetProps menurow_highlight_bar_pos = (((1.0, 0.0) * 225.0) + ((0.0, 1.0) * (<cy> - 10.0))) time = 0.05
    <id> :SE_WaitProps
    if NOT ScreenElementExists id = <id>
        return
    endif
    <id> :SE_SetProps menurow_highlight_bar_pos = (((1.0, 0.0) * 225.0) + ((0.0, 1.0) * <cy>)) time = 0.05
endscript

script re_wt_hl_off id = none
    if ScreenElementExists id = <id>
        <id> :SE_SetProps menurow_highlight_bar_alpha = 0.0
    endif
endscript
