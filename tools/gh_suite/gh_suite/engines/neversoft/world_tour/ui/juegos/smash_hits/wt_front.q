// Como se dibujan los menus en Smash Hits: pantallas planas (main_menu_layout y menu_frontend del juego). El principal, con
// el logotipo en el medio; los demas, con el cartel alado a la derecha. Sustituye a tools/wt_ui/wt_front.q.
//
// El fondo (re_wt_fondo) va aparte de la lista (re_wt_front): entre una pantalla y la siguiente pasan unos fotogramas y
// sin el se veia el escenario de WoR.

int re_wt_front_main = 0         // 1 = la lista puesta es la del menu principal
int re_wt_front_rows = 0

// pantallas de WoR que se dibujan asi (found = 0: la pantalla se queda con el aspecto de WoR)
script re_wt_shell_view screen_id = none
    switch <screen_id>
        case options_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_gameplay_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_data_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_game_setup_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_progression_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case training_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case hor_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case art_gallery_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_videos_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case leaderboard_inst_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case options_help_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case help_index_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        // menus propios de re-wor (qb/options_graphics.q, options_visual.q) y submenus de WoR. Controls no: su menu va
        // invisible debajo de su panel
        case re_gfx_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case re_vis_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case re_acc_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case re_acc_new_menu_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case mainmenu_play_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
        case mainmenu_create_id
            return found = 1 surface = guitarrista cam = opciones spacing = 0
    endswitch
    return found = 0 surface = principal cam = principal spacing = 0
endscript

script re_wt_sprite parent = none texture = white pos = (0.0, 0.0) dims = (1280.0, 720.0) z = 0
    CreateScreenElement {
        type = SpriteElement
        parent = <parent>
        texture = <texture>
        pos = <pos>
        dims = <dims>
        just = [ center center ]
        z_priority = <z>
    }
    return id = <id>
endscript

// el segundo fondo aparece y desaparece: los rayos parecen girar (bg_swap y frontend_bg_swap)
script re_wt_bg_swap
    SetScriptCannotPause
    begin
        SE_SetProps alpha = 0.0
        Wait 0.7 seconds ignoreslomo
        SE_SetProps alpha = 1.0
        Wait 0.7 seconds ignoreslomo
    repeat
endscript

// lo mismo en las pantallas que son plantillas de WoR: avisos y lista de canciones
script re_wt_bg2_swap
    SetScriptCannotPause
    begin
        SE_SetProps wt_bg2_alpha = 0.0
        Wait 0.7 seconds ignoreslomo
        SE_SetProps wt_bg2_alpha = 1.0
        Wait 0.7 seconds ignoreslomo
    repeat
endscript

script re_wt_fondo_on main = 0
    if ScreenElementExists id = re_wt_fondo
        re_wt_fondo :GetSingleTag main_bg
        if (<main_bg> = <main>)
            return
        endif
        re_wt_fondo :Die
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_wt_fondo
        dims = (1280.0, 720.0)
        pos = (0.0, 0.0)
        just = [ left top ]
        z_priority = -100
        tags = { main_bg = <main> }
    }
    if (<main> = 1)
        re_wt_sprite parent = re_wt_fondo texture = wt_bg_a pos = (640.0, 360.0) z = -100
        re_wt_sprite parent = re_wt_fondo texture = wt_bg_b pos = (640.0, 360.0) z = -99
        RunScriptOnScreenElement id = <id> re_wt_bg_swap
        re_wt_sprite parent = re_wt_fondo texture = wt_main_objects pos = (635.3, 363.6) z = -98
        re_wt_sprite parent = re_wt_fondo texture = wt_logo pos = (637.4, 197.7) dims = (580.0, 280.0) z = -97
    else
        re_wt_sprite parent = re_wt_fondo texture = wt_front_a pos = (640.0, 360.0) z = -100
        re_wt_sprite parent = re_wt_fondo texture = wt_front_b pos = (640.0, 360.0) z = -99
        RunScriptOnScreenElement id = <id> re_wt_bg_swap
        re_wt_sprite parent = re_wt_fondo texture = wt_wings pos = (883.2, 201.7) dims = (600.0, 512.0) z = -98
        re_wt_sprite parent = re_wt_fondo texture = wt_front_objects pos = (308.1, 411.6) dims = (616.0, 616.0) z = -97
    endif
    KillSpawnedScript name = re_wt_fondo_watch
    SpawnScriptNow re_wt_fondo_watch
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

