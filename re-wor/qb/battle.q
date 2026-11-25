// =============================================================================
// Modo Batalla / PvP Guitar Battle Mode para Warriors of Rock (re-wor)
//
// Reglas y mecanicas:
//  - Seleccionable directamente en Modo Competitivo ("MODO BATALLA").
//  - Funciona con 1 jugador contra la CPU (VS CPU) o con 2 jugadores locales.
//  - Deteccion automatica de puerto / ranura del jugador (puerto 1, 2, 3 o 4).
//  - 4 niveles de dificultad para la CPU: Facil, Medio, Dificil y Experto.
//  - La CPU toca notas, gana ataques de Star Power y los dispara contra el jugador.
//  - Barra visual de Rock Meter para la CPU con estados de alerta y vida en tiempo real.
//  - Al completar frases de Star Power se consiguen ataques (Relampago, Dificultad,
//    Zurdos, Cuerda Rota, Whammy, Robo de Poder, Sobrecarga).
//  - Inventario visual de hasta 3 ataques por jugador en pantalla (HUD).
//  - Se lanzan al activar Star Power (tilt de guitarra o boton Star Power).
//  - Victoria por K.O. cuando el Rock Meter de un contendiente cae a cero.
//  - Muerte Subita (Death Drain) si ambos jugadores terminan la cancion con vida.
// =============================================================================

// DESACTIVADO 2026-11-24: con estos envoltorios el juego se cerraba al elegir rockero y en la demo
// (AV en sub_823990F0, target = GH_Rocker_Axel + 4). Para reactivar el modo batalla, quitar el "//":
// hook update_game_rule_box is_game_rule_playable game_rules_choose_rule_set GuitarEvent_StarSequenceBonus star_power_activate competitive_main_enter competitive_main_exit band_lobby_check_continue_private_competitive band_lobby_satisfy_min_players band_lobby_continue_vs band_lobby_start_public_matchmaking songlist_continue ui_create_play_song_spawned competitive_song_started
// (y renombrar de vuelta los scripts re_off_<nombre> a <nombre>)

// --- Variables globales de estado e inventario ---
int re_battle_active = 0
int re_battle_vs_cpu = 1
int re_battle_sudden_death = 0
int re_battle_rand_seed = 1234567
int re_dbg_mark = 0

// Ranuras activas de contendientes (auto-detectadas)
int re_battle_human_player = 1
int re_battle_cpu_player = 2

// Dificultad de la CPU: 0 = Facil, 1 = Medio, 2 = Dificil, 3 = Experto
int re_battle_cpu_diff = 3

// Estado y vida de la CPU (0..100)
int re_battle_cpu_health = 60
int re_battle_cpu_progress = 0
int re_battle_cpu_attack_delay = 0
int re_battle_cpu_stun_ticks = 0
int re_battle_cpu_broken_fret = -1
int re_battle_cpu_whammy_ticks = 0

// Inventario jugador 1 (0 = vacio, 1..7 = tipo de poder)
int re_battle_p1_slot0 = 0
int re_battle_p1_slot1 = 0
int re_battle_p1_slot2 = 0

// Inventario jugador 2
int re_battle_p2_slot0 = 0
int re_battle_p2_slot1 = 0
int re_battle_p2_slot2 = 0

// Estados activos en victimas humanas
int re_battle_p1_lefty = 0
int re_battle_p2_lefty = 0
int re_battle_p1_diff = 0
int re_battle_p2_diff = 0
int re_battle_p1_broken = -1
int re_battle_p2_broken = -1

// -----------------------------------------------------------------------------
// Utilidades de Autopista y Alertas de Batalla
// -----------------------------------------------------------------------------
script re_battle_create_on_highway_text player = 1 text = ""
    FormatText checksumname = msg_id "re_battle_hw_msg_p%d" d = <player>
    if ScreenElementExists id = <msg_id>
        DestroyScreenElement id = <msg_id>
    endif

    FormatText checksumname = cont "highway_containerp%d" d = <player>
    if ScreenElementExists id = <cont>
        parent_elem = <cont>
        pos_val = (0.0, 180.0)
    else
        parent_elem = root_window
        if (<player> = 1)
            pos_val = (250.0, 380.0)
        else
            pos_val = (1030.0, 380.0)
        endif
    endif

    CreateScreenElement {
        type = TextElement
        parent = <parent_elem>
        id = <msg_id>
        font = fontgrid_title_a1
        text = <text>
        scale = 0.55
        pos = <pos_val>
        just = [ center center ]
        rgba = [ 255 240 60 255 ]
        z_priority = 300
    }

    SpawnScriptNow re_battle_fade_highway_text params = { id = <msg_id> }
endscript

script re_battle_fade_highway_text id = none
    Wait 150 gameframes
    if ScreenElementExists id = <id>
        DestroyScreenElement id = <id>
    endif
endscript

script re_battle_lightning_strike player = 1
    SpawnScriptNow re_battle_lightning_shake params = { player = <player> }
endscript

script re_battle_adjust_difficulty player = 1 dir = up
endscript

script re_battle_eliminate_player player = 1
    FormatText checksumname = fail_id "song_failedp%d" d = <player>
    if not ScreenElementExists id = <fail_id>
        CreateScreenElement {
            type = ContainerElement
            parent = root_window
            id = <fail_id>
        }
    endif
endscript

// -----------------------------------------------------------------------------
// Generador pseudo-aleatorio para seleccionar ataques (1..7)
// 1 = Relampago
// 2 = Subir Dificultad
// 3 = Modo Zurdos
// 4 = Cuerda Rota
// 5 = Whammy
// 6 = Robo de Poder
// 7 = Sobrecarga de Amplificador
// -----------------------------------------------------------------------------
script re_battle_get_random_powerup
    Change re_battle_rand_seed = (($re_battle_rand_seed * 1103515245 + 12345) / 65536)
    temp = ($re_battle_rand_seed - (($re_battle_rand_seed / 7) * 7)) + 1
    if (<temp> < 1)
        temp = 1
    endif
    if (<temp> > 7)
        temp = 7
    endif
    return powerup = <temp>
endscript

// -----------------------------------------------------------------------------
// Nombre y etiqueta de la dificultad activa de la CPU
// -----------------------------------------------------------------------------
script re_battle_get_cpu_diff_info
    diff = ($re_battle_cpu_diff)
    switch <diff>
        case 0
            FormatText textname = diff_name "FACIL"
            FormatText textname = diff_tag "CPU - FACIL"
        case 1
            FormatText textname = diff_name "MEDIO"
            FormatText textname = diff_tag "CPU - MEDIO"
        case 2
            FormatText textname = diff_name "DIFICIL"
            FormatText textname = diff_tag "CPU - DIFICIL"
        default
            FormatText textname = diff_name "EXPERTO"
            FormatText textname = diff_tag "CPU - EXPERTO"
    endswitch
    return diff_name = <diff_name> diff_tag = <diff_tag>
endscript

// -----------------------------------------------------------------------------
// Ciclar dificultad de la CPU (Facil -> Medio -> Dificil -> Experto)
// -----------------------------------------------------------------------------
script re_battle_cycle_cpu_diff
    cur = ($re_battle_cpu_diff + 1)
    if (<cur> > 3)
        cur = 0
    endif
    Change re_battle_cpu_diff = <cur>
    re_battle_get_cpu_diff_info
    FormatText textname = msg "DIFICULTAD CPU: %s" s = <diff_name>
    re_battle_create_on_highway_text player = ($re_battle_human_player) text = <msg>
endscript

