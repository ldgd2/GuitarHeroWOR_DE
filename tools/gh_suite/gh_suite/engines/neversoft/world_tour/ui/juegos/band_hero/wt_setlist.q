// Lista de canciones de Band Hero. La logica y el orden son de WoR; las plantillas, colores y animaciones son de Band Hero.

hook songlist_create songlist_item_focus songlist_update_sticky_header songlist_options_create_menu_options

int re_wt_set_on = 0

script songlist_create
    re_wt_load_fonts
    Change g_songlist_item_focus_rgba = [ 255 255 255 255 ]
    Change g_songlist_item_unfocus_rgba = [ 225 215 255 255 ]
    Change g_songlist_sub_item_focus_rgba = [ 255 215 245 255 ]
    Change g_songlist_sub_item_unfocus_rgba = [ 127 114 196 255 ]
    Change g_songlist_options_item_focus_rgba = [ 255 255 255 255 ]
    Change g_songlist_options_item_unfocus_rgba = [ 225 215 255 255 ]
    Change g_songlist_options_item_invalid_rgba = [ 125 110 145 255 ]
    Change re_wt_set_on = 1
    if GotParam mode
        if (<mode> = music_store)
            Change re_wt_set_on = 0
        endif
    endif
    re_orig_songlist_create <...>
    re_wt_anima id = songlist alias = alias_bkg_anim que = ui_alphablast
    re_wt_anima id = songlist alias = alias_headline_magic que = ui_anim_glitter con = { max_interval = 0.3 color = [ 61 218 250 200 ] }
    re_wt_anima id = SongList_detail alias = alias_glitter_head_1 que = ui_anim_glitter con = { max_interval = 0.5 color = [ 17 114 152 200 ] }
    re_wt_anima id = SongList_detail alias = alias_glitter_head_2 que = ui_anim_glitter con = { max_interval = 0.5 color = [ 17 114 152 200 ] }
endscript

// la categoria sola: WoR le anade el orden ("Band Hero (FUENTE)")
script songlist_update_sticky_header alpha = 1
    re_orig_songlist_update_sticky_header <...>
    if ($re_wt_set_on = 1)
        if (<alpha> = 1)
            text = (<header_struct>.header_text)
            if StructureContains structure = <header_struct> header_text_override
                text = (<header_struct>.header_text_override)
            endif
            songlist :SE_SetProps songlist_sticky_header_text = <text>
        endif
    endif
endscript

// El hueco de arriba del panel derecho es para la lista de reproduccion: sin ella, el juego de la cancion elegida
script songlist_item_focus
    re_orig_songlist_item_focus <...>
    if ($re_wt_set_on = 0)
        return
    endif
    if ScreenElementExists id = SongList_detail
        SongList_detail :SE_SetProps songlist_detail_source_text_text = (<ui_struct>.song_source_txt)
    endif
    re_wt_set_juego ui_struct = <ui_struct>
endscript

script re_wt_set_juego
    if ScreenElementExists id = re_wt_juego
        DestroyScreenElement id = re_wt_juego
    endif
    GetArraySize $current_playlist
    if (<array_size> > 0)
        return
    endif
    if NOT StructureContains structure = <ui_struct> song_source
        return
    endif
    source = (<ui_struct>.song_source)
    icon = none
    GetArraySize $gh_songlist
    i = 0
    begin
        if ((($gh_songlist [ <i> ]).crc) = <source>)
            if StructureContains structure = ($gh_songlist [ <i> ]) icon
                icon = (($gh_songlist [ <i> ]).icon)
            endif
            break
        endif
        i = (<i> + 1)
    repeat <array_size>
    if (<icon> = none)
        return
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = songlist
        id = re_wt_juego
        pos = (934.0, 276.0)
        dims = (490.0, 190.0)
        just = [ center center ]
        z_priority = 30
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_wt_juego
        texture = <icon>
        pos = (245.0, 78.0)
        dims = (124.0, 124.0)
        just = [ center center ]
        z_priority = 31
    }
    CreateScreenElement {
        type = TextBlockElement
        parent = re_wt_juego
        font = bh_title_a1
        text = (<ui_struct>.song_source_txt)
        pos = (245.0, 168.0)
        dims = (470.0, 40.0)
        just = [ center center ]
        internal_just = [ center center ]
        fit_width = #0xd87251d6
        fit_height = #0x044f94fb
        rgba = [ 255 255 255 255 ]
        use_shadow = true
        shadow_rgba = [ 35 10 60 255 ]
        shadow_offs = (2.0, 2.0)
        z_priority = 31
    }
endscript

// Ventana de opciones de la cancion (de WoR, Band Hero no la tiene): el script fija 400 de ancho al texto y las
// opciones largas se encogen. Todas con el mismo tamano, que quepan, y la barra suave de la lista de Band Hero.
script songlist_options_create_menu_options
    re_orig_songlist_options_create_menu_options <...>
    if ($re_wt_set_on = 1)
        re_wt_opc_filas
    endif
endscript

script re_wt_opc_filas
    if NOT ScreenElementExists id = songlist_options_vmenu
        return
    endif
    GetScreenElementChildren id = songlist_options_vmenu
    if NOT GotParam children
        return
    endif
    GetArraySize <children>
    i = 0
    begin
        fila = (<children> [ <i> ])
        <fila> :SE_SetProps menurow_txt_item_dims = (600.0, 40.0) menurow_scale = (0.75, 0.75)
        if <fila> :Desc_ResolveAlias name = alias_menurow_highlight_bar
            <resolved_id> :SE_SetProps texture = white rgba = [ 150 60 200 150 ] dims = (600.0, 46.0) pos = (300.0, -3.0)
        endif
        i = (<i> + 1)
    repeat <array_size>
endscript
