// Lista de canciones de Smash Hits: el icono del juego del que sale cada cancion (ALL_GH en su lista) y el titulo del menu
// de una cancion. Las tablas las hace estilo.py: la de Smash Hits, de su disco; la de los demas, de [iconos] de la ficha.

script re_wt_song_icon ui_struct = { }
    song = (<ui_struct>.song_checksum)
    icon = icon_gh6
    if song_is_jamsession song = <song>
        return icon = icon_ght
    endif
    @iconos.de_smash_hits@
    // contenido oficial descargado: la lista de WoR sabe de que juego es
    if StructureContains structure = <ui_struct> song_source
        source = (<ui_struct>.song_source)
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
    endif
    if NOT (<icon> = icon_gh6)
        return icon = <icon>
    endif
    if ArrayContains array = [ @iconos.de_wor@ ] contains = <song>
        return icon = icon_gh6
    endif
    // importadas (mods/songs): van en la lista de WoR, con su juego en album_title. Las que no dicen juego, o uno sin icono,
    // llevan el logotipo de Guitar Hero
    icon = gh_logo_generic
    if NOT StructureContains structure = $gh6_songlist_props <song>
        return icon = <icon>
    endif
    if NOT StructureContains structure = ($gh6_songlist_props.<song>) album_title
        return icon = <icon>
    endif
    album = ($gh6_songlist_props.<song>.album_title)
    @iconos.por_juego@
    return icon = <icon>
endscript

script re_wt_song_icon_focus
    songlist :SetTags re_wt_info = <info>
    re_wt_song_icon ui_struct = <ui_struct>
    <id> :SE_SetProps ALL_GH_texture = <icon>
endscript

// titulo del menu de una cancion: WoR copia el texto de la fila, con los colores de la lista
script re_wt_options_title
    songlist_options :GetSingleTag title_text
    songlist :GetSingleTag re_wt_info
    if NOT GotParam re_wt_info
        return
    endif
    if GotParam title_text
        songlist_options :SE_GetProps
        if (<songlist_options_text_text> = <title_text>)
            songlist_options :SE_SetProps songlist_options_text_text = <re_wt_info>
        endif
    endif
endscript
