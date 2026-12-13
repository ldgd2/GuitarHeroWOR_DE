// =============================================================================
// wt_setlist.q - la lista de canciones de World Tour (ui_setlist) sobre la de WoR
//
// La lista, el orden, las paginas, los repertorios y elegir cancion son de WoR (songlist_*). Cambian:
//   - la plantilla: pergamino, cenefas, corona y barra de WT (tools/wt_ui/descs.py, lista());
//   - las filas: "TITULO artista, ano" en rojo y negro;
//   - la fila con el foco: pasa a la plantilla Setlist_B_info_desc (franja roja y blanca con las puntuaciones de cada
//     dificultad), como ui_setlist_focus_song de WT.
// La tienda usa la misma pantalla y sigue con sus scripts.
// =============================================================================

int re_wt_row_h = 46
int re_wt_info_h = @lista.alto_foco@
name re_wt_unf_id = none        // fila que ha perdido el foco y aun no se ha encogido

hook songlist_create songlist_add_item songlist_item_focus songlist_item_unfocus songlist_update_sticky_header songlist_add_header
hook songlist_options_add_item songlist_options_focus songlist_options_unfocus

script songlist_create mode = play_song
    re_wt_load_fonts
    if (<mode = music_store)
        Change re_wt_set_on = 0
    else
        Change re_wt_set_on = 1
    endif
    re_orig_songlist_create <...>
    if NOT ScreenElementExists id = songlist
        return
    endif
    if (<mode = music_store)
        // la tienda conserva el sitio de la lista de WoR
        SetScreenElementProps id = songlist_smenu pos = (126.0, 129.657) dims = (500.0, 515.0)
        SetScreenElementProps id = songlist_detail_cont pos = (280.459, -72.0)
        return
    endif
    titles = @idiomas.lista@
    title = (<titles> [ ($re_lang_boot) ])
    songlist :SE_SetProps wt_title_text = <title>
    @lista.al_crear@
endscript

script re_wt_row_text
    title = (<ui_struct>.song_title)
    artist = (<ui_struct>.song_artist)
    if StructureContains structure = <ui_struct> song_year
        FormatText textname = text w"@lista.fila_ano@" t = <title> a = <artist> y = (<ui_struct>.song_year)
        FormatText textname = info w"@lista.foco_ano@" t = <title> a = <artist> y = (<ui_struct>.song_year)
    else
        FormatText textname = text w"@lista.fila@" t = <title> a = <artist>
        FormatText textname = info w"@lista.foco@" t = <title> a = <artist>
    endif
    return text = <text> info = <info>
endscript

script re_wt_header_text
    text = (<header_struct>.header_text)
    if StructureContains structure = <header_struct> header_text_override
        text = (<header_struct>.header_text_override)
    endif
    return text = <text>
endscript

// divisor fijo de arriba ("WORLD TOUR SONGS"): WoR le anade el orden y un color dorado
script songlist_update_sticky_header alpha = 1
    re_orig_songlist_update_sticky_header <...>
    if ($re_wt_set_on = 1)
        if (<alpha> = 1)
            re_wt_header_text header_struct = <header_struct>
            songlist :SE_SetProps songlist_sticky_header_text = <text>
        endif
    endif
endscript

script songlist_add_header
    re_orig_songlist_add_header <...>
    if ($re_wt_set_on = 1)
        re_wt_header_text header_struct = <header_struct>
        if GetScreenElementChildren id = current_menu
            GetArraySize <children>
            // la cabecera recien creada es la ultima fila
            row = (<children> [ (<array_size> - 1) ])
            <row> :SE_SetProps songlist_header_text_text = <text> autosizedims = false dims = (1000.0, 50.0)
        endif
    endif
endscript

script songlist_add_item
    re_orig_songlist_add_item <...>
    if ($re_wt_set_on = 1)
        re_wt_row_text ui_struct = <ui_struct>
        <id> :SE_SetProps {
            autosizedims = false
            dims = (((1.0, 0.0) * 1000.0) + ((0.0, 1.0) * $re_wt_row_h))
            songlist_item_text_text = <text>
        }
        @lista.icono_fila@
    endif
    return id = <id>