// crea la lista vacia; current_menu pasa a ser ella
script re_wt_frontend_begin surface = guitarrista cam = opciones spacing = 0 title = w"" exclusive = 0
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
        z_priority = 5
    }
    // solo las pantallas de WoR: en nuestros submenus vale cualquier mando, como en el menu principal
    if (<exclusive> = 1)
        SetScreenElementProps id = re_wt_front exclusive_device = ($primary_controller)
    endif
    if (<main> = 1)
        CreateScreenElement {
            type = vmenu
            parent = re_wt_front
            id = current_menu
            dims = (450.0, 400.0)
            pos = (636.2, 307.0)
            just = [ center top ]
            internal_just = [ center top ]
            z_priority = 6
        }
    else
        CreateScreenElement {
            type = vmenu
            parent = re_wt_front
            id = current_menu
            dims = (560.0, 390.0)
            pos = (885.0, 452.0)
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
endscript

// titulo en la cinta del cartel
script re_wt_front_title_surface text = w"" surface = guitarrista
    CreateScreenElement {
        type = TextBlockElement
        parent = re_wt_front
        id = re_wt_title
        font = fontgrid_text_A11_Large
        text = <text>
        pos = (885.2, 226.7)
        dims = (400.0, 60.0)
        just = [ center center ]
        internal_just = [ center center ]
        fit_width = #0xd87251d6    // scale each line if larger
        fit_height = #0x044f94fb   // scale down if larger
        rgba = [ 206 197 161 255 ]
        use_shadow = true
        shadow_rgba = [ 20 20 20 255 ]
        shadow_offs = (3.0, 3.0)
        z_priority = 6
    }
endscript

// Una fila. Es la plantilla de fila de WoR: sus pantallas cambian el texto y el color por esas propiedades.
script re_wt_frontend_item text = w"" rgba = @colores.fila@ handlers = [ ] pos = (0.0, 0.0)
    h = 52.0
    if ($re_wt_front_main = 1)
        h = 41.6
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
        menurow_txt_item_dims = (370.0, 50.0)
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
    max_h = 52.0
    room = 390.0
    if ($re_wt_front_main = 1)
        max_h = 41.6
        room = 340.0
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
    text_h = (<h> * 0.96)
    if (<text_h> > 50.0)
        text_h = 50.0
    endif
    if ($re_wt_front_main = 1)
        text_h = (<h> * 1.16)
    endif
    i = 0
    begin
        row = (<children> [ <i> ])
        <row> :SE_SetProps {
            autosizedims = false
            dims = (((1.0, 0.0) * 450.0) + ((0.0, 1.0) * <h>))
            menurow_txt_item_dims = (((1.0, 0.0) * 450.0) + ((0.0, 1.0) * <text_h>))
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
    y = (452.0 + (35.0 * (((<array_size> - 1) * 0.5) - (<top> + 5))))
    SetScreenElementProps id = current_menu pos = (((1.0, 0.0) * 885.0) + ((0.0, 1.0) * <y>)) dims = (((1.0, 0.0) * 560.0) + ((0.0, 1.0) * (35.0 * <array_size>)))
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
            menurow_txt_item_dims = (450.0, 33.0)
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
    <ObjID> :SE_SetProps menurow_txt_item_rgba = @colores.foco@ menurow_highlight_bar_alpha = 0.0
    re_wt_hl_on id = <ObjID>
endscript

script re_wt_front_unfocus
    Obj_GetID
    <ObjID> :SE_SetProps menurow_txt_item_rgba = @colores.fila@ menurow_highlight_bar_alpha = 0.0
    re_wt_hl_off id = <ObjID>
endscript

// ------------------------------------------------------------------------------- estrellas
// Las dos estrellas que giran a los lados de la fila elegida (BX_HighlightStars). Cuelgan del texto de la fila: asi siguen su
// giro (el ticket de la pausa va torcido), su escala y el desplazamiento de la lista.
script re_wt_hl_spin
    SetScriptCannotPause
    angle = 0
    begin
        angle = (<angle> + 36)
        SE_SetProps rot_angle = <angle> time = 0.1 ignoreslomo
        Wait 0.1 seconds ignoreslomo
        if (<angle> > 359)
            angle = 0
            SE_SetProps rot_angle = 0
        endif
    repeat
endscript

script re_wt_hl_star parent = none side = l z = 10
    CreateScreenElement {
        type = SpriteElement
        parent = <parent>
        local_id = <side>
        texture = wt_star
        pos = (0.0, 0.0)
        pos_anchor = [ center center ]
        just = [ center center ]
        dims = (46.0, 46.0)
        z_priority = <z>
    }
    RunScriptOnScreenElement id = <id> re_wt_hl_spin
endscript

script re_wt_hl_on id = none
    row_id = <id>       // CreateScreenElement cambia <id>
    if ($re_wt_fonts_loaded = 0)
        return
    endif
    if NOT <row_id> :desc_resolvealias name = alias_menurow_txt_item param = text_id
        return
    endif
    if NOT ScreenElementExists id = { <text_id> child = re_wt_hl }
        CreateScreenElement {
            type = ContainerElement
            parent = <text_id>
            local_id = re_wt_hl
            pos = (0.0, 0.0)
            pos_anchor = [ left top ]
            just = [ center center ]
            dims = (10.0, 10.0)
            z_priority = 700
        }
        hl_id = <id>
        re_wt_hl_star parent = <hl_id> side = l z = 700
        re_wt_hl_star parent = <hl_id> side = r z = 700
    endif
    re_wt_hl_place id = <row_id> text_id = <text_id>
    SetScreenElementProps id = { <text_id> child = re_wt_hl } alpha = 1.0
endscript

script re_wt_hl_off id = none
    if <id> :desc_resolvealias name = alias_menurow_txt_item param = text_id
        if ScreenElementExists id = { <text_id> child = re_wt_hl }
            SetScreenElementProps id = { <text_id> child = re_wt_hl } alpha = 0.0
        endif
    endif
endscript

// a los lados de las letras, no de su caja (que es mas ancha): se mide el texto suelto
script re_wt_hl_place id = none
    <id> :SE_GetProps
    bw = (<menurow_txt_item_dims> [ 0 ])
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
    if (<tw> > <bw>)
        tw = <bw>
    endif
    // en un texto la posicion cuenta desde su esquina
    SetScreenElementProps id = { <text_id> child = re_wt_hl } pos = (((0.5, 0.0) * <bw>) + ((0.0, 0.5) * <bh>))
    size = (<bh> * 0.92)
    if (<size> > 46.0)
        size = 46.0
    endif
    half = ((<tw> / 2.0) + (<size> * 0.7))
    SetScreenElementProps id = { <text_id> child = { re_wt_hl child = l } } pos = ((-1.0, 0.0) * <half>) dims = ((1.0, 1.0) * <size>)
    SetScreenElementProps id = { <text_id> child = { re_wt_hl child = r } } pos = ((1.0, 0.0) * <half>) dims = ((1.0, 1.0) * <size>)
endscript