// -----------------------------------------------------------------------------
// Informacion de cada ataque (texto y color RGB para el HUD)
// -----------------------------------------------------------------------------
script re_battle_get_powerup_info powerup = 1
    switch <powerup>
        case 1
            FormatText textname = name "RELAMPAGO"
            FormatText textname = short_tag "RAYO"
            color = [ 255 235 40 255 ]
        case 2
            FormatText textname = name "SUBIR DIFICULTAD"
            FormatText textname = short_tag "DIFICIL"
            color = [ 255 60 40 255 ]
        case 3
            FormatText textname = name "MODO ZURDOS"
            FormatText textname = short_tag "ZURDO"
            color = [ 40 220 255 255 ]
        case 4
            FormatText textname = name "CUERDA ROTA"
            FormatText textname = short_tag "CUERDA"
            color = [ 255 50 180 255 ]
        case 5
            FormatText textname = name "WHAMMY"
            FormatText textname = short_tag "WHAMMY"
            color = [ 255 140 20 255 ]
        case 6
            FormatText textname = name "ROBO DE PODER"
            FormatText textname = short_tag "ROBO"
            color = [ 180 60 255 255 ]
        case 7
            FormatText textname = name "SOBRECARGA AMP"
            FormatText textname = short_tag "AMPLI"
            color = [ 50 255 80 255 ]
        default
            FormatText textname = name "VACIO"
            FormatText textname = short_tag "-"
            color = [ 100 100 110 140 ]
    endswitch
    return name = <name> short_tag = <short_tag> color = <color>
endscript

// -----------------------------------------------------------------------------
// Anadir ataque al inventario del contendiente (hasta 3 slots)
// -----------------------------------------------------------------------------
script re_battle_award_powerup player = 1
    re_battle_get_random_powerup
    new_pow = <powerup>
    added = 0

    if (<player> = 1)
        if ($re_battle_p1_slot0 = 0)
            Change re_battle_p1_slot0 = <new_pow>
            added = 1
        elseif ($re_battle_p1_slot1 = 0)
            Change re_battle_p1_slot1 = <new_pow>
            added = 1
        elseif ($re_battle_p1_slot2 = 0)
            Change re_battle_p1_slot2 = <new_pow>
            added = 1
        endif
    else
        if ($re_battle_p2_slot0 = 0)
            Change re_battle_p2_slot0 = <new_pow>
            added = 1
        elseif ($re_battle_p2_slot1 = 0)
            Change re_battle_p2_slot1 = <new_pow>
            added = 1
        elseif ($re_battle_p2_slot2 = 0)
            Change re_battle_p2_slot2 = <new_pow>
            added = 1
        endif
    endif

    if (<added> = 1)
        re_battle_get_powerup_info powerup = <new_pow>
        if (<player> = ($re_battle_cpu_player))
            FormatText textname = msg "CPU OBTUVO: %s!" s = <short_tag>
            re_battle_create_on_highway_text player = ($re_battle_human_player) text = <msg>
        else
            FormatText textname = msg "ATAQUE: %s!" s = <name>
            re_battle_create_on_highway_text player = <player> text = <msg>
        endif
        re_battle_update_hud player = <player>
    endif
endscript

// -----------------------------------------------------------------------------
// Lanzar ataque desde la ranura 0 al activar Star Power (tilt / boton)
// -----------------------------------------------------------------------------
script re_battle_trigger_powerup player = 1
    pow = 0
    victim = 1

    if (<player> = 1)
        pow = ($re_battle_p1_slot0)
        if (<pow> = 0)
            return
        endif
        Change re_battle_p1_slot0 = ($re_battle_p1_slot1)
        Change re_battle_p1_slot1 = ($re_battle_p1_slot2)
        Change re_battle_p1_slot2 = 0
        victim = 2
    else
        pow = ($re_battle_p2_slot0)
        if (<pow> = 0)
            return
        endif
        Change re_battle_p2_slot0 = ($re_battle_p2_slot1)
        Change re_battle_p2_slot1 = ($re_battle_p2_slot2)
        Change re_battle_p2_slot2 = 0
        victim = 1
    endif

    re_battle_update_hud player = <player>
    re_battle_execute_attack attacker = <player> victim = <victim> powerup = <pow>
endscript

// -----------------------------------------------------------------------------
// Ejecutar el ataque sobre el rival (Humano o CPU)
// -----------------------------------------------------------------------------
script re_battle_execute_attack attacker = 1 victim = 2 powerup = 1
    re_battle_get_powerup_info powerup = <powerup>

    // Si la victima es la CPU:
    if ($re_battle_vs_cpu = 1)
        if (<victim> = ($re_battle_cpu_player))
            re_battle_attack_cpu powerup = <powerup> attacker = <attacker>
            return
        endif
    endif

    // Si la victima es un jugador humano:
    if (<attacker> = ($re_battle_cpu_player))
        FormatText textname = atk_msg "CPU LANZA: %s!" s = <name>
        re_battle_create_on_highway_text player = <victim> text = <atk_msg>
    else
        FormatText textname = atk_msg "ATAQUE: %s!" s = <name>
        re_battle_create_on_highway_text player = <attacker> text = <atk_msg>
    endif

    switch <powerup>
        case 1
            // 1. Relampago
            FormatText textname = vic_msg "RELAMPAGO ENEMIGO!"
            re_battle_create_on_highway_text player = <victim> text = <vic_msg>
            re_battle_lightning_strike player = <victim>
            SpawnScriptNow re_battle_lightning_shake params = { player = <victim> }
        case 2
            // 2. Subir dificultad
            FormatText textname = vic_msg "DIFICULTAD AUMENTADA!"
            re_battle_create_on_highway_text player = <victim> text = <vic_msg>
            re_battle_adjust_difficulty player = <victim> dir = up
            SpawnScriptNow re_battle_diff_timer params = { player = <victim> }
        case 3
            // 3. Modo Zurdos
            FormatText textname = vic_msg "MASTIL INVERTIDO (ZURDOS)!"
            re_battle_create_on_highway_text player = <victim> text = <vic_msg>
            SpawnScriptNow re_battle_lefty_timer params = { player = <victim> }
        case 4
            // 4. Cuerda Rota
            re_battle_broken_string_get_fret
            FormatText textname = vic_msg "CUERDA ROTA (%s)! PULSA EL BOTON!" s = <fret_name>
            re_battle_create_on_highway_text player = <victim> text = <vic_msg>
            SpawnScriptNow re_battle_broken_string_timer params = { player = <victim> fret = <fret_num> }
        case 5
            // 5. Whammy
            FormatText textname = vic_msg "WHAMMY ATASCADO! MUEVE LA PALANCA!"
            re_battle_create_on_highway_text player = <victim> text = <vic_msg>
            SpawnScriptNow re_battle_whammy_timer params = { player = <victim> }
        case 6
            // 6. Robo de Poder
            stolen = 0
            if (<victim> = 1)
                stolen = ($re_battle_p1_slot0)
                Change re_battle_p1_slot0 = ($re_battle_p1_slot1)
                Change re_battle_p1_slot1 = ($re_battle_p1_slot2)
                Change re_battle_p1_slot2 = 0
            else
                stolen = ($re_battle_p2_slot0)
                Change re_battle_p2_slot0 = ($re_battle_p2_slot1)
                Change re_battle_p2_slot1 = ($re_battle_p2_slot2)
                Change re_battle_p2_slot2 = 0
            endif
            re_battle_update_hud player = <victim>

            if (<stolen> > 0)
                re_battle_get_powerup_info powerup = <stolen>
                FormatText textname = vic_msg "TE HAN ROBADO: %s!" s = <name>
                re_battle_create_on_highway_text player = <victim> text = <vic_msg>
                FormatText textname = atk_msg "ROBASTE: %s!" s = <name>
                re_battle_create_on_highway_text player = <attacker> text = <atk_msg>
                if (<attacker> = 1)
                    if ($re_battle_p1_slot0 = 0)
                        Change re_battle_p1_slot0 = <stolen>
                    elseif ($re_battle_p1_slot1 = 0)
                        Change re_battle_p1_slot1 = <stolen>
                    elseif ($re_battle_p1_slot2 = 0)
                        Change re_battle_p1_slot2 = <stolen>
                    endif
                else
                    if ($re_battle_p2_slot0 = 0)
                        Change re_battle_p2_slot0 = <stolen>
                    elseif ($re_battle_p2_slot1 = 0)
                        Change re_battle_p2_slot1 = <stolen>
                    elseif ($re_battle_p2_slot2 = 0)
                        Change re_battle_p2_slot2 = <stolen>
                    endif
                endif
                re_battle_update_hud player = <attacker>
            else
                FormatText textname = atk_msg "EL RIVAL NO TENIA PODERES!"
                re_battle_create_on_highway_text player = <attacker> text = <atk_msg>
            endif
        case 7
            // 7. Sobrecarga de Amplificador
            FormatText textname = vic_msg "SOBRECARGA DE AMPLIFICADOR!"
            re_battle_create_on_highway_text player = <victim> text = <vic_msg>
            SpawnScriptNow re_battle_overload_timer params = { player = <victim> }
    endswitch
