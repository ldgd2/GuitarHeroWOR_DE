// =============================================================================
// Secciones de solo (re-wor)
//
// Como en Clone Hero / Rock Band / WTDE: durante un solo se ve "SOLO" con el porcentaje de notas acertadas y al
// acabar sale la nota del solo y el bono: 100 puntos por nota acertada.
//  - Los tramos los pone el conversor en el .mid.qb de cada cancion: <cancion>_solos_<guitar|bass|drum> =
//    [inicio, fin, inicio, fin, ...] en ms (nota 103 del MIDI o secciones que se llaman "solo").
//  - Las notas se cuentan desde GuitarEvent_HitNotes / GuitarEvent_MissedNote (los envuelve battle.q, que llama a
//    re_solo_nota) por el tiempo de la propia nota, asi una nota fallada tarde cuenta en su solo.
//  - El estado de cada jugador va en las etiquetas de su texto (re_solo_txt_p<n>): sin texto no hay solo en curso.
//    Al reiniciar la cancion el HUD se destruye con el texto y el vigilante se va solo.
// =============================================================================

int re_solo_activo = 1
int re_solo_puntos_nota = 100

// tiempo de la nota del evento (ms); none si el evento no la trae
script re_solo_tiempo_nota
    if NOT GotParam song
        return
    endif
    if NOT GotParam array_entry
        return
    endif
    InputArrayGetElement name = <song> index = <array_entry>
    return t = (<gem_array> [ 0 ])
endscript

// array de solos de la parte del jugador en la cancion que suena; none si no tiene
script re_solo_array player = 1
    getplayerinfo <player> part
    if (<part> = vocals)
        return arr = none
    endif
    Playlist_GetCurrentSong
    get_song_prefix song = <current_song>
    FormatText checksumname = arr "%s_solos_%p" s = <song_prefix> p = <part>
    if NOT GlobalExists name = <arr> type = array
        return arr = none
    endif
    return arr = <arr>
endscript

// nota acertada (good = 1) o fallada (good = 0) de un jugador
script re_solo_nota player = 1 good = 1
    if ($re_solo_activo = 0)
        return
    endif
    re_solo_tiempo_nota <...>
    if NOT GotParam t
        return
    endif
    FormatText checksumname = txt "re_solo_txt_p%d" d = <player>
    if ScreenElementExists id = <txt>
        <txt> :GetTags
        if (<t> >= <ini>)
            if (<t> < <fin>)
                ok = (<ok> + <good>)
                total = (<total> + 1)
                <txt> :SetTags ok = <ok> total = <total>
                re_solo_pinta txt = <txt> ok = <ok> total = <total>
                return
            endif
        endif
    endif
    re_solo_array player = <player>
    if (<arr> = none)
        return
    endif
    GetArraySize ($<arr>)
    i = 0
    begin
        if ((<i> + 1) >= <array_size>)
            break
        endif
        ini = ($<arr> [ <i> ])
        fin = ($<arr> [ (<i> + 1) ])
        if (<t> >= <ini>)
            if (<t> < <fin>)
                re_solo_empieza player = <player> txt = <txt> ini = <ini> fin = <fin> ok = <good>
                return
            endif
        endif
        i = (<i> + 2)
    repeat <array_size>
endscript

// porcentaje entero de ok sobre total
script re_solo_pct ok = 0 total = 0
    if (<total> = 0)
        return pct = 0
    endif
    pct = ((<ok> * 100.0) / <total>)
    CastToInteger pct
    return pct = <pct>
endscript

script re_solo_pinta txt = none ok = 0 total = 0
    re_solo_pct ok = <ok> total = <total>
    FormatText textname = texto "SOLO %d%%" d = <pct>
    if (<pct> = 100)
        rgba = [ 255 230 90 255 ]
    else
        rgba = [ 255 255 255 255 ]
    endif
    SetScreenElementProps id = <txt> text = <texto> rgba = <rgba>
endscript

