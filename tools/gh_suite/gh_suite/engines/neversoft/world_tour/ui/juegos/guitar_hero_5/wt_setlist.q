// Lista de canciones de Guitar Hero 5. La lista, el orden y elegir son de WoR; las plantillas, del juego (estilo.py).
// Aqui, los colores de las filas (globales g_songlist_* del juego) y los dibujos que se mueven.

hook songlist_create songlist_item_focus songlist_update_sticky_header

int re_wt_set_on = 0

script songlist_create
    re_wt_load_fonts
    Change g_songlist_item_focus_rgba = [ 255 255 255 255 ]
    Change g_songlist_item_unfocus_rgba = [ 190 225 230 255 ]
    Change g_songlist_sub_item_focus_rgba = [ 190 235 250 255 ]
    Change g_songlist_sub_item_unfocus_rgba = [ 95 145 152 255 ]
    Change g_songlist_options_item_focus_rgba = [ 255 255 255 255 ]
    Change g_songlist_options_item_unfocus_rgba = [ 190 225 230 255 ]
    Change g_songlist_options_item_invalid_rgba = [ 100 110 115 255 ]
    Change re_wt_set_on = 1
    if GotParam mode
        if (<mode> = music_store)
            Change re_wt_set_on = 0
        endif
    endif
    re_orig_songlist_create <...>
    re_wt_anima id = songlist alias = alias_songlist_BG_illo que = ui_shakey_02
    re_wt_anima id = songlist alias = alias_songlist_BG_illo que = ui_frazzmatazz_02
    re_wt_anima id = songlist alias = alias_header_anim que = ui_shakey_02
    re_wt_anima id = songlist alias = alias_header_anim que = ui_frazzmatazz_02
endscript

// la categoria sola: WoR le anade el orden ("Guitar Hero 5 (FUENTE)")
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
        font = fontgrid_title_a1
        text = (<ui_struct>.song_source_txt)
        pos = (245.0, 168.0)
        dims = (470.0, 40.0)
        just = [ center center ]
        internal_just = [ center center ]
        fit_width = #0xd87251d6
        fit_height = #0x044f94fb
        rgba = [ 20 60 68 255 ]
        z_priority = 31
    }
endscript