endscript

// -----------------------------------------------------------------------------
// Efecto de los ataques del jugador sobre la CPU
// -----------------------------------------------------------------------------
script re_battle_attack_cpu powerup = 1 attacker = 1
    re_battle_get_powerup_info powerup = <powerup>
    FormatText textname = atk_msg "LANZASTE: %s A LA CPU!" s = <name>
    re_battle_create_on_highway_text player = <attacker> text = <atk_msg>

    switch <powerup>
        case 1
            // 1. Relampago: aturde a la CPU, pierde 12 de salud y falla notas durante 4 seg
            Change re_battle_cpu_stun_ticks = 8
            Change re_battle_cpu_health = ($re_battle_cpu_health - 12)
            FormatText textname = msg "CPU ATURDIDA POR EL RELAMPAGO!"
            re_battle_create_on_highway_text player = <attacker> text = <msg>
        case 2
            // 2. Subir Dificultad: la CPU sufre fallo masivo de notas durante 7.5 seg
            Change re_battle_cpu_stun_ticks = 15
            Change re_battle_cpu_health = ($re_battle_cpu_health - 8)
            FormatText textname = msg "CPU ABRUMADA POR LA DIFICULTAD!"
            re_battle_create_on_highway_text player = <attacker> text = <msg>
        case 3
            // 3. Modo Zurdos: despista a la CPU durante 6.5 seg
            Change re_battle_cpu_stun_ticks = 13
            Change re_battle_cpu_health = ($re_battle_cpu_health - 6)
            FormatText textname = msg "CPU DESPISTADA POR MODO ZURDOS!"
            re_battle_create_on_highway_text player = <attacker> text = <msg>
        case 4
            // 4. Cuerda Rota: rompe una cuerda de la CPU; no toca esa cuerda hasta repararla
            re_battle_broken_string_get_fret
            Change re_battle_cpu_broken_fret = <fret_num>
            FormatText textname = msg "CUERDA ROTA (%s) EN LA CPU!" s = <fret_name>
            re_battle_create_on_highway_text player = <attacker> text = <msg>
            SpawnScriptNow re_battle_cpu_repair_string
        case 5
            // 5. Whammy: traba la palanca de la CPU durante 5 seg
            Change re_battle_cpu_whammy_ticks = 10
            FormatText textname = msg "WHAMMY DE LA CPU ATASCADO!"
            re_battle_create_on_highway_text player = <attacker> text = <msg>
        case 6
            // 6. Robo de Poder: quita el poder que tenga la CPU en su ranura 0
            stolen = 0
            cpu_p = ($re_battle_cpu_player)
            if (<cpu_p> = 1)
                stolen = ($re_battle_p1_slot0)
                Change re_battle_p1_slot0 = ($re_battle_p1_slot1)
                Change re_battle_p1_slot1 = ($re_battle_p1_slot2)
                Change re_battle_p1_slot2 = 0
            else
                stolen = ($re_battle_p2_slot0)
                Change re_battle_p2_slot0 = ($re_battle_p2_slot1)
                Change re_battle_p2_slot1 = ($re_battle_p2_slot2)
                Change re_battle_p2_slot2 = 0
            endif
            re_battle_update_hud player = <cpu_p>

            if (<stolen> > 0)
                re_battle_get_powerup_info powerup = <stolen>
                FormatText textname = msg "LE ROBASTE %s A LA CPU!" s = <name>
                re_battle_create_on_highway_text player = <attacker> text = <msg>
                if (<attacker> = 1)
                    if ($re_battle_p1_slot0 = 0)
                        Change re_battle_p1_slot0 = <stolen>
                    elseif ($re_battle_p1_slot1 = 0)
                        Change re_battle_p1_slot1 = <stolen>
                    elseif ($re_battle_p1_slot2 = 0)
                        Change re_battle_p1_slot2 = <stolen>
                    endif
                else
                    if ($re_battle_p2_slot0 = 0)
                        Change re_battle_p2_slot0 = <stolen>
                    elseif ($re_battle_p2_slot1 = 0)
                        Change re_battle_p2_slot1 = <stolen>
                    elseif ($re_battle_p2_slot2 = 0)
                        Change re_battle_p2_slot2 = <stolen>
                    endif
                endif
                re_battle_update_hud player = <attacker>
            else
                FormatText textname = msg "LA CPU NO TENIA PODERES!"
                re_battle_create_on_highway_text player = <attacker> text = <msg>
            endif
        case 7
            // 7. Sobrecarga de Amplificador: golpe fuerte de 15 de dano y aturdimiento
            Change re_battle_cpu_stun_ticks = 10
            Change re_battle_cpu_health = ($re_battle_cpu_health - 15)
            FormatText textname = msg "SOBRECARGA EXPLOTA EN LA CPU!"
            re_battle_create_on_highway_text player = <attacker> text = <msg>
    endswitch

    if ($re_battle_cpu_health < 0)
        Change re_battle_cpu_health = 0
    endif
    re_battle_update_cpu_hud
endscript

// -----------------------------------------------------------------------------
// Temporizador de reparacion de cuerda en la CPU
// -----------------------------------------------------------------------------
script re_battle_cpu_repair_string
    setscriptcannotpause
    // Tiempo de reparacion segun dificultad
    diff = ($re_battle_cpu_diff)
    switch <diff>
        case 0
            Wait 360 gameframes
        case 1
            Wait 270 gameframes
        case 2
            Wait 180 gameframes
        default
            Wait 120 gameframes
    endswitch
    Change re_battle_cpu_broken_fret = -1
    if ($re_battle_active = 1)
        FormatText textname = msg "CPU REPARO SU CUERDA!"
        re_battle_create_on_highway_text player = ($re_battle_human_player) text = <msg>
    endif
endscript