endscript

// puntuacion y estrellas de una dificultad en la franja blanca
script re_wt_info_diff diff = easy
    <id> :GetTags
    GetGlobalTagSongInfo song = <song> difficulty = <diff> part = <part>
    stars = 0
    score = 0
    if GotParam setlist_beststars
        stars = <setlist_beststars>
    endif
    if GotParam setlist_bestscore
        score = <setlist_bestscore>
    endif
    FormatText textname = score_text "%s" s = <score> usecommas
    alpha = 1.0
    if (<score> = 0)
        alpha = 0.25
        FormatText textname = score_text " "
    endif
    switch <diff>
        case beginner
            <id> :SE_SetProps score_beginner_text = <score_text> icon_difficulty_beginner_alpha = <alpha>
            star_alias = alias_setlist_b_stars_beginner
        case easy
            <id> :SE_SetProps score_easy_text = <score_text> icon_difficulty_easy_alpha = <alpha>
            star_alias = alias_setlist_b_stars_easy
        case medium
            <id> :SE_SetProps score_medium_text = <score_text> icon_difficulty_medium_alpha = <alpha>
            star_alias = alias_setlist_b_stars_medium
        case hard
            <id> :SE_SetProps score_hard_text = <score_text> icon_difficulty_hard_alpha = <alpha>
            star_alias = alias_setlist_b_stars_hard
        case expert
            <id> :SE_SetProps score_expert_text = <score_text> icon_difficulty_expert_alpha = <alpha>
            star_alias = alias_setlist_b_stars_expert
    endswitch
    if NOT <id> :Desc_ResolveAlias name = <star_alias>
        return
    endif
    if (<stars> < 1)
        <resolved_id> :SE_SetProps alpha = 0.0
        return
    endif
    if <resolved_id> :Desc_ResolveAlias name = alias_stars
        GetScreenElementChildren id = <resolved_id>
        GetArraySize <children>
        i = 0
        begin
            if NOT (<i> < <stars>)
                star = (<children> [ <i> ])
                <star> :SE_SetProps alpha = 0.0
            endif
            i = (<i> + 1)
        repeat <array_size>
    endif
endscript

script songlist_item_focus
    re_orig_songlist_item_focus <...>
    if ($re_wt_set_on = 0)
        return
    endif
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_wt_unfocus_pendiente nueva = <id>
    re_wt_row_text ui_struct = <ui_struct>
    <id> :SE_SetProps {
        desc = "setlist_b_info_desc"
        autosizedims = false
        dims = (((1.0, 0.0) * 1000.0) + ((0.0, 1.0) * $re_wt_info_h))
        setlist_info_title_artist_text = <info>
        setlist_info_title_artist_alpha = 1.0
        @lista.foco_props@
        instrument_icons_alpha = 0.0
        info_scores_container_alpha = 1.0
    }
    @lista.icono_foco@
    if song_is_jamsession song = (<ui_struct>.song_checksum)
        <id> :SE_SetProps info_scores_container_alpha = 0.0
    else
        if isSinglePlayerGame
            GetPlayerInfo 1 part
        else
            part = band
        endif
        song = (<ui_struct>.song_checksum)
        re_wt_info_diff id = <id> song = <song> part = <part> diff = beginner
        re_wt_info_diff id = <id> song = <song> part = <part> diff = easy
        re_wt_info_diff id = <id> song = <song> part = <part> diff = medium
        re_wt_info_diff id = <id> song = <song> part = <part> diff = hard
        re_wt_info_diff id = <id> song = <song> part = <part> diff = expert
    endif
    re_wt_setlist_scroll_bg
endscript

