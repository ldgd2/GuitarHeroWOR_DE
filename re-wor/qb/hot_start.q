// =============================================================================
// Comienzo fuerte: empezar una cancion sin fallar ninguna nota (hot_start_min_streak, 25).
//
// El motor avisa con hot_start_achieved, pero el script de WoR empieza con un "return" y no muestra nada. Aqui se
// muestra como en World Tour. El texto es el del propio juego (qs 09a07a71), traducido a sus cinco idiomas.
// =============================================================================

int re_hot_start = 1     // 0 = no mostrarlo, como WoR

hook hot_start_achieved

script hot_start_achieved player = 1 band = 0
    if ($re_hot_start = 0)
        return
    endif
    GameMode_GetType
    if (<type> = practice)
        return
    endif
    if GameMode_IsBandScoring
        if (<band> = 1)
            hud_create_message band text = qs(0x09a07a71)
        endif
        return
    endif
    GetPlayerInfo <player> part
    if (<part> = vocals)
        SpawnScriptNow vocals_message_delayed params = { player = <player> text = qs(0x09a07a71) rgba = [ 255 172 64 255 ] }
    else
        hud_create_message player = <player> text = qs(0x09a07a71)
    endif
endscript