// -----------------------------------------------------------------------------
// Sacudida de Relampago
// -----------------------------------------------------------------------------
script re_battle_lightning_shake player = 1
    FormatText checksumname = cont "highway_containerp%d" d = <player>
    if not ScreenElementExists id = <cont>
        return
    endif
    begin
        <cont> :SE_SetProps pos = (20, 0)
        Wait 2 gameframes
        <cont> :SE_SetProps pos = (-20, 0)
        Wait 2 gameframes
    repeat 12
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps pos = (0, 0)
    endif
endscript

// -----------------------------------------------------------------------------
// Temporizador de Dificultad Aumentada
// -----------------------------------------------------------------------------
script re_battle_diff_timer player = 1
    setscriptcannotpause
    if (<player> = 1)
        Change re_battle_p1_diff = 1
    else
        Change re_battle_p2_diff = 1
    endif
    Wait 450 gameframes
    if ($re_battle_active = 1)
        re_battle_adjust_difficulty player = <player> dir = down
    endif
    if (<player> = 1)
        Change re_battle_p1_diff = 0
    else
        Change re_battle_p2_diff = 0
    endif
endscript

// -----------------------------------------------------------------------------
// Temporizador de Inversion Zurdos (flip horizontal de highway)
// -----------------------------------------------------------------------------
script re_battle_lefty_timer player = 1
    setscriptcannotpause
    FormatText checksumname = cont "highway_containerp%d" d = <player>
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps scale = (-1.0, 1.0)
    endif
    Wait 390 gameframes
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps scale = (1.0, 1.0)
    endif
endscript

// -----------------------------------------------------------------------------
// Cuerda Rota: Seleccionar traste aleatorio
// -----------------------------------------------------------------------------
script re_battle_broken_string_get_fret
    Change re_battle_rand_seed = (($re_battle_rand_seed * 1103515245 + 12345) / 65536)
    fret_num = ($re_battle_rand_seed - (($re_battle_rand_seed / 5) * 5))
    switch <fret_num>
        case 0
            FormatText textname = fret_name "VERDE"
        case 1
            FormatText textname = fret_name "ROJO"
        case 2
            FormatText textname = fret_name "AMARILLO"
        case 3
            FormatText textname = fret_name "AZUL"
        default
            FormatText textname = fret_name "NARANJA"
            fret_num = 4
    endswitch
    return fret_name = <fret_name> fret_num = <fret_num>
endscript

// -----------------------------------------------------------------------------
// Temporizador de Cuerda Rota para jugador humano
// -----------------------------------------------------------------------------
script re_battle_broken_string_timer player = 1 fret = 0
    setscriptcannotpause
    if (<player> = 1)
        Change re_battle_p1_broken = <fret>
    else
        Change re_battle_p2_broken = <fret>
    endif
    FormatText checksumname = cont "highway_containerp%d" d = <player>
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps rgba = [ 255 120 120 220 ]
    endif
    Wait 330 gameframes
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps rgba = [ 255 255 255 255 ]
    endif
    if (<player> = 1)
        Change re_battle_p1_broken = -1
    else
        Change re_battle_p2_broken = -1
    endif
    FormatText textname = rep_msg "CUERDA REPARADA!"
    re_battle_create_on_highway_text player = <player> text = <rep_msg>
endscript

// -----------------------------------------------------------------------------
// Temporizador de Whammy Atascado para jugador humano
// -----------------------------------------------------------------------------
script re_battle_whammy_timer player = 1
    setscriptcannotpause
    FormatText checksumname = cont "nowbar_container_p%d" d = <player>
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps rgba = [ 255 80 40 255 ]
    endif
    Wait 330 gameframes
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps rgba = [ 255 255 255 255 ]
    endif
    FormatText textname = ok_msg "WHAMMY LIBERADO!"
    re_battle_create_on_highway_text player = <player> text = <ok_msg>
endscript

// -----------------------------------------------------------------------------
// Temporizador de Sobrecarga de Amplificador para jugador humano
// -----------------------------------------------------------------------------
script re_battle_overload_timer player = 1
    setscriptcannotpause
    FormatText checksumname = cont "highway_containerp%d" d = <player>
    if not ScreenElementExists id = <cont>
        return
    endif
    begin
        <cont> :SE_SetProps {
            pos = (15, -10)
            rgba = [ 255 255 255 140 ]
        }
        Wait 2 gameframes
        <cont> :SE_SetProps {
            pos = (-15, 10)
            rgba = [ 255 180 80 255 ]
        }
        Wait 2 gameframes
    repeat 18
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps {
            pos = (0, 0)
            rgba = [ 255 255 255 255 ]
        }
    endif
endscript

// -----------------------------------------------------------------------------
// Bucle de Inteligencia Artificial de la CPU (VS CPU)
// -----------------------------------------------------------------------------
script re_battle_cpu_ai_loop
    setscriptcannotpause
    begin
        if ($re_battle_active = 0)
            return
        endif
        if ($re_battle_vs_cpu = 0)
            return
        endif
        Wait 30 gameframes

        diff = ($re_battle_cpu_diff)

        // 1. Estado de aturdimiento y ataques recibidos
        under_attack = 0
        if ($re_battle_cpu_stun_ticks > 0)
            Change re_battle_cpu_stun_ticks = ($re_battle_cpu_stun_ticks - 1)
            Change re_battle_cpu_health = ($re_battle_cpu_health - 3)
            under_attack = 1
        endif
        if ($re_battle_cpu_whammy_ticks > 0)
            Change re_battle_cpu_whammy_ticks = ($re_battle_cpu_whammy_ticks - 1)
            Change re_battle_cpu_health = ($re_battle_cpu_health - 3)
            under_attack = 1
        endif
        if ($re_battle_cpu_broken_fret >= 0)
            Change re_battle_cpu_health = ($re_battle_cpu_health - 3)
            under_attack = 1
        endif

        // 2. Tendencia de salud normal (cuando no esta bajo ataque)
        if (<under_attack> = 0)
            switch <diff>
                case 0
                    // Facil: se mantiene alrededor de 55
                    if ($re_battle_cpu_health < 55)
                        Change re_battle_cpu_health = ($re_battle_cpu_health + 1)
                    endif
                case 1
                    // Medio: se mantiene alrededor de 70
                    if ($re_battle_cpu_health < 70)
                        Change re_battle_cpu_health = ($re_battle_cpu_health + 1)
                    endif
                case 2
                    // Dificil: se mantiene alrededor de 80
                    if ($re_battle_cpu_health < 80)
                        Change re_battle_cpu_health = ($re_battle_cpu_health + 1)
                    endif
                default
                    // Experto: recupera hasta 90
                    if ($re_battle_cpu_health < 90)
                        Change re_battle_cpu_health = ($re_battle_cpu_health + 1)
                    endif
            endswitch
        endif

        // 3. Muerte Subita / Death Drain
        if ($re_battle_sudden_death = 1)
            Change re_battle_cpu_health = ($re_battle_cpu_health - 4)
        endif

        // Limites de salud
        if ($re_battle_cpu_health > 100)
            Change re_battle_cpu_health = 100
        endif

        // 4. Actualizar barra visual de la CPU
        re_battle_update_cpu_hud

        // 5. Comprobar si la CPU fue eliminada (K.O.)
        if ($re_battle_cpu_health <= 0)
            Change re_battle_cpu_health = 0
            re_battle_update_cpu_hud
            FormatText textname = win_msg "HAS DERROTADO A LA CPU! VICTORIA!"
            re_battle_create_on_highway_text player = ($re_battle_human_player) text = <win_msg>
            re_battle_eliminate_player player = ($re_battle_cpu_player)
            return
        endif

        // 6. Progresion de Star Power para conseguir ataques
        prog_inc = 4
        switch <diff>
            case 0
                prog_inc = 4
            case 1
                prog_inc = 7
            case 2
                prog_inc = 10
            default
                prog_inc = 14
        endswitch

        Change re_battle_cpu_progress = ($re_battle_cpu_progress + <prog_inc>)
        if ($re_battle_cpu_progress >= 100)
            Change re_battle_cpu_progress = 0
            re_battle_award_powerup player = ($re_battle_cpu_player)
        endif

        // 7. Lanzamiento de ataques por parte de la CPU
        cpu_p = ($re_battle_cpu_player)
        has_pow = 0
        if (<cpu_p> = 1)
            has_pow = ($re_battle_p1_slot0)
        else
            has_pow = ($re_battle_p2_slot0)
        endif

        if (<has_pow> > 0)
            Change re_battle_cpu_attack_delay = ($re_battle_cpu_attack_delay + 1)
            // Umbral de retardo segun dificultad
            threshold = 12
            switch <diff>
                case 0
                    threshold = 12
                case 1
                    threshold = 7
                case 2
                    threshold = 4
                default
                    threshold = 2
            endswitch

            if ($re_battle_cpu_attack_delay >= <threshold>)
                Change re_battle_cpu_attack_delay = 0
                re_battle_trigger_powerup player = <cpu_p>
            endif
        else
            Change re_battle_cpu_attack_delay = 0
        endif
    repeat
