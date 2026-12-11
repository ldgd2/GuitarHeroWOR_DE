// Sala de banda de Band Hero: fondo pop con burbujas animadas y cuatro marcos brillantes.

hook ui_create_band_lobby make_character_selection_menu make_generic_menu band_lobby_create_viewport_and_menus band_lobby_update_menu band_lobby_submenu_change_focus

// WoR pone a cada musico los efectos del escenario de fondo (brillo, bloom): sobre el fondo claro de Band Hero salian
// lavados y verdosos. Aqui van limpios, como en el juego
script band_lobby_create_viewport_and_menus
    re_orig_band_lobby_create_viewport_and_menus <...>
    i = 0
    begin
        FormatText checksumname = viewport "band_viewport_%i" i = <i>
        if ScreenElementExists id = <viewport>
            ScreenFX_ClearFXInstances viewport = <viewport>
        endif
        i = (<i> + 1)
    repeat 4
    // el brillo de diamante de cada corona, como en Band Hero (anim_bling_horizontal_sm_crown)
    i = 0
    begin
        FormatText checksumname = datos "band_lobby_submenu_data_%d" d = <i>
        desc = ($<datos>.desc_id)
        if ScreenElementExists id = <desc>
            if <desc> :Desc_ResolveAlias name = alias_diamondbling param = brillo
                <brillo> :Obj_SpawnScript anim_bling_horizontal_sm_crown params = { minwidth = 4 maxwidth = 8 maxtime = 0.5 }
            endif
        endif
        i = (<i> + 1)
    repeat 4
endscript

script ui_create_band_lobby
    re_wt_load_fonts
    re_orig_ui_create_band_lobby <...>
    re_wt_burbujas i = 1 arriba = 10.0 derecha = 10.0 abajo = 5.0 izquierda = 10.0
    re_wt_burbujas i = 2 arriba = 5.0 derecha = 10.0 abajo = 5.0 izquierda = 10.0
    re_wt_burbujas i = 3 arriba = 15.0 derecha = 5.0 abajo = 5.0 izquierda = 15.0
    re_wt_burbujas i = 4 arriba = 5.0 derecha = 10.0 abajo = 5.0 izquierda = 10.0
    re_wt_anima id = band_lobby_desc_id alias = alias_grad_bar_overlay1 que = anim_1280_loop_L con = { time = 30.0 startpos = (0.0, 0.0) }
    // WoR los deja detras de su fondo, que tiene huecos; aqui van delante del panel de Band Hero
    i = 0
    begin
        FormatText checksumname = viewport "band_viewport_%i" i = <i>
        if ScreenElementExists id = <viewport>
            SetScreenElementProps id = <viewport> z_priority = 1.5 dims = (220.0, 405.0) pos = (4.0, 0.0)
        endif
        i = (<i> + 1)
    repeat 4
endscript

// burbujas de luz que salen de los bordes de cada marco
script re_wt_burbujas
    FormatText checksumname = al "alias_top_emit%i" i = <i>
    re_wt_anima id = band_lobby_desc_id alias = <al> que = ui_anim_carbonate con = { max_interval = 1 float_time = 1 start_dims = ((1.0, 1.0) * <arriba>) }
    FormatText checksumname = al "alias_right_emit%i" i = <i>
    re_wt_anima id = band_lobby_desc_id alias = <al> que = ui_anim_carbonate con = { max_interval = 1 float_time = 3 start_dims = ((1.0, 1.0) * <derecha>) }
    FormatText checksumname = al "alias_bottom_emit%i" i = <i>
    re_wt_anima id = band_lobby_desc_id alias = <al> que = ui_anim_carbonate con = { max_interval = 1 float_time = 3 start_dims = ((1.0, 1.0) * <abajo>) }
    FormatText checksumname = al "alias_left_emit%i" i = <i>
    re_wt_anima id = band_lobby_desc_id alias = <al> que = ui_anim_carbonate con = { max_interval = 1 float_time = 3 start_dims = ((1.0, 1.0) * <izquierda>) }
endscript

script make_character_selection_menu
    re_wt_load_fonts
    re_orig_make_character_selection_menu <...>
    return <...>
endscript

script make_generic_menu
    re_wt_load_fonts
    re_orig_make_generic_menu <...>
    return <...>
endscript

// Filas de cada columna, como las de Band Hero (text_item_font_swap): la elegida en su letra de titulo punteada y en
// blanco; las demas en la letra de texto con espaciado 5 y en lila. WoR las crea aplastadas (escala interna 0.40 x 0.52),
// con sombra negra y en dorado GH6_gold.
script band_lobby_update_menu
    re_orig_band_lobby_update_menu <...>
    if GotParam submenu_index
        re_wt_sala_filas submenu_index = <submenu_index>
    endif
endscript

script re_wt_sala_filas
    menu = ($band_lobby_viewport_menus [ <submenu_index> ])
    if NOT ScreenElementExists id = <menu>
        return
    endif
    GetScreenElementChildren id = <menu>
    if NOT GotParam children
        return
    endif
    filas = <children>
    GetArraySize <filas>
    n = <array_size>
    i = 0
    begin
        fila = (<filas> [ <i> ])
        foco = 0
        if IsScreenElementInFocus id = <fila>
            foco = 1
        endif
        re_wt_sala_textos id = <fila> foco = <foco>
        i = (<i> + 1)
    repeat <n>
endscript

// el texto de una fila: letra, espaciado y color de Band Hero
script re_wt_sala_estilo foco = 0
    if (<foco> = 1)
        <id> :SE_SetProps font = bh_title_a1 font_spacing = 0 rgba = [ 255 255 255 255 ] internal_scale = (0.42, 0.42) shadow_rgba = [ 0 0 0 0 ] time = 0.05 motion = ease_in
    else
        <id> :SE_SetProps font = fontgrid_text_a1 font_spacing = 5 rgba = [ 225 215 255 255 ] internal_scale = (0.38, 0.42) shadow_rgba = [ 0 0 0 0 ]
    endif
endscript

script band_lobby_submenu_change_focus
    re_orig_band_lobby_submenu_change_focus <...>
    obj_getid
    foco = 0
    if (<focus_type> = focus)
        foco = 1
    endif
    re_wt_sala_textos id = <ObjID> foco = <foco>
endscript

// los textos de una fila (los de dentro del menu horizontal de "Unirte" solo cambian de color) y su barra de luz
script re_wt_sala_textos escala = 1 foco = 0
    GetScreenElementChildren id = <id>
    if NOT GotParam children
        return
    endif
    hijos = <children>
    GetArraySize <hijos>
    n = <array_size>
    j = 0
    begin
        hijo = (<hijos> [ <j> ])
        GetScreenElementProps id = <hijo>
        if GotParam font
            if (<escala> = 1)
                re_wt_sala_estilo id = <hijo> foco = <foco>
            else
                <hijo> :SE_SetProps rgba = [ 255 255 255 255 ] shadow_rgba = [ 0 0 0 0 ]
            endif
        elseif GotParam texture
            if (<texture> = light_bar)
                <hijo> :SE_SetProps rgba = [ 190 110 195 255 ]
            endif
        else
            re_wt_sala_textos id = <hijo> escala = 0 foco = <foco>
        endif
        RemoveParameter font
        RemoveParameter texture
        j = (<j> + 1)
    repeat <n>
endscript