script re_solo_empieza player = 1 txt = none ini = 0 fin = 0 ok = 0
    if ScreenElementExists id = <txt>
        // el anterior se acabo sin que lo cerrara el vigilante (salto de tiempo): cerrarlo ya
        re_solo_cierra player = <player> txt = <txt>
    endif
    get_highway_hud_root_id player = <player>
    if NOT ScreenElementExists id = <highway_hud_root>
        return
    endif
    CreateScreenElement {
        type = TextElement
        parent = <highway_hud_root>
        id = <txt>
        font = fontgrid_title_a1
        text = "SOLO"
        pos = (((1.0, 0.0) * $re_solo_x) + ((0.0, 1.0) * $re_solo_y))
        just = [ center center ]
        scale = $re_solo_escala
        rgba = [ 255 255 255 255 ]
        z_priority = 60
        shadow
        shadow_offs = (2.0, 2.0)
        shadow_rgba = [ 0 0 0 255 ]
        tags = { ini = <ini> fin = <fin> ok = <ok> total = 1 }
    }
    re_solo_pinta txt = <txt> ok = <ok> total = 1
    SpawnScriptNow re_solo_vigila params = { player = <player> txt = <txt> ini = <ini> fin = <fin> }
endscript

float re_solo_x = 0.0
float re_solo_y = 120.0
float re_solo_escala = 0.8

// cierra el solo cuando ya no pueden llegar notas suyas (fin + margen de fallo)
script re_solo_vigila player = 1 txt = none ini = 0 fin = 0
    mio = <ini>
    begin
        if NOT ScreenElementExists id = <txt>
            return
        endif
        // otro solo ocupa ya el texto: este vigilante sobra
        <txt> :GetSingleTag ini
        if NOT (<ini> = <mio>)
            return
        endif
        GetSongTimeMs
        CastToInteger time
        if (<time> < (<ini> - 2000))
            // la cancion volvio atras (reinicio o practica): sin bono
            DestroyScreenElement id = <txt>
            return
        endif
        if (<time> > (<fin> + 400))
            break
        endif
        Wait 1 gameframe
    repeat
    re_solo_cierra player = <player> txt = <txt>
endscript

script re_solo_cierra player = 1 txt = none
    if NOT ScreenElementExists id = <txt>
        return
    endif
    <txt> :GetTags
    DestroyScreenElement id = <txt>
    re_solo_pct ok = <ok> total = <total>
    bono = (<ok> * $re_solo_puntos_nota)
    if (<bono> > 0)
        AddToPlayerInfo <player> Score = <bono>
    endif
    re_solo_nombre pct = <pct>
    FormatText textname = texto w"%n %p%%  +%b" n = <nombre> p = <pct> b = <bono>
    hud_create_message player = <player> text = <texto>
endscript

// nota del solo segun el porcentaje, en el idioma del juego (en, es, fr, de, it)
script re_solo_nombre pct = 0
    if (<pct> = 100)
        list = [ w"PERFECT SOLO!" w"¡SOLO PERFECTO!" w"SOLO PARFAIT !" w"PERFEKTES SOLO!" w"ASSOLO PERFETTO!" ]
    elseif (<pct> >= 95)
        list = [ w"AWESOME SOLO!" w"¡SOLO INCREÍBLE!" w"SOLO GÉNIAL !" w"GENIALES SOLO!" w"ASSOLO FANTASTICO!" ]
    elseif (<pct> >= 90)
        list = [ w"GREAT SOLO!" w"¡GRAN SOLO!" w"SUPER SOLO !" w"TOLLES SOLO!" w"GRANDE ASSOLO!" ]
    elseif (<pct> >= 80)
        list = [ w"GOOD SOLO!" w"¡BUEN SOLO!" w"BON SOLO !" w"GUTES SOLO!" w"BUON ASSOLO!" ]
    elseif (<pct> >= 70)
        list = [ w"SOLID SOLO" w"SOLO SÓLIDO" w"SOLO SOLIDE" w"SOLIDES SOLO" w"ASSOLO SOLIDO" ]
    elseif (<pct> >= 60)
        list = [ w"OKAY SOLO" w"SOLO ACEPTABLE" w"SOLO CORRECT" w"OKAYES SOLO" w"ASSOLO DISCRETO" ]
    else
        list = [ w"MESSY SOLO" w"SOLO DESASTROSO" w"SOLO BROUILLON" w"WACKLIGES SOLO" w"ASSOLO PASTICCIATO" ]
    endif
    FormatText textname = nombre w"%t" t = (<list> [ ($re_lang_boot) ])
    return nombre = <nombre>
endscript