endscript

// -----------------------------------------------------------------------------
// HUD: Crear interfaz de inventario y Rock Meter de la CPU
// -----------------------------------------------------------------------------
script re_battle_create_hud
    re_battle_destroy_hud

    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_battle_hud_root
        pos = (0, 0)
        just = [ left top ]
        z_priority = 200
    }

    // Contenedor Jugador 1 (Lado izquierdo: 60, 480)
    CreateScreenElement {
        type = ContainerElement
        parent = re_battle_hud_root
        id = re_battle_hud_p1
        pos = (60, 480)
        just = [ left top ]
        z_priority = 201
    }

    // Contenedor Jugador 2 / CPU (Lado derecho: 1020, 480)
    CreateScreenElement {
        type = ContainerElement
        parent = re_battle_hud_root
        id = re_battle_hud_p2
        pos = (1020, 480)
        just = [ left top ]
        z_priority = 201
    }

    // Titulo P1
    title_p1 = "ATAQUES (P1)"
    if ($re_battle_vs_cpu = 1)
        if ($re_battle_cpu_player = 1)
            re_battle_get_cpu_diff_info
            FormatText textname = title_p1 "%t" t = <diff_tag>
        endif
    endif

    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p1
        font = fontgrid_title_a1
        text = <title_p1>
        scale = 0.5
        pos = (0, -28)
        just = [ left top ]
        rgba = [ 240 240 240 220 ]
    }

    // P1 Slot 0
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p1
        id = re_battle_slot_bg_p1_s0
        texture = white
        dims = (190, 34)
        pos = (0, 0)
        just = [ left top ]
        rgba = [ 15 15 20 200 ]
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p1
        id = re_battle_slot_tag_p1_s0
        texture = white
        dims = (5, 34)
        pos = (0, 0)
        just = [ left top ]
        rgba = [ 80 80 90 180 ]
    }
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p1
        id = re_battle_slot_txt_p1_s0
        font = fontgrid_title_a1
        text = "-"
        scale = 0.45
        pos = (12, 6)
        just = [ left top ]
        rgba = [ 120 120 130 180 ]
    }

    // P1 Slot 1
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p1
        id = re_battle_slot_bg_p1_s1
        texture = white
        dims = (190, 34)
        pos = (0, 38)
        just = [ left top ]
        rgba = [ 15 15 20 200 ]
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p1
        id = re_battle_slot_tag_p1_s1
        texture = white
        dims = (5, 34)
        pos = (0, 38)
        just = [ left top ]
        rgba = [ 80 80 90 180 ]
    }
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p1
        id = re_battle_slot_txt_p1_s1
        font = fontgrid_title_a1
        text = "-"
        scale = 0.45
        pos = (12, 44)
        just = [ left top ]
        rgba = [ 120 120 130 180 ]
    }

    // P1 Slot 2
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p1
        id = re_battle_slot_bg_p1_s2
        texture = white
        dims = (190, 34)
        pos = (0, 76)
        just = [ left top ]
        rgba = [ 15 15 20 200 ]
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p1
        id = re_battle_slot_tag_p1_s2
        texture = white
        dims = (5, 34)
        pos = (0, 76)
        just = [ left top ]
        rgba = [ 80 80 90 180 ]
    }
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p1
        id = re_battle_slot_txt_p1_s2
        font = fontgrid_title_a1
        text = "-"
        scale = 0.45
        pos = (12, 82)
        just = [ left top ]
        rgba = [ 120 120 130 180 ]
    }

    // Titulo P2 / CPU
    title_p2 = "ATAQUES (P2)"
    if ($re_battle_vs_cpu = 1)
        if ($re_battle_cpu_player = 2)
            re_battle_get_cpu_diff_info
            FormatText textname = title_p2 "%t" t = <diff_tag>
        endif
    endif

    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p2
        font = fontgrid_title_a1
        text = <title_p2>
        scale = 0.5
        pos = (0, -28)
        just = [ left top ]
        rgba = [ 240 240 240 220 ]
    }

    // P2 Slot 0
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p2
        id = re_battle_slot_bg_p2_s0
        texture = white
        dims = (190, 34)
        pos = (0, 0)
        just = [ left top ]
        rgba = [ 15 15 20 200 ]
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p2
        id = re_battle_slot_tag_p2_s0
        texture = white
        dims = (5, 34)
        pos = (0, 0)
        just = [ left top ]
        rgba = [ 80 80 90 180 ]
    }
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p2
        id = re_battle_slot_txt_p2_s0
        font = fontgrid_title_a1
        text = "-"
        scale = 0.45
        pos = (12, 6)
        just = [ left top ]
        rgba = [ 120 120 130 180 ]
    }

    // P2 Slot 1
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p2
        id = re_battle_slot_bg_p2_s1
        texture = white
        dims = (190, 34)
        pos = (0, 38)
        just = [ left top ]
        rgba = [ 15 15 20 200 ]
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p2
        id = re_battle_slot_tag_p2_s1
        texture = white
        dims = (5, 34)
        pos = (0, 38)
        just = [ left top ]
        rgba = [ 80 80 90 180 ]
    }
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p2
        id = re_battle_slot_txt_p2_s1
        font = fontgrid_title_a1
        text = "-"
        scale = 0.45
        pos = (12, 44)
        just = [ left top ]
        rgba = [ 120 120 130 180 ]
    }

    // P2 Slot 2
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p2
        id = re_battle_slot_bg_p2_s2
        texture = white
        dims = (190, 34)
        pos = (0, 76)
        just = [ left top ]
        rgba = [ 15 15 20 200 ]
    }
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_p2
        id = re_battle_slot_tag_p2_s2
        texture = white
        dims = (5, 34)
        pos = (0, 76)
        just = [ left top ]
        rgba = [ 80 80 90 180 ]
    }
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_p2
        id = re_battle_slot_txt_p2_s2
        font = fontgrid_title_a1
        text = "-"
        scale = 0.45
        pos = (12, 82)
        just = [ left top ]
        rgba = [ 120 120 130 180 ]
    }

    // Si es partida VS CPU, anadir barra de Rock Meter para la CPU
    if ($re_battle_vs_cpu = 1)
        cpu_p = ($re_battle_cpu_player)
        if (<cpu_p> = 1)
            parent_cpu = re_battle_hud_p1
        else
            parent_cpu = re_battle_hud_p2
        endif

        // Marco del Rock Meter de la CPU
        CreateScreenElement {
            type = SpriteElement
            parent = <parent_cpu>
            id = re_battle_cpu_meter_frame
            texture = white
            dims = (190, 18)
            pos = (0, -56)
            just = [ left top ]
            rgba = [ 10 10 15 220 ]
            z_priority = 205
        }
        // Barra de relleno
        CreateScreenElement {
            type = SpriteElement
            parent = <parent_cpu>
            id = re_battle_cpu_meter_bar
            texture = white
            dims = (114, 14)
            pos = (2, -54)
            just = [ left top ]
            rgba = [ 50 255 70 255 ]
            z_priority = 206
        }
        // Texto de porcentaje
        CreateScreenElement {
            type = TextElement
            parent = <parent_cpu>
            id = re_battle_cpu_meter_txt
            font = fontgrid_title_a1
            text = "ROCK: 60%"
            scale = 0.35
            pos = (120, -53)
            just = [ left top ]
            rgba = [ 255 255 255 240 ]
            z_priority = 207
        }
    endif

    re_battle_update_hud player = 1
    re_battle_update_hud player = 2
    re_battle_update_cpu_hud
