// Artista y titulo al empezar la cancion con la plantilla del juego (qb/uidesc_wt_song_intro, pieza "titulo"). Es el
// intro_song_info de WoR con otra plantilla: mismos tiempos (current_intro). Las jam sessions siguen con el de WoR.

int re_wt_intro = 1              // 0 = el de WoR

hook intro_song_info

script intro_song_info
    if ($re_wt_intro = 0)
        re_orig_intro_song_info <...>
        return
    endif
    Playlist_GetCurrentSong
    if (<current_song> = jamsession)
        re_orig_intro_song_info <...>
        return
    endif
    begin
        GetSongTimeMs
        if (($current_intro.song_title_start_time + $current_intro_starttime) < <time>)
            break
        endif
        Wait 1 gameframe
    repeat
    if ($current_intro.song_title_on_time = 0)
        return
    endif
    Playlist_GetCurrentSong
    get_song_title song = <current_song>
    get_song_artist_text song = <current_song>
    get_song_artist song = <current_song>
    re_wt_load_fonts
    if ScreenElementExists id = intro_container
        DestroyScreenElement id = intro_container
    endif
    CreateScreenElement {
        parent = root_window
        id = intro_container
        type = descinterface
        desc = "wt_song_intro"
        alpha = 0
        z_priority = 500
        intro_artist_text = <song_artist>
        intro_title_text = <song_title>
        intro_performed_text = <song_artist_text>
    }
    fade = ($current_intro.song_title_fade_time / 1000.0)
    intro_container :se_setprops alpha = 1 time = <fade>
    intro_container :se_waitprops
    Wait ($current_intro.song_title_on_time / 1000.0) seconds
    intro_container :se_setprops alpha = 0 time = <fade>
    intro_container :se_waitprops
    DestroyScreenElement id = intro_container
endscript
