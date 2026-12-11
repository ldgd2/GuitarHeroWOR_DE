// =============================================================================
// entradas.q - entradas de famosos de otros juegos (World Tour, GH5, Band Hero) en cualquier escenario.
//
// La cancion trae su entrada en el pak (tools/gh_suite/gh_suite/converting/cli/entradas.py):
//   <cancion>_re_intro        transicion (la tabla de scripts) con time, como las RushIntro de WoR
//   <cancion>_re_intro_clip   el clip de la banda y las camaras (camaras de momento: valen en todos los escenarios)
//   re_banda dentro de _re_intro: { vocalist = GH_Talent_ozzy ... } los famosos que salen en ella
// Con Options > Graphics > Celebrity Intros (re_gfx_v13) encendido y todos esos famosos importados, se ponen en
// la banda solo para esta cancion (la banda guardada en la partida no cambia) y se toca la entrada. Si falta
// alguno, la cancion empieza como siempre. Al reiniciar la cancion, entrada corta (la de WoR).
// =============================================================================

int re_entrada_banda = 0    // 1: hay famosos puestos en la banda por una entrada
// 0 hasta encontrar un momento seguro: persistent_band_create_character en plena partida o en un menu deja la
// logica del juego parada (prueba del 2026-12-07, ventana colgada en la carga). Con 0 la entrada la hace la banda.
int re_entrada_cambia_banda = 0

hook Transition_SelectTransition
script Transition_SelectTransition practice_intro = 0 restarting = 0
    hecho = 0
    if ($re_gfx_v13 = 1)
        if (<practice_intro> = 0)
            if (<restarting> = 0)
                if re_entrada_de_cancion
                    hecho = 1
                endif
            endif
        endif
    endif
    if (<hecho> = 1)
        return
    endif
    if ($re_entrada_banda = 1)
        if ($re_entrada_cambia_banda = 1)
            re_entrada_banda_guardada
        endif
    endif
    re_orig_Transition_SelectTransition practice_intro = <practice_intro> restarting = <restarting>
endscript

script re_entrada_de_cancion
    current_song = None
    Playlist_GetCurrentSong
    if (<current_song> = None)
        return false
    endif
    ExtendCrc <current_song> "_re_intro" out = trans
    if NOT GlobalExists name = <trans>
        return false
    endif
    entrada = $<trans>
    if ($re_entrada_cambia_banda = 0)
    elseif StructureContains structure = <entrada> re_banda
        if NOT re_entrada_hay_famosos banda = (<entrada>.re_banda)
            return false
        endif
        re_entrada_pon_famosos banda = (<entrada>.re_banda)
    elseif ($re_entrada_banda = 1)
        re_entrada_banda_guardada
    endif
    Change current_transition = rushintro
    Change Common_RushIntro_Transition = <entrada>
    new_time = (<entrada>.time)
    local_default = $Default_RushIntro_Transition
    AddParam structure_name = local_default name = time value = <new_time>
    Change Default_RushIntro_Transition = <local_default>
    return true
endscript

// el famoso que la entrada quiere para la parte <part> del musico (none si ninguno)
script re_entrada_famoso_de banda = {} part = None
    id = none
    switch <part>
        case Vocals
            if StructureContains structure = <banda> vocalist
                id = (<banda>.vocalist)
            endif
        case guitar
            if StructureContains structure = <banda> guitarist
                id = (<banda>.guitarist)
            endif
        case Bass
            if StructureContains structure = <banda> bassist
                id = (<banda>.bassist)
            endif
        case drum
            if StructureContains structure = <banda> drummer
                id = (<banda>.drummer)
            endif
    endswitch
    return id = <id>
endscript

// todos los famosos de la entrada estan importados (su perfil existe)
script re_entrada_hay_famosos banda = {}
    get_persistent_band_savegame
    ids = [ ]
    if StructureContains structure = <banda> vocalist
        AddArrayElement array = <ids> element = (<banda>.vocalist)
        ids = <array>
    endif
    if StructureContains structure = <banda> guitarist
        AddArrayElement array = <ids> element = (<banda>.guitarist)
        ids = <array>
    endif
    if StructureContains structure = <banda> bassist
        AddArrayElement array = <ids> element = (<banda>.bassist)
        ids = <array>
    endif
    if StructureContains structure = <banda> drummer
        AddArrayElement array = <ids> element = (<banda>.drummer)
        ids = <array>
    endif
    GetArraySize <ids>
    if (<array_size> = 0)
        return true
    endif
    i = 0
    begin
        if NOT CharacterProfileGetStruct name = (<ids> [ <i> ]) savegame = <savegame>
            printf "[entradas] falta el personaje %p: sin entrada" p = (<ids> [ <i> ])
            return false
        endif
        i = (<i> + 1)
    repeat <array_size>
    return true
endscript

// cada musico cuya parte pide un famoso pasa a ser ese famoso, por la cola de construccion de personajes
// (persistent_band_refresh_character con override: lo mismo que hace el juego al cambiar de personaje en la sala
// de la banda, sin parar nada). Solo el objeto del musico: la partida no cambia.
script re_entrada_pon_famosos banda = {}
    get_persistent_band_savegame
    i = 0
    begin
        d = ($g_persistent_band_data [ <i> ])
        player = (<d>.player)
        if (<player> < 0)
            player = (<i> + 1)
        endif
        getplayerinfo <player> part
        re_entrada_famoso_de banda = <banda> part = <part>
        if NOT (<id> = none)
            persistent_band_refresh_character index = <i> player = <player> override = { character_id = <id> savegame = <savegame> }
            Change re_entrada_banda = 1
        endif
        i = (<i> + 1)
    repeat 4
endscript

// vuelve la banda de la partida: el juego rehace los musicos que no son los elegidos
script re_entrada_banda_guardada
    Change re_entrada_banda = 0
    persistent_band_refresh_changed_characters
endscript