endscript

// -----------------------------------------------------------------------------
// HUD: Actualizar barra visual de vida de la CPU
// -----------------------------------------------------------------------------
script re_battle_update_cpu_hud
    if not ScreenElementExists id = re_battle_cpu_meter_bar
        return
    endif

    h = ($re_battle_cpu_health)
    if (<h> < 0)
        h = 0
    endif
    if (<h> > 100)
        h = 100
    endif

    // Ancho proporcional (maximo 186 pixels)
    bar_w = ((<h> * 186) / 100)
    if (<bar_w> < 2)
        bar_w = 2
    endif

    bar_dims = (((1.0, 0.0) * <bar_w>) + (0.0, 14.0))

    if (<h> > 50)
        bar_rgba = [ 50 255 70 255 ]
        FormatText textname = ht "ROCK: %d" d = <h>
    elseif (<h> > 25)
        bar_rgba = [ 255 220 30 255 ]
        FormatText textname = ht "ALERTA: %d" d = <h>
    else
        bar_rgba = [ 255 40 40 255 ]
        FormatText textname = ht "PELIGRO: %d" d = <h>
    endif

    re_battle_cpu_meter_bar :SE_SetProps dims = <bar_dims> rgba = <bar_rgba>
    if ScreenElementExists id = re_battle_cpu_meter_txt
        re_battle_cpu_meter_txt :SE_SetProps text = <ht>
    endif
endscript

// -----------------------------------------------------------------------------
// HUD: Actualizar slots visuales de un contendiente
// -----------------------------------------------------------------------------
script re_battle_update_hud player = 1
    if not ScreenElementExists id = re_battle_hud_root
        return
    endif

    if (<player> = 1)
        s0 = ($re_battle_p1_slot0)
        s1 = ($re_battle_p1_slot1)
        s2 = ($re_battle_p1_slot2)

        // Slot 0
        re_battle_get_powerup_info powerup = <s0>
        if ScreenElementExists id = re_battle_slot_tag_p1_s0
            re_battle_slot_tag_p1_s0 :SE_SetProps rgba = <color>
        endif
        if ScreenElementExists id = re_battle_slot_txt_p1_s0
            re_battle_slot_txt_p1_s0 :SE_SetProps text = <short_tag> rgba = <color>
        endif

        // Slot 1
        re_battle_get_powerup_info powerup = <s1>
        if ScreenElementExists id = re_battle_slot_tag_p1_s1
            re_battle_slot_tag_p1_s1 :SE_SetProps rgba = <color>
        endif
        if ScreenElementExists id = re_battle_slot_txt_p1_s1
            re_battle_slot_txt_p1_s1 :SE_SetProps text = <short_tag> rgba = <color>
        endif

        // Slot 2
        re_battle_get_powerup_info powerup = <s2>
        if ScreenElementExists id = re_battle_slot_tag_p1_s2
            re_battle_slot_tag_p1_s2 :SE_SetProps rgba = <color>
        endif
        if ScreenElementExists id = re_battle_slot_txt_p1_s2
            re_battle_slot_txt_p1_s2 :SE_SetProps text = <short_tag> rgba = <color>
        endif
    else
        s0 = ($re_battle_p2_slot0)
        s1 = ($re_battle_p2_slot1)
        s2 = ($re_battle_p2_slot2)

        // Slot 0
        re_battle_get_powerup_info powerup = <s0>
        if ScreenElementExists id = re_battle_slot_tag_p2_s0
            re_battle_slot_tag_p2_s0 :SE_SetProps rgba = <color>
        endif
        if ScreenElementExists id = re_battle_slot_txt_p2_s0
            re_battle_slot_txt_p2_s0 :SE_SetProps text = <short_tag> rgba = <color>
        endif

        // Slot 1
        re_battle_get_powerup_info powerup = <s1>
        if ScreenElementExists id = re_battle_slot_tag_p2_s1
            re_battle_slot_tag_p2_s1 :SE_SetProps rgba = <color>
        endif
        if ScreenElementExists id = re_battle_slot_txt_p2_s1
            re_battle_slot_txt_p2_s1 :SE_SetProps text = <short_tag> rgba = <color>
        endif

        // Slot 2
        re_battle_get_powerup_info powerup = <s2>
        if ScreenElementExists id = re_battle_slot_tag_p2_s2
            re_battle_slot_tag_p2_s2 :SE_SetProps rgba = <color>
        endif
        if ScreenElementExists id = re_battle_slot_txt_p2_s2
            re_battle_slot_txt_p2_s2 :SE_SetProps text = <short_tag> rgba = <color>
        endif
    endif
endscript

// -----------------------------------------------------------------------------
// HUD: Limpiar interfaz al salir
// -----------------------------------------------------------------------------
script re_battle_destroy_hud
    if ScreenElementExists id = re_battle_hud_root
        DestroyScreenElement id = re_battle_hud_root
    endif
endscript

// -----------------------------------------------------------------------------
// Vigilante de vida y victoria en Modo Batalla
// -----------------------------------------------------------------------------
script re_battle_health_watcher
    setscriptcannotpause
    begin
        if ($re_battle_active = 0)
            return
        endif
        Wait 4 gameframes

        // Deteccion de fallo en jugador 1
        if ScreenElementExists id = song_failedp1
            if ($re_battle_vs_cpu = 1)
                if ($re_battle_human_player = 1)
                    FormatText textname = win_msg "HAS SIDO DERROTADO POR LA CPU!"
                    re_battle_create_on_highway_text player = 1 text = <win_msg>
                else
                    FormatText textname = win_msg "HAS DERROTADO A LA CPU! VICTORIA!"
                    re_battle_create_on_highway_text player = 2 text = <win_msg>
                endif
            else
                FormatText textname = win_msg "JUGADOR 2 GANA LA BATALLA!"
                re_battle_create_on_highway_text player = 2 text = <win_msg>
            endif
            re_battle_eliminate_player player = 1
            return
        endif

        // Deteccion de fallo en jugador 2
        if ScreenElementExists id = song_failedp2
            if ($re_battle_vs_cpu = 1)
                if ($re_battle_human_player = 2)
                    FormatText textname = win_msg "HAS SIDO DERROTADO POR LA CPU!"
                    re_battle_create_on_highway_text player = 2 text = <win_msg>
                else
                    FormatText textname = win_msg "HAS DERROTADO A LA CPU! VICTORIA!"
                    re_battle_create_on_highway_text player = 1 text = <win_msg>
                endif
            else
                FormatText textname = win_msg "JUGADOR 1 GANA LA BATALLA!"
                re_battle_create_on_highway_text player = 1 text = <win_msg>
            endif
            re_battle_eliminate_player player = 2
            return
        endif
    repeat