// WoR quita el foco en un fotograma y lo da en el siguiente: si la fila se encogiera ya, durante ese fotograma no hay
// franja, la lista se encoge, asoman las canciones de abajo y vuelven a irse. Se encoge cuando la nueva coge el foco
// (songlist_item_focus) o, si no llega ninguna (se sale de la lista), dos fotogramas despues.
script songlist_item_unfocus
    if ($re_wt_set_on = 0)
        re_orig_songlist_item_unfocus <...>
        return
    endif
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_wt_unfocus_pendiente nueva = <id>
    <id> :SetTags re_wt_ui = <ui_struct>
    Change re_wt_unf_id = <id>
    SpawnScriptNow re_wt_unfocus_tarde params = { id = <id> }
endscript

script re_wt_unfocus_tarde
    Wait 2 gameframes
    if ($re_wt_unf_id = <id>)
        re_wt_unfocus_pendiente
    endif
endscript

// encoge la fila pendiente (si no es la que coge el foco ahora)
script re_wt_unfocus_pendiente nueva = none
    id = $re_wt_unf_id
    if (<id> = none)
        return
    endif
    Change re_wt_unf_id = none
    if (<id> = <nueva>)
        return
    endif
    if NOT ScreenElementExists id = <id>
        return
    endif
    <id> :GetSingleTag re_wt_ui
    re_wt_unfocus_ahora id = <id> ui_struct = <re_wt_ui>
endscript

script re_wt_unfocus_ahora
    re_orig_songlist_item_unfocus <...>
    re_wt_row_text ui_struct = <ui_struct>
    <id> :SE_SetProps {
        desc = "songlist_item"
        autosizedims = false
        dims = (((1.0, 0.0) * 1000.0) + ((0.0, 1.0) * $re_wt_row_h))
        songlist_item_text_text = <text>
    }
    @lista.icono_fila@
    <id> :GetTags
    if GotParam playlist_index
        FormatText textname = pos_text "%i" i = (<playlist_index> + 1)
        <id> :SE_SetProps in_playlist_pos_alpha = 1.0 in_playlist_pos_text = <pos_text>
    endif
endscript

// el pergamino y las cenefas suben al bajar por la lista (la misma proporcion que el pulgar de la barra)
script re_wt_setlist_scroll_bg
    if NOT ScreenElementExists id = songlist_scrollbar_wgt
        return
    endif
    songlist_scrollbar_wgt :GetTags
    if NOT GotParam target_pos
        return
    endif
    if NOT GotParam scroll_height
        return
    endif
    if (<scroll_height> < 1)
        return
    endif
    y = (0.0 - (380.0 * ((<target_pos> [ 1 ]) / <scroll_height>)))
    off = ((0.0, 1.0) * <y>)
    @lista.fondo@
endscript

// menu de una cancion: letras granates sobre la tela blanca, como la dificultad de WT (Setlist_B_difficulty_desc)
script songlist_options_add_item
    if ($re_wt_set_on = 0)
        re_orig_songlist_options_add_item <...>
        return <...>
    endif
    re_orig_songlist_options_add_item <...> text_unfocus_color = @colores.opcion@ text_focus_color = @colores.opcion_foco@
    @lista.menu_cancion@
    if GetScreenElementChildren id = songlist_options_vmenu
        GetArraySize <children>
        row = (<children> [ (<array_size> - 1) ])
        <row> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6 menurow_txt_item_rgba = @colores.opcion@ menurow_txt_item_dims = (360.0, 40.0) z_priority = 10.0
    endif
endscript

// la barra de WoR suma luz y sobre la tela blanca borra la fila: aqui la elegida se marca solo con el rojo de WT
script songlist_options_focus
    if NOT GotParam id
        Obj_GetID
        id = <objid>
    endif
    re_orig_songlist_options_focus <...>
    if ($re_wt_set_on = 1)
        <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6 menurow_txt_item_rgba = @colores.opcion_foco@ menurow_highlight_bar_alpha = 0.0
    endif
endscript

script songlist_options_unfocus
    if NOT GotParam id
        Obj_GetID
        id = <objid>
    endif
    re_orig_songlist_options_unfocus <...>
    if ($re_wt_set_on = 1)
        <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6 menurow_txt_item_rgba = @colores.opcion@
    endif
endscript
