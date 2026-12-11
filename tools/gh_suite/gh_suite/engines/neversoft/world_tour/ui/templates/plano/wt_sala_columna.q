// Sala de banda de los juegos de menu plano (Smash Hits, Van Halen, Metallica): lo que su columna ensena y la de WoR no.
//   - en la franja dorada, el nombre del rockero (o el titulo, dentro de un submenu que lo tiene);
//   - las flechas, solo si hay mas opciones de las que caben.

script re_wt_lobby_column submenu_index = 0 count = 0
    FormatText checksumname = submenu_data "band_lobby_submenu_data_%d" d = <submenu_index>
    desc = ($<submenu_data>.desc_id)
    if NOT ScreenElementExists id = <desc>
        return
    endif
    arrows = 0.0
    if (<count> > @sala.filas@)
        arrows = 1.0
    endif
    <desc> :SE_SetProps wt_arrow_up_alpha = <arrows> wt_arrow_dn_alpha = <arrows>
    managed = 0.0
    if (($<submenu_data>.is_managed) = 1)
        managed = 1.0
    endif
    <desc> :SE_SetProps wt_managed_alpha = <managed>
    if (($<submenu_data>.occupied) = 0)
        return          // sin jugador, el nombre del rockero ya va en la franja de arriba
    endif
    menu = ($<submenu_data>.menu)
    if StructureContains structure = ($band_lobby_submenu_states.<menu>) title
        title = ($band_lobby_submenu_states.<menu>.title)
        if NOT (<title> = qs(0x00000000))
            if NOT (<title> = qs(0x03ac90f0))
                return
            endif
        endif
    endif
    player = ($<submenu_data>.player)
    GetPlayerInfo <player> character_id
    GetPlayerInfo <player> character_savegame
    if NOT GotParam character_savegame
        return
    endif
    get_fullname_of_character savegame = <character_savegame> id = <character_id> profanity_allowed
    <desc> :SE_SetProps subheading_text = <fullname>
endscript

// Cada musico, sobre su columna y de cara a la camara, mientras dure la sala. No basta con ponerlo una vez: la banda se
// construye cuando quiere (a veces antes que el muelle) y las animaciones de espera la pasean.
script re_wt_lobby_band
    SetScriptCannotPause
    KillSpawnedScript name = re_wt_lobby_band_loop
    SpawnScriptNow re_wt_lobby_band_loop
endscript

script re_wt_lobby_band_loop
    SetScriptCannotPause
    begin
        if ($re_wt_lobby_on = 0)
            break
        endif
        i = 0
        begin
            re_wt_lobby_place index = <i>
            i = (<i> + 1)
        repeat 4
        Wait 1 gameframe
    repeat
endscript

script re_wt_lobby_place index = 0
    FormatText checksumname = submenu_data "band_lobby_submenu_data_%d" d = <index>
    player = ($<submenu_data>.player)
    if NOT (<player> > 0)
        return
    endif
    GetPlayerInfo <player> band_member
    if NOT CompositeObjectExists name = <band_member>
        return
    endif
    // donde cae el centro de cada columna, a la profundidad de sus puntos Waypoint_Player*_Start
    spots = [ (0.963, 0.0164, 18.371) (0.19, 0.0164, 18.912) (-0.599, 0.0164, 19.464) (-1.401, 0.0164, 20.026) ]
    spot = (<spots> [ <index> ])
    <band_member> :Obj_GetPosition
    at = <pos>
    <band_member> :Obj_GetBonePosition bone = Bone_Pelvis
    body = (((1.0, 0.0, 0.0) * <x>) + ((0.0, 0.0, 1.0) * <z>) + ((0.0, 1.0, 0.0) * (<spot> [ 1 ])))
    off = (<spot> - <body>)
    far = (((<off> [ 0 ]) * (<off> [ 0 ])) + ((<off> [ 2 ]) * (<off> [ 2 ])))
    if (<far> > 1.0)
        // recien llegado: directo a su sitio
        <band_member> :Obj_SetPosition position = <spot>
        <band_member> :Obj_SetOrientation dir = @sala.frente@
        <band_member> :Obj_SetVisibility all
        return
    endif
    new = (<at> + (<off> * 0.015))
    new = (<new> + ((0.0, 1.0, 0.0) * ((<spot> [ 1 ]) - (<new> [ 1 ]))))
    <band_member> :Obj_SetPosition position = <new>
endscript