endscript

// -----------------------------------------------------------------------------
// Inicio de partida de batalla
// -----------------------------------------------------------------------------
script re_battle_init_game
    Change re_battle_active = 1
    Change re_battle_sudden_death = 0

    // Deteccion de jugadores: si hay 1 solo jugador o ninguno -> activar VS CPU
    getnumplayersingame
    if (<num_players> <= 1)
        Change re_battle_vs_cpu = 1
        if (<num_players> = 1)
            GetFirstPlayer
            Change re_battle_human_player = <player>
            if (<player> = 1)
                Change re_battle_cpu_player = 2
            else
                Change re_battle_cpu_player = 1
            endif
        else
            // Sin jugadores en la sala: P1 humano por defecto, P2 CPU
            Change re_battle_human_player = 1
            Change re_battle_cpu_player = 2
            SetPlayerInfo 1 in_game = 1
            SetPlayerInfo 1 band = 1
        endif
    else
        Change re_battle_vs_cpu = 0
        Change re_battle_human_player = 1
        Change re_battle_cpu_player = 2
    endif

    // Detectar dificultad del jugador humano para asignarsela a la CPU
    if ($re_battle_vs_cpu = 1)
        getplayerinfo ($re_battle_human_player) difficulty
        switch <difficulty>
            case easy
                Change re_battle_cpu_diff = 0
            case medium
                Change re_battle_cpu_diff = 1
            case hard
                Change re_battle_cpu_diff = 2
            case expert
                Change re_battle_cpu_diff = 3
            default
                Change re_battle_cpu_diff = 3
        endswitch
    endif

    // Reiniciar inventarios
    Change re_battle_p1_slot0 = 0
    Change re_battle_p1_slot1 = 0
    Change re_battle_p1_slot2 = 0
    Change re_battle_p2_slot0 = 0
    Change re_battle_p2_slot1 = 0
    Change re_battle_p2_slot2 = 0

    // Reiniciar estados
    Change re_battle_p1_lefty = 0
    Change re_battle_p2_lefty = 0
    Change re_battle_p1_diff = 0
    Change re_battle_p2_diff = 0
    Change re_battle_p1_broken = -1
    Change re_battle_p2_broken = -1

    // Reiniciar CPU
    Change re_battle_cpu_health = 60
    Change re_battle_cpu_progress = 0
    Change re_battle_cpu_attack_delay = 0
    Change re_battle_cpu_stun_ticks = 0
    Change re_battle_cpu_broken_fret = -1
    Change re_battle_cpu_whammy_ticks = 0
endscript

// -----------------------------------------------------------------------------
// Iniciar gameplay de batalla cuando la pista y el scroller ya estan listos
// -----------------------------------------------------------------------------
script re_battle_start_song
    if ($re_battle_active = 1)
        return
    endif
    setscriptcannotpause
    startrendering
    PopDisableRendering context = going_into_songlist type = unchecked
    KillSpawnedScript name = show_static_loading_screen_spawned
    if ScreenElementExists id = loading_screen_container
        DestroyScreenElement id = loading_screen_container
    endif
    destroy_loading_screen
    Change g_in_loading_screen = 0
    Change songtime_paused = 0
    Change re_dbg_mark = 401
    Wait 2 gameframes
    Change re_dbg_mark = 402
    re_battle_init_game
    Change re_dbg_mark = 403
    re_battle_create_hud
    Change re_dbg_mark = 404
    if ($re_battle_vs_cpu = 1)
        re_battle_get_cpu_diff_info
        FormatText textname = start_msg "MODO BATALLA VS %s ACTIVADO!" s = <diff_tag>
        re_battle_create_on_highway_text player = ($re_battle_human_player) text = <start_msg>
    else
        FormatText textname = start_msg "MODO BATALLA ACTIVADO!"
        re_battle_create_on_highway_text player = 1 text = <start_msg>
        re_battle_create_on_highway_text player = 2 text = <start_msg>
    endif
    Change re_dbg_mark = 405
    SpawnScriptNow re_battle_health_watcher
    if ($re_battle_vs_cpu = 1)
        SpawnScriptNow re_battle_cpu_ai_loop
    endif
    Change re_dbg_mark = 406
    startrendering
    PopDisableRendering context = going_into_songlist type = unchecked
    Change songtime_paused = 0
    destroy_loading_screen
    if ScreenElementExists id = loading_screen_container
        DestroyScreenElement id = loading_screen_container
    endif
endscript

// -----------------------------------------------------------------------------
// Fin de partida de batalla
// -----------------------------------------------------------------------------
script re_battle_end_game
    Change re_battle_active = 0
    KillSpawnedScript name = re_battle_start_song
    KillSpawnedScript name = re_battle_health_watcher
    KillSpawnedScript name = re_battle_cpu_ai_loop
    KillSpawnedScript name = re_battle_cpu_repair_string
    KillSpawnedScript name = re_battle_diff_timer
    KillSpawnedScript name = re_battle_lefty_timer
    KillSpawnedScript name = re_battle_broken_string_timer
    KillSpawnedScript name = re_battle_whammy_timer
    KillSpawnedScript name = re_battle_overload_timer
    KillSpawnedScript name = re_battle_lightning_shake
    re_battle_destroy_hud
endscript

// =============================================================================
// HOOKS AL MOTOR DE WARRIORS OF ROCK
// =============================================================================

// Hook 1: Al completar frase de Star Power -> otorgar poder de batalla
script re_off_GuitarEvent_StarSequenceBonus
    if ($competitive_rules = battle)
        // Auto-deteccion del puerto del jugador humano al recibir notas
        if ($re_battle_human_player != <player>)
            if (<player> = 1)
                Change re_battle_human_player = 1
                Change re_battle_cpu_player = 2
            elseif (<player> = 2)
                Change re_battle_human_player = 2
                Change re_battle_cpu_player = 1
            endif
        endif
        re_battle_award_powerup player = <player>
        return
    endif
    re_orig_GuitarEvent_StarSequenceBonus <...>
endscript

// Hook 2: Al activar Star Power (tilt / boton) -> disparar ataque al rival
script re_off_star_power_activate
    if ($competitive_rules = battle)
        re_battle_trigger_powerup player = <player>
        return
    endif
    re_orig_star_power_activate <...>
endscript

// Hook 3: Entrada al modo competitivo
script re_off_competitive_main_enter
    re_orig_competitive_main_enter <...>
    if ($competitive_rules = battle)
        re_battle_init_game
    endif
endscript

// Hook 4: Salida del modo competitivo
script re_off_competitive_main_exit
    if ($competitive_rules = battle)
        re_battle_end_game
    endif
    re_orig_competitive_main_exit <...>
endscript

// Hook 5: Comprobacion de si el modo de batalla se puede jugar en el lobby
script re_off_is_game_rule_playable
    if (<game_rule> = battle)
        return game_rule_playable = 1
    endif
    GetNumPlayersInGame
    if (<num_players> <= 1)
        return game_rule_playable = 1
    endif
    game_rule_playable = 0
    re_orig_is_game_rule_playable <...>
    return game_rule_playable = <game_rule_playable>
