// Lista de canciones de Smash Hits: el icono del juego del que sale cada cancion (ALL_GH en su lista) y el titulo del menu
// de una cancion. Las de Smash Hits llevan el del juego del que salieron: la tabla la hace estilo.py con la lista de su disco.

script re_wt_song_icon ui_struct = { }
    song = (<ui_struct>.song_checksum)
    if song_is_jamsession song = <song>
        return icon = icon_ght
    endif
    @iconos.de_smash_hits@
    // las demas, el de su categoria (carpeta icon/, src/mods/game_icons.hpp)
    icon = icon_gh6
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