endscript

// Hook 6: Descripcion e interfaz del modo en la lista de reglas del lobby
script re_off_update_game_rule_box
    if (<rules> = battle or $competitive_rules = battle)
        FormatText textname = title "MODO BATALLA (VS CPU / PVP)"
        FormatText textname = desc "Batalla estilo Guitar Hero! Toca secuencias de notas para conseguir ataques y desatar el caos sobre tu rival hasta derrotarlo. Si juegas en solitario, te enfrentas a la CPU!"
        if GotParam rule_box_id
            if ScreenElementExists id = <rule_box_id>
                <rule_box_id> :SE_SetProps {
                    game_rule_title_text = <title>
                    game_rule_desc_text = <desc>
                    helper_text_text = <desc>
                }
            endif
        endif
        if GotParam screen_id
            if ScreenElementExists id = <screen_id>
                <screen_id> :SE_SetProps {
                    helper_text_text = <desc>
                }
            endif
        endif
        return
    endif
    re_orig_update_game_rule_box <...>
endscript

// Hook 7: Seleccionar el modo de batalla
script re_off_game_rules_choose_rule_set
    if (<rules> = battle or <rule_set> = battle)
        Change competitive_rules = battle
    endif
    re_orig_game_rules_choose_rule_set <...>
endscript

// Hook 8: Permitir continuar en el lobby competitivo privado con 1 jugador
script re_off_band_lobby_check_continue_private_competitive
    GetNumPlayersInGame
    if (<num_players> <= 1)
        return true
    endif
    if ($competitive_rules = battle)
        return true
    endif
    // es una condicion: hay que devolver lo que responde el original (sin esto el juego creia estar en
    // red y se cerraba en la demo y al elegir rockero, AV en sub_823990F0)
    if re_orig_band_lobby_check_continue_private_competitive <...>
        return true
    endif
    return false
endscript

// Hook 9: Satisfacer minimo de jugadores para Modo Competitivo con 1 jugador
script re_off_band_lobby_satisfy_min_players team = 0 game_rule = faceoff
    if ($competitive_rules = battle or <game_rule> = battle)
        return true
    endif
    GetNumPlayersInGame
    if (<num_players> <= 1)
        return true
    endif
    // es una condicion: hay que devolver lo que responde el original (sin esto el juego creia estar en
    // red y se cerraba en la demo y al elegir rockero, AV en sub_823990F0)
    if re_orig_band_lobby_satisfy_min_players <...>
        return true
    endif
    return false
endscript

// Hook 10: Continuar directamente a la seleccion de canciones en Modo Batalla / Solo vs CPU sin matchmaking
script re_off_band_lobby_continue_vs
    GetNumPlayersInGame
    if (<num_players> <= 1 or $competitive_rules = battle or <rules> = battle)
        Change is_network_game = 0
        Change g_lobby_net_state = local
        Change net_ready_to_start = 1
        band = 1
        GetFirstPlayer
        if (<num_players> > 0)
            begin
                SetPlayerInfo <player> band = <band>
                GetNextPlayer player = <player>
                band = (<band> + 1)
            repeat <num_players>
        else
            SetPlayerInfo 1 in_game = 1
            SetPlayerInfo 1 band = 1
        endif
        PushDisableRendering context = going_into_songlist type = unchecked
        band_lobby_continue_menu_change new_state = UIState_songlist Data = { no_sound }
        return
    endif
    re_orig_band_lobby_continue_vs <...>
endscript

// Hook 11: Prevenir que el lobby busque partidas publicas online y se congele cargando infinitamente
script re_off_band_lobby_start_public_matchmaking
    GetNumPlayersInGame
    if (<num_players> <= 1 or $competitive_rules = battle or <rules> = battle)
        Change is_network_game = 0
        Change g_lobby_net_state = local
        Change net_ready_to_start = 1
        band_lobby_continue_vs player = <player>
        return
    endif
    re_orig_band_lobby_start_public_matchmaking <...>
endscript

// Hook 12: Desactivar modo internet cuando se juega en Batalla / VS para evitar bloqueos online
// InInternetMode e InNetGame son funciones del motor (cfunc), no scripts: envolverlas con un script
// cerraba el juego al elegir rockero (AV en sub_823990F0). Ya no se envuelven.
script re_unused_InInternetMode
    if ($competitive_rules = battle or $g_lobby_state = vs)
        return false
    endif
    // es una condicion: hay que devolver lo que responde el original (sin esto el juego creia estar en
    // red y se cerraba en la demo y al elegir rockero, AV en sub_823990F0)
    if re_orig_InInternetMode <...>
        return true
    endif
    return false
endscript

// Hook 13: Desactivar juego en red en Batalla / VS local
// InNetGame e InNetGame son funciones del motor (cfunc), no scripts: envolverlas con un script
// cerraba el juego al elegir rockero (AV en sub_823990F0). Ya no se envuelven.
script re_unused_InNetGame
    if ($competitive_rules = battle or $g_lobby_state = vs)
        return false
    endif
    // es una condicion: hay que devolver lo que responde el original (sin esto el juego creia estar en
    // red y se cerraba en la demo y al elegir rockero, AV en sub_823990F0)
    if re_orig_InNetGame <...>
        return true
    endif
    return false
endscript

// Hook 14: Evitar que songlist intente sincronizar online y congelar en cuenta regresiva
script re_off_songlist_continue
    if ($competitive_rules = battle or $g_lobby_state = vs)
        Change is_network_game = 0
        Change g_lobby_net_state = local
        Change net_ready_to_start = 1
    endif
    re_orig_songlist_continue <...>
endscript

// Hook 15: Iniciar la cancion y highway en Modo Batalla / Competitivo offline
script re_off_ui_create_play_song_spawned
    Change is_network_game = 0
    Change g_lobby_net_state = local
    Change net_ready_to_start = 1
    startrendering
    PopDisableRendering context = going_into_songlist type = unchecked
    GetNumPlayersInGame
    if (<num_players> <= 0)
        SetPlayerInfo 1 in_game = 1
        SetPlayerInfo 1 band = 1
    endif
    gamemode_gettype
    if (<type> = competitive or $competitive_rules = battle or $g_lobby_state = vs)
        Change re_dbg_mark = 301
        Playlist_GetCurrentSong
        UpdateBandsPlayerList
        setup_instrument_stored_part
        start_song
        Change re_dbg_mark = 302
        KillSpawnedScript name = show_static_loading_screen_spawned
        if ScreenElementExists id = loading_screen_container
            DestroyScreenElement id = loading_screen_container
        endif
        destroy_loading_screen
        Change g_in_loading_screen = 0
        startrendering
        PopDisableRendering context = going_into_songlist type = unchecked
        Change songtime_paused = 0
        ui_event_wait event = menu_replace Data = { state = UIState_Gameplay }
        Change re_dbg_mark = 303
        SpawnScriptLater re_battle_start_song
        return
    endif
    re_orig_ui_create_play_song_spawned <...>
endscript

// Hook 16: Interceptar inicio de cancion competitivo para evitar herramientas de 2 jugadores y arrancar Batalla
script re_off_competitive_song_started
    if ($competitive_rules = battle or $g_lobby_state = vs)
        Change re_dbg_mark = 501
        SpawnScriptNow re_battle_start_song
        return
    endif
    re_orig_competitive_song_started <...>
endscript
