// =============================================================================
// Modo batalla de Guitar Hero III para Warriors of Rock (re-wor)
//
// Es la batalla de GH3 (scripts/guitar/guitar_battle.qb, guitar_boss.qb, guitar_tweaks.qb y
// guitar_hud_2d_battle.qb del disco) llevada al motor de WoR:
//  - Vida de batalla de 0 a 2 (empieza en 1) que sube y baja nota a nota con los valores de GH3
//    (health_change_good/bad_battle_<dificultad>). Quien llega a 0 pierde.
//  - Las frases de Star Power dan cartas de ataque (maximo 3, se apilan: se lanza la ultima).
//    Se lanzan con el Star Power (inclinar la guitarra o el boton).
//  - Los 8 ataques de GH3 con su peso, su duracion y el extra por dificultad de la victima
//    (facil +0, medio +1,5 s, dificil +3 s, experto +4,5 s).
//  - Muerte subita al final de la cancion: todas las cartas pasan a ser Drenaje mortal.
//  - Solo: contra la CPU con la IA de los jefes de GH3 (tablas de Slash por dificultad).
//  - HUD de GH3: medidor de rock con aguja, cartas con sus iconos, aviso de muerte subita.
//    Las imagenes salen de la copia de GH3 del usuario (tools/gh3/importar_batalla.py ->
//    pak/re_gh3_batalla.pak); sin ellas el modo funciona igual, sin dibujos.
//  - Cuerda rota y Whammy bloquean trastes de verdad: re-wor/src/de/battle_input.cpp quita del mando
//    lo que diga re_battle_mask_pN y devuelve el mando sin mascara para contar las reparaciones.
// =============================================================================

int re_battle_active = 0
int re_battle_over = 0
int re_battle_vs_cpu = 1
int re_battle_sudden_death = 0
int re_battle_pak = 0
int re_dbg_mark = 0

int re_battle_human_player = 1
int re_battle_cpu_player = 2
// dificultad de la CPU: 0 facil, 1 medio, 2 dificil, 3 experto
int re_battle_cpu_diff = 3
int re_battle_cpu_next_fire = 0
int re_battle_cpu_recent_miss = 0
int re_battle_cpu_next_card = 0

float re_battle_health_p1 = 1.0
float re_battle_health_p2 = 1.0

// cartas: pila de hasta 3 por jugador (slot0 abajo); 0 = vacio
int re_battle_p1_slot0 = 0
int re_battle_p1_slot1 = 0
int re_battle_p1_slot2 = 0
int re_battle_p1_count = 0
int re_battle_p2_slot0 = 0
int re_battle_p2_slot1 = 0
int re_battle_p2_slot2 = 0
int re_battle_p2_count = 0
int re_battle_p1_last = 0
int re_battle_p2_last = 0

// estado de los ataques recibidos
int re_battle_p1_until = 0
int re_battle_p2_until = 0
int re_battle_p1_double_until = 0
int re_battle_p2_double_until = 0
int re_battle_p1_broken = -1
int re_battle_p2_broken = -1
int re_battle_p1_broken_left = 0
int re_battle_p2_broken_left = 0
int re_battle_p1_whammy_left = 0
int re_battle_p2_whammy_left = 0
int re_battle_p1_lefty = 0
int re_battle_p2_lefty = 0
int re_battle_p1_lefty_orig = 0
int re_battle_p2_lefty_orig = 0
int re_battle_p1_diffup = 0
int re_battle_p2_diffup = 0
name re_battle_p1_diff_orig = expert
name re_battle_p2_diff_orig = expert
float re_battle_p1_death_speed = 0.0
float re_battle_p2_death_speed = 0.0

// enlace con battle_input.cpp
int re_battle_ctrl_p1 = -1
int re_battle_ctrl_p2 = -1
int re_battle_mask_p1 = 0
int re_battle_mask_p2 = 0
int re_battle_frets_p1 = 0
int re_battle_frets_p2 = 0
int re_battle_whammy_p1 = 0
int re_battle_whammy_p2 = 0
int re_battle_star_p1 = 0
int re_battle_star_p2 = 0
// 1 = la CPU es el jugador 2 de verdad (bot con su autopista y su personaje en el escenario)
int re_battle_cpu_bot = 0

// -----------------------------------------------------------------------------
// Datos de GH3
// -----------------------------------------------------------------------------
// 1 Sobrecarga (Lightning), 2 Subir dificultad, 3 Notas dobles, 4 Robar poder, 5 Zurdo,
// 6 Cuerda rota, 7 Whammy, 8 Drenaje mortal
script re_battle_powerup_info powerup = 1
    switch <powerup>
        case 1
            return name = "SOBRECARGA DE AMPLI" card = icon_attack_blast drain = 7500 bolt = 0
        case 2
            return name = "SUBIR DIFICULTAD" card = icon_attack_difficulty drain = 5000 bolt = 1
        case 3
            return name = "NOTAS DOBLES" card = icon_attack_addnote drain = 5000 bolt = 1
        case 4
            return name = "ROBAR PODER" card = icon_attack_drain drain = 5000 bolt = 0
        case 5
            return name = "ZURDO" card = icon_attack_leftyrighty drain = 5000 bolt = 1
        case 6
            return name = "CUERDA ROTA" card = icon_attack_string drain = 5000 bolt = 1
        case 7
            return name = "WHAMMY" card = icon_attack_whammy drain = 5000 bolt = 1
        default
            return name = "DRENAJE MORTAL" card = icon_attack_deth drain = 10000 bolt = 0
    endswitch
endscript

// peso de cada ataque (weight / weight_losing de GH3; weight_low = 0)
script re_battle_powerup_weight powerup = 1 losing = 0
    if (<powerup> = 8)
        return w = 0
    endif
    if (<losing> = 1)
        if (<powerup> = 4 or <powerup> = 5 or <powerup> = 7)
            return w = 10
        endif
        return w = 0
    endif
    return w = 10
endscript

// 0 facil (y principiante), 1 medio, 2 dificil, 3 experto
script re_battle_diff_index player = 1
    if ($re_battle_vs_cpu = 1)
        if (<player> = $re_battle_cpu_player)
            return idx = ($re_battle_cpu_diff)
        endif
    endif
    GetPlayerInfo <player> difficulty
    switch <difficulty>
        case medium
            return idx = 1
        case hard
            return idx = 2
        case expert
            return idx = 3
        default
            return idx = 0
    endswitch
endscript

// health_change_good_battle_* / health_change_bad_battle_* de guitar_tweaks
script re_battle_note_delta player = 1 good = 1
    re_battle_diff_index player = <player>
    if (<good> = 1)
        switch <idx>
            case 0
                return delta = 0.029
            case 1
                return delta = 0.0145
            case 2
                return delta = 0.0135
            default
                return delta = 0.012
        endswitch
    endif
    switch <idx>
        case 0
            return delta = -0.053
        case 1
            return delta = -0.0267
        case 2
            return delta = -0.0374
        default
            return delta = -0.048
    endswitch
endscript

// battle_<dificultad>_drain_offset
script re_battle_drain_offset player = 1
    re_battle_diff_index player = <player>
    switch <idx>
        case 1
            return offset = 1500
        case 2
            return offset = 3000
        case 3
            return offset = 4500
        default
            return offset = 0
    endswitch
endscript

// IA de jefe de GH3 (Slash, guitar_boss.qb)
script re_battle_boss_values
    switch ($re_battle_cpu_diff)
        case 0
            return missed = 45 broken_missed = 24 whammy_speed = 1.15 string_speed = 11.5 repair_string = 6 repair_whammy = 3 fire_delay = 9.0
        case 1
            return missed = 42 broken_missed = 17 whammy_speed = 0.9 string_speed = 0.85 repair_string = 8 repair_whammy = 4 fire_delay = 6.0
        case 2
            return missed = 35 broken_missed = 14 whammy_speed = 0.5 string_speed = 0.65 repair_string = 10 repair_whammy = 5 fire_delay = 4.0
        default
            return missed = 30 broken_missed = 11 whammy_speed = 0.35 string_speed = 0.4 repair_string = 12 repair_whammy = 6 fire_delay = 2.5
    endswitch
endscript

// easy_repair..expert_repair de BrokenString (6/8/10/12) y WhammyAttack (3/4/5/6)
script re_battle_repair_count player = 1 whammy = 0
    re_battle_diff_index player = <player>
    if (<whammy> = 1)
        return count = (<idx> + 3)
    endif
    return count = ((<idx> * 2) + 6)
endscript

script re_battle_now
    GetSongTimeMs
    CastToInteger time
    return now = <time>
endscript

script re_battle_other player = 1
    if (<player> = 1)
        return other = 2
    endif
    return other = 1
endscript

script re_battle_is_cpu player = 1
    if ($re_battle_vs_cpu = 1)
        if (<player> = $re_battle_cpu_player)
            return cpu = 1 visual = ($re_battle_cpu_bot)
        endif
    endif
    return cpu = 0 visual = 1
endscript

// -----------------------------------------------------------------------------
// Vida de batalla
// -----------------------------------------------------------------------------
script re_battle_get_health player = 1
    if (<player> = 1)
        return health = ($re_battle_health_p1)
    endif
    return health = ($re_battle_health_p2)
endscript

script re_battle_add_health player = 1 delta = 0.0
    if ($re_battle_active = 0 or $re_battle_over = 1)
        return
    endif
    re_battle_get_health player = <player>
    h = (<health> + <delta>)
    if (<h> > 2.0)
        h = 2.0
    endif
    if (<h> < 0.0)
        h = 0.0
    endif
    if (<player> = 1)
        Change re_battle_health_p1 = <h>
    else
        Change re_battle_health_p2 = <h>
    endif
    re_battle_update_meter player = <player>
    if (<h> <= 0.0)
        re_battle_knockout loser = <player>
    endif
endscript

script re_battle_knockout loser = 1
    if ($re_battle_over = 1)
        return
    endif
    Change re_battle_over = 1
    re_battle_other player = <loser>
    re_battle_clear_effects player = 1
    re_battle_clear_effects player = 2
    if ($re_battle_vs_cpu = 1)
        if (<loser> = $re_battle_cpu_player)
            re_battle_alert text = "HAS GANADO LA BATALLA"
            SpawnScriptNow re_battle_finish params = { won = 1 }
        else
            re_battle_alert text = "HAS PERDIDO LA BATALLA"
            SpawnScriptNow re_battle_finish params = { won = 0 }
        endif
    else
        FormatText textname = msg "GANA EL JUGADOR %d" d = <other>
        re_battle_alert text = <msg>
        SpawnScriptNow re_battle_finish params = { won = 1 }
    endif
endscript

script re_battle_finish won = 1
    Wait 2 seconds
    if (<won> = 1)
        if not ScriptIsRunning GuitarEvent_SongWon
            SpawnScriptNow noqbid GuitarEvent_SongWon
        endif
    else
        SpawnScriptNow GuitarEvent_SongFailed
    endif
endscript

// nota del jugador (desde GuitarEvent_HitNotes / GuitarEvent_MissedNote)
script re_battle_player_note player = 1 good = 1
    if ($re_battle_active = 0 or $re_battle_over = 1)
        return
    endif
    re_battle_is_cpu player = <player>
    if (<cpu> = 1)
        if ($re_battle_cpu_bot = 0)
            return
        endif
        if (<good> = 0)
            Change re_battle_cpu_recent_miss = 8
        elseif ($re_battle_cpu_recent_miss > 0)
            Change re_battle_cpu_recent_miss = ($re_battle_cpu_recent_miss - 1)
        endif
    endif
    re_battle_note_delta player = <player> good = <good>
    if (<good> = 0)
        re_battle_now
        if (<player> = 1)
            double_until = ($re_battle_p1_double_until)
        else
            double_until = ($re_battle_p2_double_until)
        endif
        if (<now> < <double_until>)
            delta = (<delta> * 2.0)
        endif
    endif
    re_battle_add_health player = <player> delta = <delta>
    if ($re_battle_vs_cpu = 1 and $re_battle_cpu_bot = 0)
        if (<player> = $re_battle_human_player)
            re_battle_cpu_note
        endif
    endif
endscript

// la CPU toca la misma nota que el jugador: acierta salvo que este bajo un ataque
// (ApplyBossBattleGemMisses de GH3: PowerUpMissedNote / BrokenStringMissedNote por dificultad)
script re_battle_cpu_accuracy
    cpu = ($re_battle_cpu_player)
    re_battle_boss_values
    re_battle_now
    if (<cpu> = 1)
        whammy_left = ($re_battle_p1_whammy_left)
        broken = ($re_battle_p1_broken)
        until = ($re_battle_p1_until)
    else
        whammy_left = ($re_battle_p2_whammy_left)
        broken = ($re_battle_p2_broken)
        until = ($re_battle_p2_until)
    endif
    miss = 0
    if (<whammy_left> > 0)
        miss = 100
    elseif (<broken> >= 0)
        miss = <broken_missed>
    elseif (<now> < <until>)
        miss = <missed>
    endif
    SetPlayerInfo <cpu> bot_hit_percent = ((100.0 - <miss>) / 100.0)
endscript

script re_battle_cpu_note
    cpu = ($re_battle_cpu_player)
    re_battle_boss_values
    re_battle_now
    miss = 0
    if (<cpu> = 1)
        whammy_left = ($re_battle_p1_whammy_left)
        broken = ($re_battle_p1_broken)
        until = ($re_battle_p1_until)
    else
        whammy_left = ($re_battle_p2_whammy_left)
        broken = ($re_battle_p2_broken)
        until = ($re_battle_p2_until)
    endif
    if (<whammy_left> > 0)
        miss = 100
    elseif (<broken> >= 0)
        miss = <broken_missed>
    elseif (<now> < <until>)
        miss = <missed>
    endif
    good = 1
    if (<miss> > 0)
        GetRandomValue name = roll a = 0 b = 99 integer
        if (<roll> < <miss>)
            good = 0
        endif
    endif
    if (<good> = 0)
        Change re_battle_cpu_recent_miss = 8
    elseif ($re_battle_cpu_recent_miss > 0)
        Change re_battle_cpu_recent_miss = ($re_battle_cpu_recent_miss - 1)
    endif
    re_battle_note_delta player = <cpu> good = <good>
    if (<good> = 0)
        if (<cpu> = 1)
            double_until = ($re_battle_p1_double_until)
        else
            double_until = ($re_battle_p2_double_until)
        endif
        if (<now> < <double_until>)
            delta = (<delta> * 2.0)
        endif
    endif
    re_battle_add_health player = <cpu> delta = <delta>
endscript

// -----------------------------------------------------------------------------
// Cartas
// -----------------------------------------------------------------------------
script re_battle_get_cards player = 1
    if (<player> = 1)
        return count = ($re_battle_p1_count) s0 = ($re_battle_p1_slot0) s1 = ($re_battle_p1_slot1) s2 = ($re_battle_p1_slot2) last = ($re_battle_p1_last)
    endif
    return count = ($re_battle_p2_count) s0 = ($re_battle_p2_slot0) s1 = ($re_battle_p2_slot1) s2 = ($re_battle_p2_slot2) last = ($re_battle_p2_last)
endscript

script re_battle_set_cards player = 1 count = 0 s0 = 0 s1 = 0 s2 = 0
    if (<player> = 1)
        Change re_battle_p1_count = <count>
        Change re_battle_p1_slot0 = <s0>
        Change re_battle_p1_slot1 = <s1>
        Change re_battle_p1_slot2 = <s2>
    else
        Change re_battle_p2_count = <count>
        Change re_battle_p2_slot0 = <s0>
        Change re_battle_p2_slot1 = <s1>
        Change re_battle_p2_slot2 = <s2>
    endif
endscript

// carta de arriba de la pila
script re_battle_top_card player = 1
    re_battle_get_cards player = <player>
    switch <count>
        case 1
            return top = <s0>
        case 2
            return top = <s1>
        case 3
            return top = <s2>
        default
            return top = 0
    endswitch
endscript

// battlemode_select de GH3: sorteo por pesos
script re_battle_pick_powerup player = 1
    if ($re_battle_sudden_death = 1)
        return powerup = 8
    endif
    re_battle_get_health player = <player>
    losing = 0
    if (<health> <= 0.5)
        losing = 1
    endif
    re_battle_get_cards player = <player>
    re_battle_top_card player = <player>
    re_battle_other player = <player>
    re_battle_diff_index player = <other>
    victim_idx = <idx>
    total = 0
    i = 1
    begin
        re_battle_powerup_weight powerup = <i> losing = <losing>
        if (<i> = <last> or <i> = <top>)
            w = 0
        endif
        if (<i> = 2 and <victim_idx> = 3)
            w = 0
        endif
        total = (<total> + <w>)
        i = (<i> + 1)
    repeat 8
    if (<total> <= 0)
        return powerup = 1
    endif
    GetRandomValue name = roll a = 0 b = (<total> - 1) integer
    acc = 0
    i = 1
    pick = 1
    begin
        re_battle_powerup_weight powerup = <i> losing = <losing>
        if (<i> = <last> or <i> = <top>)
            w = 0
        endif
        if (<i> = 2 and <victim_idx> = 3)
            w = 0
        endif
        acc = (<acc> + <w>)
        if (<roll> < <acc>)
            pick = <i>
            break
        endif
        i = (<i> + 1)
    repeat 8
    return powerup = <pick>
endscript

// battlemode_ready: carta nueva arriba; con la pila llena se cambia la de arriba
script re_battle_award player = 1 powerup = 0
    if ($re_battle_active = 0 or $re_battle_over = 1)
        return
    endif
    if (<powerup> = 0)
        re_battle_pick_powerup player = <player>
    endif
    if (<player> = 1)
        Change re_battle_p1_last = <powerup>
    else
        Change re_battle_p2_last = <powerup>
    endif
    re_battle_get_cards player = <player>
    switch <count>
        case 0
            re_battle_set_cards player = <player> count = 1 s0 = <powerup>
        case 1
            re_battle_set_cards player = <player> count = 2 s0 = <s0> s1 = <powerup>
        case 2
            re_battle_set_cards player = <player> count = 3 s0 = <s0> s1 = <s1> s2 = <powerup>
        default
            re_battle_set_cards player = <player> count = 3 s0 = <s0> s1 = <s1> s2 = <powerup>
    endswitch
    re_battle_is_cpu player = <player>
    if (<visual> = 1)
        SpawnScriptNow re_battle_card_fly params = { player = <player> powerup = <powerup> }
    else
        re_battle_update_cards player = <player> new_card = 1
    endif
    re_battle_is_cpu player = <player>
    if (<cpu> = 1)
        re_battle_boss_values
        re_battle_now
        Change re_battle_cpu_next_fire = (<now> + (<fire_delay> * 1000))
        Change re_battle_cpu_next_card = (<now> + 45000)
    else
        re_battle_powerup_info powerup = <powerup>
        re_battle_highway_text player = <player> text = <name>
    endif
endscript

// battle_trigger_on: lanzar la carta de arriba contra el rival
script re_battle_fire player = 1
    if ($re_battle_active = 0 or $re_battle_over = 1)
        return
    endif
    re_battle_get_cards player = <player>
    if (<count> = 0)
        return
    endif
    re_battle_top_card player = <player>
    switch <count>
        case 1
            re_battle_set_cards player = <player> count = 0
        case 2
            re_battle_set_cards player = <player> count = 1 s0 = <s0>
        default
            re_battle_set_cards player = <player> count = 2 s0 = <s0> s1 = <s1>
    endswitch
    re_battle_update_cards player = <player>
    re_battle_other player = <player>
    re_battle_attack attacker = <player> victim = <other> powerup = <top>
endscript

// -----------------------------------------------------------------------------
// Ataques
// -----------------------------------------------------------------------------
script re_battle_attack attacker = 1 victim = 2 powerup = 1
    re_battle_powerup_info powerup = <powerup>
    re_battle_drain_offset player = <victim>
    drain = (<drain> + <offset>)
    re_battle_now
    until = (<now> + <drain>)
    re_battle_is_cpu player = <victim>
    victim_cpu = <visual>
    // victim_cpu = 0 cuando la victima tiene autopista en pantalla (jugador o CPU bot)
    if (<visual> = 1)
        victim_cpu = 0
    else
        victim_cpu = 1
    endif
    re_battle_highway_text player = <victim> text = <name>
    if (<victim_cpu> = 0)
        if (<bolt> = 1)
            if ($re_battle_vs_cpu = 0 or $re_battle_cpu_bot = 1)
                SpawnScriptNow competitive_p2p_bolt_spawned params = { attacker = <attacker> victim = <victim> }
            endif
        endif
        SpawnScriptNow re_battle_hammer_highway params = { player = <victim> }
    endif
    re_battle_hammer_meter player = <victim>
    // drenaje: durante este tiempo la CPU falla notas (y Notas dobles cuesta el doble)
    if (<powerup> != 4 and <powerup> != 8)
        if (<victim> = 1)
            Change re_battle_p1_until = <until>
        else
            Change re_battle_p2_until = <until>
        endif
    endif
    switch <powerup>
        case 1
            if (<victim_cpu> = 0)
                SpawnScriptNow re_battle_amp_overload params = { player = <victim> ms = <drain> }
            endif
        case 2
            if (<victim_cpu> = 0)
                SpawnScriptNow re_battle_difficulty_up params = { player = <victim> ms = <drain> }
            endif
        case 3
            if (<victim> = 1)
                Change re_battle_p1_double_until = <until>
            else
                Change re_battle_p2_double_until = <until>
            endif
            if (<victim_cpu> = 0)
                SpawnScriptNow re_battle_sway_highway params = { player = <victim> ms = <drain> }
            endif
        case 4
            re_battle_steal thief = <attacker> victim = <victim>
        case 5
            if (<victim_cpu> = 0)
                SpawnScriptNow re_battle_lefty params = { player = <victim> ms = <drain> }
            endif
        case 6
            re_battle_break_string player = <victim>
        case 7
            re_battle_whammy_attack player = <victim>
        default
            SpawnScriptNow re_battle_death_drain params = { player = <victim> }
    endswitch
endscript

// Robar poder: la carta de arriba del rival pasa a la pila del ladron
script re_battle_steal thief = 1 victim = 2
    re_battle_get_cards player = <victim>
    if (<count> = 0)
        re_battle_highway_text player = <thief> text = "EL RIVAL NO TENIA ATAQUES"
        return
    endif
    re_battle_top_card player = <victim>
    switch <count>
        case 1
            re_battle_set_cards player = <victim> count = 0
        case 2
            re_battle_set_cards player = <victim> count = 1 s0 = <s0>
        default
            re_battle_set_cards player = <victim> count = 2 s0 = <s0> s1 = <s1>
    endswitch
    re_battle_update_cards player = <victim>
    SpawnScriptNow re_battle_steal_hand params = { from = <victim> to = <thief> }
    re_battle_award player = <thief> powerup = <top>
endscript

// Sobrecarga de ampli: la autopista parpadea (flicker_gems de GH3, mas rapido en dificultades altas)
script re_battle_amp_overload player = 1 ms = 7500
    re_battle_now
    end_at = (<now> + <ms>)
    begin
        if ($re_battle_over = 1 or $re_battle_active = 0)
            break
        endif
        re_battle_now
        if (<now> >= <end_at>)
            break
        endif
        competitive_lightning_strike player = <player> notes = [ green red yellow blue orange ]
        Wait 1.2 seconds
    repeat
endscript

// Notas dobles: el motor de WoR no puede anadir notas a la pista; aqui cada fallo cuesta el doble
// y la autopista se mueve
script re_battle_sway_highway player = 1 ms = 5000
    FormatText checksumname = hwy "highway_containerp%d" d = <player>
    if not ScreenElementExists id = <hwy>
        return
    endif
    <hwy> :SE_GetProps pos
    home = <pos>
    re_battle_now
    end_at = (<now> + <ms>)
    begin
        re_battle_now
        if (<now> >= <end_at> or $re_battle_over = 1 or $re_battle_active = 0)
            break
        endif
        if not ScreenElementExists id = <hwy>
            return
        endif
        <hwy> :SE_SetProps pos = (<home> + (8.0, 0.0)) time = 0.35
        Wait 0.35 seconds
        if not ScreenElementExists id = <hwy>
            return
        endif
        <hwy> :SE_SetProps pos = (<home> - (8.0, 0.0)) time = 0.35
        Wait 0.35 seconds
    repeat
    if ScreenElementExists id = <hwy>
        <hwy> :SE_SetProps pos = <home> time = 0.2
    endif
endscript

// hammer_highway de GH3: la autopista de la victima da un golpe hacia abajo y vuelve
script re_battle_hammer_highway player = 1
    FormatText checksumname = hwy "highway_containerp%d" d = <player>
    if not ScreenElementExists id = <hwy>
        return
    endif
    if ScriptIsRunning re_battle_sway_highway
        return
    endif
    <hwy> :SE_GetProps pos
    home = <pos>
    <hwy> :SE_SetProps pos = (<home> + (0.0, 14.0)) time = 0.06
    Wait 0.06 seconds
    if ScreenElementExists id = <hwy>
        <hwy> :SE_SetProps pos = <home> time = 0.18
    endif
endscript

// Subir dificultad: un nivel mas durante el ataque
script re_battle_difficulty_up player = 1 ms = 5000
    if (<player> = 1)
        GetPlayerInfo <player> difficulty
        if ($re_battle_p1_diffup = 0)
            Change re_battle_p1_diff_orig = <difficulty>
        endif
        Change re_battle_p1_diffup = 1
    else
        GetPlayerInfo <player> difficulty
        if ($re_battle_p2_diffup = 0)
            Change re_battle_p2_diff_orig = <difficulty>
        endif
        Change re_battle_p2_diffup = 1
    endif
    switch <difficulty>
        case beginner
            up = easy
        case easy
            up = medium
        case medium
            up = hard
        default
            up = expert
    endswitch
    re_battle_set_difficulty player = <player> difficulty = <up>
    Wait (<ms> / 1000.0) seconds
    re_battle_restore_difficulty player = <player>
endscript

script re_battle_restore_difficulty player = 1
    if (<player> = 1)
        if ($re_battle_p1_diffup = 0)
            return
        endif
        Change re_battle_p1_diffup = 0
        orig = ($re_battle_p1_diff_orig)
    else
        if ($re_battle_p2_diffup = 0)
            return
        endif
        Change re_battle_p2_diffup = 0
        orig = ($re_battle_p2_diff_orig)
    endif
    SpawnScriptNow re_battle_set_difficulty params = { player = <player> difficulty = <orig> }
endscript

// como competitive_adjust_difficulty, sin el medidor competitivo: espera a que no haya notas en
// juego (block_until_diff_safe) y ajusta la velocidad de la pista en 2 s
script re_battle_set_difficulty player = 1 difficulty = expert
    block_until_diff_safe player = <player>
    if (<safe> = 0)
        return
    endif
    SetPlayerInfo <player> difficulty = <difficulty>
    FormatText checksumname = morph_id "re_battle_morph_speed_p%d" d = <player>
    KillSpawnedScript id = <morph_id>
    SpawnScriptNow id = <morph_id> morph_scroll_speed params = { player = <player> difficulty = <difficulty> blend_time = 2 }
endscript

// Zurdo: la autopista y los botones cambian de lado (lefthanded_gems / lefthanded_button_ups)
script re_battle_lefty player = 1 ms = 5000
    if (<player> = 1)
        if ($re_battle_p1_lefty = 0)
            GetPlayerInfo <player> lefthanded_gems
            Change re_battle_p1_lefty_orig = <lefthanded_gems>
        endif
        Change re_battle_p1_lefty = 1
        orig = ($re_battle_p1_lefty_orig)
    else
        if ($re_battle_p2_lefty = 0)
            GetPlayerInfo <player> lefthanded_gems
            Change re_battle_p2_lefty_orig = <lefthanded_gems>
        endif
        Change re_battle_p2_lefty = 1
        orig = ($re_battle_p2_lefty_orig)
    endif
    flipped = 1
    if (<orig> = 1)
        flipped = 0
    endif
    SetPlayerInfo <player> lefthanded_gems = <flipped>
    SetPlayerInfo <player> lefthanded_button_ups = <flipped>
    Wait (<ms> / 1000.0) seconds
    re_battle_restore_lefty player = <player>
endscript

script re_battle_restore_lefty player = 1
    if (<player> = 1)
        if ($re_battle_p1_lefty = 0)
            return
        endif
        Change re_battle_p1_lefty = 0
        orig = ($re_battle_p1_lefty_orig)
    else
        if ($re_battle_p2_lefty = 0)
            return
        endif
        Change re_battle_p2_lefty = 0
        orig = ($re_battle_p2_lefty_orig)
    endif
    SetPlayerInfo <player> lefthanded_gems = <orig>
    SetPlayerInfo <player> lefthanded_button_ups = <orig>
endscript

// Cuerda rota: un traste deja de funcionar hasta pulsarlo 6/8/10/12 veces (en facil solo los 3
// primeros, en medio los 4 primeros)
script re_battle_break_string player = 1
    if (<player> = 1)
        if ($re_battle_p1_broken >= 0)
            return
        endif
    else
        if ($re_battle_p2_broken >= 0)
            return
        endif
    endif
    re_battle_diff_index player = <player>
    highest = 5
    if (<idx> = 0)
        highest = 3
    elseif (<idx> = 1)
        highest = 4
    endif
    GetRandomValue name = fret a = 0 b = (<highest> - 1) integer
    re_battle_repair_count player = <player>
    re_battle_is_cpu player = <player>
    if (<cpu> = 1)
        re_battle_boss_values
        count = <repair_string>
    endif
    if (<player> = 1)
        Change re_battle_p1_broken = <fret>
        Change re_battle_p1_broken_left = <count>
    else
        Change re_battle_p2_broken = <fret>
        Change re_battle_p2_broken_left = <count>
    endif
    re_battle_update_mask player = <player>
    switch <fret>
        case 0
            fret_name = "VERDE"
        case 1
            fret_name = "ROJO"
        case 2
            fret_name = "AMARILLO"
        case 3
            fret_name = "AZUL"
        default
            fret_name = "NARANJA"
    endswitch
    if (<cpu> = 1)
        SpawnScriptNow re_battle_cpu_repair params = { player = <player> whammy = 0 }
    else
        SpawnScriptNow re_battle_repair_string params = { player = <player> fret = <fret> }
    endif
endscript

// Whammy: no se puede tocar ninguna nota hasta mover la palanca 3/4/5/6 veces
script re_battle_whammy_attack player = 1
    re_battle_repair_count player = <player> whammy = 1
    re_battle_is_cpu player = <player>
    if (<cpu> = 1)
        re_battle_boss_values
        count = <repair_whammy>
    endif
    if (<player> = 1)
        if ($re_battle_p1_whammy_left > 0)
            Change re_battle_p1_whammy_left = ($re_battle_p1_whammy_left + <count>)
            return
        endif
        Change re_battle_p1_whammy_left = <count>
    else
        if ($re_battle_p2_whammy_left > 0)
            Change re_battle_p2_whammy_left = ($re_battle_p2_whammy_left + <count>)
            return
        endif
        Change re_battle_p2_whammy_left = <count>
    endif
    re_battle_update_mask player = <player>
    if (<cpu> = 1)
        SpawnScriptNow re_battle_cpu_repair params = { player = <player> whammy = 1 }
    else
        SpawnScriptNow re_battle_repair_whammy params = { player = <player> }
    endif
endscript

// trastes que el juego no ve (battle_input.cpp): bit 0 verde ... bit 4 naranja
script re_battle_update_mask player = 1
    if (<player> = 1)
        broken = ($re_battle_p1_broken)
        whammy_left = ($re_battle_p1_whammy_left)
    else
        broken = ($re_battle_p2_broken)
        whammy_left = ($re_battle_p2_whammy_left)
    endif
    mask = 0
    if (<whammy_left> > 0)
        mask = 31
    else
        switch <broken>
            case 0
                mask = 1
            case 1
                mask = 2
            case 2
                mask = 4
            case 3
                mask = 8
            case 4
                mask = 16
        endswitch
    endif
    re_battle_is_cpu player = <player>
    if (<cpu> = 1)
        mask = 0
    endif
    if (<player> = 1)
        Change re_battle_mask_p1 = <mask>
    else
        Change re_battle_mask_p2 = <mask>
    endif
    re_battle_update_attack_icons player = <player>
endscript

script re_battle_fret_bit fret = 0
    switch <fret>
        case 0
            return bit = 1
        case 1
            return bit = 2
        case 2
            return bit = 4
        case 3
            return bit = 8
        default
            return bit = 16
    endswitch
endscript

// el traste esta pulsado en el mando real (sin mascara)?
script re_battle_fret_down player = 1 fret = 0
    if (<player> = 1)
        frets = ($re_battle_frets_p1)
    else
        frets = ($re_battle_frets_p2)
    endif
    re_battle_fret_bit fret = <fret>
    // sin operadores de bits: se quitan los bits altos restando
    v = <frets>
    b = 16
    begin
        if (<b> = <bit>)
            if (<v> >= <b>)
                return down = 1
            endif
            return down = 0
        endif
        if (<v> >= <b>)
            v = (<v> - <b>)
        endif
        b = (<b> / 2)
    repeat 5
    return down = 0
endscript

script re_battle_repair_string player = 1 fret = 0
    was_down = 1
    begin
        if ($re_battle_active = 0 or $re_battle_over = 1)
            break
        endif
        re_battle_fret_down player = <player> fret = <fret>
        if (<down> = 1 and <was_down> = 0)
            if (<player> = 1)
                Change re_battle_p1_broken_left = ($re_battle_p1_broken_left - 1)
                left = ($re_battle_p1_broken_left)
            else
                Change re_battle_p2_broken_left = ($re_battle_p2_broken_left - 1)
                left = ($re_battle_p2_broken_left)
            endif
            re_battle_update_attack_icons player = <player>
            if (<left> <= 0)
                break
            endif
        endif
        was_down = <down>
        Wait 1 gameframe
    repeat
    if (<player> = 1)
        Change re_battle_p1_broken = -1
        Change re_battle_p1_broken_left = 0
    else
        Change re_battle_p2_broken = -1
        Change re_battle_p2_broken_left = 0
    endif
    re_battle_update_mask player = <player>
    if ($re_battle_over = 0)
        re_battle_highway_text player = <player> text = "CUERDA REPARADA"
    endif
endscript

script re_battle_repair_whammy player = 1
    pulled = 1
    begin
        if ($re_battle_active = 0 or $re_battle_over = 1)
            break
        endif
        if (<player> = 1)
            w = ($re_battle_whammy_p1)
        else
            w = ($re_battle_whammy_p2)
        endif
        if (<w> >= 75 and <pulled> = 0)
            pulled = 1
            if (<player> = 1)
                Change re_battle_p1_whammy_left = ($re_battle_p1_whammy_left - 1)
                left = ($re_battle_p1_whammy_left)
            else
                Change re_battle_p2_whammy_left = ($re_battle_p2_whammy_left - 1)
                left = ($re_battle_p2_whammy_left)
            endif
            re_battle_update_attack_icons player = <player>
            if (<left> <= 0)
                break
            endif
        elseif (<w> <= 55)
            pulled = 0
        endif
        Wait 1 gameframe
    repeat
    if (<player> = 1)
        Change re_battle_p1_whammy_left = 0
    else
        Change re_battle_p2_whammy_left = 0
    endif
    re_battle_update_mask player = <player>
    if ($re_battle_over = 0)
        re_battle_highway_text player = <player> text = "WHAMMY LIBERADO"
    endif
endscript

// la CPU repara al ritmo de los jefes de GH3 (BrokenStringSpeed / WhammySpeed, maximo 60 s)
script re_battle_cpu_repair player = 2 whammy = 0
    re_battle_boss_values
    step = <string_speed>
    if (<whammy> = 1)
        step = <whammy_speed>
    endif
    re_battle_now
    give_up = (<now> + 60000)
    begin
        Wait <step> seconds
        if ($re_battle_active = 0 or $re_battle_over = 1)
            break
        endif
        re_battle_now
        if (<now> >= <give_up>)
            break
        endif
        if (<player> = 1)
            if (<whammy> = 1)
                Change re_battle_p1_whammy_left = ($re_battle_p1_whammy_left - 1)
                left = ($re_battle_p1_whammy_left)
            else
                Change re_battle_p1_broken_left = ($re_battle_p1_broken_left - 1)
                left = ($re_battle_p1_broken_left)
            endif
        else
            if (<whammy> = 1)
                Change re_battle_p2_whammy_left = ($re_battle_p2_whammy_left - 1)
                left = ($re_battle_p2_whammy_left)
            else
                Change re_battle_p2_broken_left = ($re_battle_p2_broken_left - 1)
                left = ($re_battle_p2_broken_left)
            endif
        endif
        re_battle_update_attack_icons player = <player>
        if (<left> <= 0)
            break
        endif
    repeat
    if (<player> = 1)
        if (<whammy> = 1)
            Change re_battle_p1_whammy_left = 0
        else
            Change re_battle_p1_broken = -1
            Change re_battle_p1_broken_left = 0
        endif
    else
        if (<whammy> = 1)
            Change re_battle_p2_whammy_left = 0
        else
            Change re_battle_p2_broken = -1
            Change re_battle_p2_broken_left = 0
        endif
    endif
    re_battle_update_attack_icons player = <player>
endscript

// Drenaje mortal (battle_death_lick): la vida baja como un fallo cada 0,1 s hasta llegar a 0;
// si ya lo estaba sufriendo, va el doble de rapido
script re_battle_death_drain player = 1
    if (<player> = 1)
        speed = ($re_battle_p1_death_speed)
    else
        speed = ($re_battle_p2_death_speed)
    endif
    if (<speed> > 0.0)
        speed = (<speed> * 0.5)
        if (<player> = 1)
            Change re_battle_p1_death_speed = <speed>
        else
            Change re_battle_p2_death_speed = <speed>
        endif
        return
    endif
    if (<player> = 1)
        Change re_battle_p1_death_speed = 0.1
    else
        Change re_battle_p2_death_speed = 0.1
    endif
    re_battle_note_delta player = <player> good = 0
    begin
        if ($re_battle_active = 0 or $re_battle_over = 1)
            break
        endif
        re_battle_add_health player = <player> delta = <delta>
        if (<player> = 1)
            speed = ($re_battle_p1_death_speed)
        else
            speed = ($re_battle_p2_death_speed)
        endif
        Wait <speed> seconds
    repeat
endscript

script re_battle_clear_effects player = 1
    if (<player> = 1)
        Change re_battle_p1_broken = -1
        Change re_battle_p1_whammy_left = 0
        Change re_battle_p1_until = 0
        Change re_battle_p1_double_until = 0
        Change re_battle_p1_death_speed = 0.0
        Change re_battle_mask_p1 = 0
    else
        Change re_battle_p2_broken = -1
        Change re_battle_p2_whammy_left = 0
        Change re_battle_p2_until = 0
        Change re_battle_p2_double_until = 0
        Change re_battle_p2_death_speed = 0.0
        Change re_battle_mask_p2 = 0
    endif
    re_battle_is_cpu player = <player>
    if (<visual> = 1)
        GetNumPlayersInGame
        if (<player> <= <num_players>)
            re_battle_restore_lefty player = <player>
            re_battle_restore_difficulty player = <player>
        endif
    endif
endscript

// -----------------------------------------------------------------------------
// CPU: lanza sus cartas y consigue las de las frases que el jugador toca
// -----------------------------------------------------------------------------
script re_battle_cpu_loop
    begin
        if ($re_battle_active = 0 or $re_battle_over = 1 or $re_battle_vs_cpu = 0)
            return
        endif
        Wait 0.25 seconds
        cpu = ($re_battle_cpu_player)
        re_battle_now
        if ($re_battle_cpu_bot = 1)
            re_battle_cpu_accuracy
        elseif (<now> >= $re_battle_cpu_next_card)
            Change re_battle_cpu_next_card = (<now> + 45000)
            SpawnScriptNow re_battle_cpu_phrase
        endif
        re_battle_get_cards player = <cpu>
        if (<count> > 0)
            re_battle_now
            if (<now> >= $re_battle_cpu_next_fire)
                re_battle_fire player = <cpu>
                re_battle_boss_values
                GetRandomValue name = extra a = 0 b = 2000 integer
                Change re_battle_cpu_next_fire = (<now> + (<fire_delay> * 1000) + <extra>)
            endif
        endif
    repeat
endscript

script re_battle_input_loop
    was1 = 1
    was2 = 1
    begin
        if ($re_battle_active = 0 or $re_battle_over = 1)
            return
        endif
        s1 = ($re_battle_star_p1)
        s2 = ($re_battle_star_p2)
        if (<s1> = 1 and <was1> = 0)
            re_battle_is_cpu player = 1
            if (<cpu> = 0)
                re_battle_fire player = 1
            endif
        endif
        if (<s2> = 1 and <was2> = 0)
            re_battle_is_cpu player = 2
            if (<cpu> = 0)
                re_battle_fire player = 2
            endif
        endif
        was1 = <s1>
        was2 = <s2>
        Wait 1 gameframe
    repeat
endscript

// la CPU completa la frase si no ha fallado en las ultimas notas
script re_battle_cpu_phrase delay = 0.0
    if (<delay> > 0.0)
        Wait <delay> seconds
    endif
    if ($re_battle_cpu_recent_miss > 0)
        return
    endif
    re_battle_award player = ($re_battle_cpu_player)
endscript

// muerte subita en los ultimos 30 s si los dos siguen vivos (en GH3 era al acabar la cancion);
// si la cancion acaba sin K.O. gana quien tenga mas vida
script re_battle_song_watcher
    Playlist_GetCurrentSong
    SongFileManager func = get_song_end_time song_name = <current_song>
    begin
        if ($re_battle_active = 0 or $re_battle_over = 1)
            return
        endif
        Wait 0.5 seconds
        re_battle_now
        if ($re_battle_sudden_death = 0)
            if (<now> >= (<total_end_time> - 30000))
                re_battle_start_sudden_death
            endif
        endif
        if (<now> >= (<total_end_time> - 1500))
            if ($re_battle_over = 0)
                Change re_battle_over = 1
                re_battle_clear_effects player = 1
                re_battle_clear_effects player = 2
                if ($re_battle_health_p1 >= $re_battle_health_p2)
                    winner = 1
                else
                    winner = 2
                endif
                if ($re_battle_vs_cpu = 1)
                    if (<winner> = $re_battle_human_player)
                        re_battle_alert text = "HAS GANADO LA BATALLA"
                    else
                        re_battle_alert text = "HAS PERDIDO LA BATALLA"
                    endif
                else
                    FormatText textname = msg "GANA EL JUGADOR %d" d = <winner>
                    re_battle_alert text = <msg>
                endif
            endif
            return
        endif
    repeat
endscript

script re_battle_start_sudden_death
    Change re_battle_sudden_death = 1
    re_battle_alert text = "MUERTE SUBITA" death = 1
    // cada uno recibe un Drenaje mortal
    re_battle_award player = 1 powerup = 8
    re_battle_award player = 2 powerup = 8
endscript

// -----------------------------------------------------------------------------
// HUD de GH3 (battle_hud_2d_elements, coordenadas de 1280x720)
// -----------------------------------------------------------------------------
script re_battle_rock_pos player = 1
    if (<player> = 1)
        return pos = (280.0, 100.0)
    endif
    return pos = (1180.0, 100.0)
endscript

// posicion y escala de las cartas: card_1_off, card_2_off y card_3_off encadenados
script re_battle_card_pos player = 1 slot = 0
    re_battle_rock_pos player = <player>
    if (<player> = 1)
        c1 = (<pos> + (26.0, 114.0))
        c2 = (<c1> + (-44.0, 11.0))
        c3 = (<c2> + (-53.0, 37.0))
    else
        c1 = (<pos> + (-200.0, 114.0))
        c2 = (<c1> + (44.0, 11.0))
        c3 = (<c2> + (53.0, 37.0))
    endif
    switch <slot>
        case 0
            return pos = <c1> scale = 1.0
        case 1
            return pos = <c2> scale = 0.55
        default
            return pos = <c3> scale = 0.4
    endswitch
endscript

script re_battle_create_hud
    re_battle_destroy_hud
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_battle_hud_root
        pos = (0.0, 0.0)
        just = [ left top ]
        z_priority = 200
    }
    re_battle_create_meter player = 1
    re_battle_create_meter player = 2
    re_battle_update_meter player = 1
    re_battle_update_meter player = 2
    re_battle_update_cards player = 1
    re_battle_update_cards player = 2
endscript

script re_battle_create_meter player = 1
    FormatText checksumname = cont "re_battle_rock_p%d" d = <player>
    re_battle_rock_pos player = <player>
    CreateScreenElement {
        type = ContainerElement
        parent = re_battle_hud_root
        id = <cont>
        pos = (<pos> - (96.0, 0.0))
        just = [ left top ]
        scale = 0.75
        z_priority = 210
    }
    FormatText checksumname = bg_red "re_battle_rock_red_p%d" d = <player>
    FormatText checksumname = bg_yellow "re_battle_rock_yellow_p%d" d = <player>
    FormatText checksumname = bg_green "re_battle_rock_green_p%d" d = <player>
    FormatText checksumname = l_red "re_battle_light_red_p%d" d = <player>
    FormatText checksumname = l_yellow "re_battle_light_yellow_p%d" d = <player>
    FormatText checksumname = l_green "re_battle_light_green_p%d" d = <player>
    FormatText checksumname = needle "re_battle_needle_p%d" d = <player>
    CreateScreenElement { type = SpriteElement parent = <cont> id = <bg_red> texture = hud_rock_bg_red dims = (256.0, 256.0) pos = (0.0, 0.0) just = [ left top ] z_priority = 214 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = <cont> id = <bg_yellow> texture = hud_rock_bg_yellow dims = (256.0, 256.0) pos = (0.0, 0.0) just = [ left top ] z_priority = 215 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = <cont> id = <bg_green> texture = hud_rock_bg_green dims = (256.0, 256.0) pos = (0.0, 0.0) just = [ left top ] z_priority = 216 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = <cont> texture = hud_rock_lights_all dims = (256.0, 128.0) pos = (0.0, 0.0) just = [ left top ] z_priority = 217 }
    CreateScreenElement { type = SpriteElement parent = <cont> id = <l_red> texture = hud_rock_lights_red dims = (128.0, 128.0) pos = (0.0, 0.0) just = [ left top ] z_priority = 218 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = <cont> id = <l_yellow> texture = hud_rock_lights_yellow dims = (128.0, 128.0) pos = (128.0, 0.0) just = [ center top ] z_priority = 218 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = <cont> id = <l_green> texture = hud_rock_lights_green dims = (128.0, 128.0) pos = (128.0, 0.0) just = [ left top ] z_priority = 218 alpha = 0.0 }
    CreateScreenElement { type = SpriteElement parent = <cont> id = <needle> texture = hud_rock_needle dims = (16.0, 128.0) pos = (132.0, 165.0) just = [ 0.5 0.8 ] z_priority = 219 }
    CreateScreenElement { type = SpriteElement parent = <cont> texture = hud_2p_battle_frame dims = (256.0, 256.0) pos = (0.0, 10.0) just = [ left top ] z_priority = 220 }
    // nombre debajo del medidor
    re_battle_is_cpu player = <player>
    if (<cpu> = 1)
        re_battle_cpu_label
    else
        FormatText textname = label "JUGADOR %d" d = <player>
    endif
    label_pos = (128.0, 236.0)
    label_just = [ center top ]
    status_pos = (128.0, 272.0)
    if (<player> = 2)
        label_pos = (250.0, 236.0)
        label_just = [ right top ]
        status_pos = (250.0, 272.0)
    endif
    CreateScreenElement {
        type = TextElement
        parent = <cont>
        font = fontgrid_title_a1
        text = <label>
        scale = 0.5
        pos = <label_pos>
        just = <label_just>
        rgba = [ 235 235 235 255 ]
        z_priority = 221
    }
    // estado de los ataques que sufre (cuerda rota, whammy)
    FormatText checksumname = status "re_battle_status_p%d" d = <player>
    CreateScreenElement {
        type = TextElement
        parent = <cont>
        id = <status>
        font = fontgrid_title_a1
        text = ""
        scale = 0.45
        pos = <status_pos>
        just = <label_just>
        rgba = [ 255 90 60 255 ]
        z_priority = 221
    }
endscript

script re_battle_cpu_label
    switch ($re_battle_cpu_diff)
        case 0
            return label = "CPU - FACIL"
        case 1
            return label = "CPU - MEDIO"
        case 2
            return label = "CPU - DIFICIL"
        default
            return label = "CPU - EXPERTO"
    endswitch
endscript

// aguja: vida 0 -> -60 grados, 2 -> +60; zonas de color con health_poor_medium / health_medium_good
script re_battle_update_meter player = 1
    FormatText checksumname = needle "re_battle_needle_p%d" d = <player>
    if not ScreenElementExists id = <needle>
        return
    endif
    re_battle_get_health player = <player>
    angle = ((<health> - 1.0) * 60.0)
    <needle> :SE_SetProps rot_angle = <angle> time = 0.1
    red = 0.0
    yellow = 0.0
    green = 0.0
    if (<health> < 0.6666)
        red = 1.0
    elseif (<health> < 1.3333)
        yellow = 1.0
    else
        green = 1.0
    endif
    FormatText checksumname = e "re_battle_rock_red_p%d" d = <player>
    <e> :SE_SetProps alpha = <red>
    FormatText checksumname = e "re_battle_light_red_p%d" d = <player>
    <e> :SE_SetProps alpha = <red>
    FormatText checksumname = e "re_battle_rock_yellow_p%d" d = <player>
    <e> :SE_SetProps alpha = <yellow>
    FormatText checksumname = e "re_battle_light_yellow_p%d" d = <player>
    <e> :SE_SetProps alpha = <yellow>
    FormatText checksumname = e "re_battle_rock_green_p%d" d = <player>
    <e> :SE_SetProps alpha = <green>
    FormatText checksumname = e "re_battle_light_green_p%d" d = <player>
    <e> :SE_SetProps alpha = <green>
endscript

// hammer_rock_meter: el medidor de la victima da un golpe
script re_battle_hammer_meter player = 1
    SpawnScriptNow re_battle_hammer_meter_spawned params = { player = <player> }
endscript

script re_battle_hammer_meter_spawned player = 1
    FormatText checksumname = cont "re_battle_rock_p%d" d = <player>
    if not ScreenElementExists id = <cont>
        return
    endif
    <cont> :SE_SetProps scale = 0.9 rot_angle = 6 time = 0.08
    Wait 0.08 seconds
    if ScreenElementExists id = <cont>
        <cont> :SE_SetProps scale = 0.75 rot_angle = 0 time = 0.15
    endif
endscript

script re_battle_card_fly player = 1 powerup = 1
    if not ScreenElementExists id = re_battle_hud_root
        return
    endif
    // centro de los botones de la autopista en pantalla (1280x720): una autopista o dos
    x = 640.0
    if ($re_battle_vs_cpu = 0 or $re_battle_cpu_bot = 1)
        if (<player> = 1)
            x = 353.0
        else
            x = 913.0
        endif
    endif
    start = (((1.0, 0.0) * <x>) + (0.0, 560.0))
    re_battle_powerup_info powerup = <powerup>
    re_battle_card_pos player = <player> slot = 0
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_root
        texture = <card>
        dims = (64.0, 64.0)
        pos = <start>
        just = [ center center ]
        alpha = 0.5
        scale = 1.6
        z_priority = 245
    }
    fly = <id>
    <fly> :SE_SetProps pos = <pos> alpha = 1.0 scale = 1.0 time = 0.45
    Wait 0.45 seconds
    if ScreenElementExists id = <fly>
        DestroyScreenElement id = <fly>
    endif
    re_battle_update_cards player = <player>
endscript

// pila de cartas: se vuelve a dibujar entera
script re_battle_update_cards player = 1 new_card = 0
    if not ScreenElementExists id = re_battle_hud_root
        return
    endif
    FormatText checksumname = cont "re_battle_cards_p%d" d = <player>
    if ScreenElementExists id = <cont>
        DestroyScreenElement id = <cont>
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = re_battle_hud_root
        id = <cont>
        pos = (0.0, 0.0)
        just = [ left top ]
        z_priority = 230
    }
    re_battle_get_cards player = <player>
    if (<count> = 0)
        return
    endif
    // la de arriba (la ultima conseguida) va en la posicion grande
    slot = 0
    i = <count>
    begin
        switch <i>
            case 3
                p = <s2>
            case 2
                p = <s1>
            default
                p = <s0>
        endswitch
        re_battle_powerup_info powerup = <p>
        re_battle_card_pos player = <player> slot = <slot>
        dims = ((64.0, 64.0) * <scale>)
        CreateScreenElement {
            type = SpriteElement
            parent = <cont>
            texture = <card>
            dims = <dims>
            pos = <pos>
            just = [ center center ]
            z_priority = (240 - <slot>)
        }
        if (<slot> = 0 and <new_card> = 1)
            // battlemode_ready: entra medio transparente y grande y se coloca en 0,3 s
            <id> :SE_SetProps alpha = 0.5 scale = 1.6
            <id> :SE_SetProps alpha = 1.0 scale = 1.0 time = 0.3
        endif
        slot = (<slot> + 1)
        i = (<i> - 1)
    repeat <count>
endscript

script re_battle_update_attack_icons player = 1
    FormatText checksumname = status "re_battle_status_p%d" d = <player>
    if not ScreenElementExists id = <status>
        return
    endif
    if (<player> = 1)
        whammy_left = ($re_battle_p1_whammy_left)
        broken = ($re_battle_p1_broken)
        broken_left = ($re_battle_p1_broken_left)
    else
        whammy_left = ($re_battle_p2_whammy_left)
        broken = ($re_battle_p2_broken)
        broken_left = ($re_battle_p2_broken_left)
    endif
    if (<whammy_left> > 0)
        FormatText textname = t "WHAMMY x%d" d = <whammy_left>
    elseif (<broken> >= 0)
        FormatText textname = t "CUERDA ROTA x%d" d = <broken_left>
    else
        t = ""
    endif
    <status> :SE_SetProps text = <t>
endscript

// animate_steal: la mano lleva la carta de un medidor al otro
script re_battle_steal_hand from = 2 to = 1
    if not ScreenElementExists id = re_battle_hud_root
        return
    endif
    re_battle_card_pos player = <from> slot = 0
    start = <pos>
    re_battle_card_pos player = <to> slot = 0
    CreateScreenElement {
        type = SpriteElement
        parent = re_battle_hud_root
        texture = battle_hud_steal_hand_open
        dims = (137.0, 157.0)
        pos = <start>
        just = [ center center ]
        z_priority = 260
    }
    hand = <id>
    Wait 0.25 seconds
    if not ScreenElementExists id = <hand>
        return
    endif
    <hand> :SE_SetProps texture = battle_hud_steal_hand
    <hand> :SE_SetProps pos = <pos> time = 0.5
    Wait 0.6 seconds
    if ScreenElementExists id = <hand>
        <hand> :SE_SetProps alpha = 0.0 time = 0.2
        Wait 0.2 seconds
        if ScreenElementExists id = <hand>
            DestroyScreenElement id = <hand>
        endif
    endif
endscript

// aviso grande en el centro (muerte subita, resultado)
script re_battle_alert text = "" death = 0
    if ScreenElementExists id = re_battle_alert_box
        DestroyScreenElement id = re_battle_alert_box
    endif
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_battle_alert_box
        pos = (640.0, 200.0)
        just = [ center center ]
        z_priority = 300
    }
    if (<death> = 1)
        CreateScreenElement {
            type = SpriteElement
            parent = re_battle_alert_box
            texture = battle_alert_death
            dims = (384.0, 192.0)
            pos = (0.0, 0.0)
            just = [ center center ]
            z_priority = 301
        }
        CreateScreenElement {
            type = SpriteElement
            parent = re_battle_alert_box
            texture = icon_attack_deth_128
            dims = (96.0, 96.0)
            pos = (0.0, -10.0)
            just = [ center center ]
            z_priority = 302
        }
    endif
    CreateScreenElement {
        type = TextElement
        parent = re_battle_alert_box
        font = fontgrid_title_a1
        text = <text>
        scale = 0.5
        pos = (0.0, 80.0)
        just = [ center center ]
        rgba = [ 255 230 80 255 ]
        z_priority = 303
    }
    SpawnScriptNow re_battle_alert_fade
endscript

script re_battle_alert_fade
    Wait 3 seconds
    if ScreenElementExists id = re_battle_alert_box
        re_battle_alert_box :SE_SetProps alpha = 0.0 time = 0.5
        Wait 0.5 seconds
        if ScreenElementExists id = re_battle_alert_box
            DestroyScreenElement id = re_battle_alert_box
        endif
    endif
endscript

// texto sobre la autopista del jugador
script re_battle_highway_text player = 1 text = ""
    FormatText checksumname = msg_id "re_battle_hw_msg_p%d" d = <player>
    if ScreenElementExists id = <msg_id>
        DestroyScreenElement id = <msg_id>
    endif
    if not ScreenElementExists id = re_battle_hud_root
        return
    endif
    if (<player> = 1)
        pos = (60.0, 322.0)
        just = [ left top ]
    else
        pos = (1220.0, 322.0)
        just = [ right top ]
    endif
    CreateScreenElement {
        type = TextElement
        parent = re_battle_hud_root
        id = <msg_id>
        font = fontgrid_title_a1
        text = <text>
        scale = 0.36
        pos = <pos>
        just = <just>
        rgba = [ 255 255 255 235 ]
        z_priority = 250
    }
    SpawnScriptNow re_battle_fade_text params = { id = <msg_id> }
endscript

script re_battle_fade_text id = none
    Wait 1.6 seconds
    if ScreenElementExists id = <id>
        <id> :SE_SetProps alpha = 0.0 time = 0.4
        Wait 0.4 seconds
        if ScreenElementExists id = <id>
            DestroyScreenElement id = <id>
        endif
    endif
endscript

script re_battle_destroy_hud
    if ScreenElementExists id = re_battle_hud_root
        DestroyScreenElement id = re_battle_hud_root
    endif
    if ScreenElementExists id = re_battle_alert_box
        DestroyScreenElement id = re_battle_alert_box
    endif
    if ScreenElementExists id = re_battle_hw_msg_p1
        DestroyScreenElement id = re_battle_hw_msg_p1
    endif
    if ScreenElementExists id = re_battle_hw_msg_p2
        DestroyScreenElement id = re_battle_hw_msg_p2
    endif
endscript

// -----------------------------------------------------------------------------
// Inicio y fin
// -----------------------------------------------------------------------------
script re_battle_load_pak
    if ($re_battle_pak = 0)
        if LoadPak "pak/re_gh3_batalla.pak" heap = heap_global_pak
            Change re_battle_pak = 1
        else
            Change re_battle_pak = 2
        endif
    endif
endscript

script re_battle_setup_cpu
    Change re_battle_cpu_bot = 0
    GetNumPlayersInGame
    // la CPU ya preparada en el lobby (jugador 2 bot)
    if (<num_players> = 2)
        GetPlayerInfo 2 bot_play
        if (<bot_play> = 1)
            SetPlayerInfo 2 bot_show_debug_widget = 0
            Change re_battle_cpu_bot = 1
        endif
        return
    endif
    if (<num_players> != 1)
        return
    endif
    GetFirstPlayer
    if (<player> != 1)
        return
    endif
    GetPlayerInfo 1 part
    GetPlayerInfo 1 difficulty
    GetPlayerInfo 1 controller
    cpu_ctrl = 1
    if (<controller> = 1)
        cpu_ctrl = 2
    endif
    SetPlayerInfo 2 part = <part>
    SetPlayerInfo 2 difficulty = <difficulty>
    SetPlayerInfo 2 controller = <cpu_ctrl>
    SetPlayerInfo 2 band = 1
    SetPlayerInfo 2 in_game = 1
    // siempre un rockero de serie (Johnny Napalm, de GH3): uno al azar podia ser un personaje importado
    // pesado y cerrar el juego al cargarlo (sub_826F7390)
    get_savegame_from_controller controller = <controller>
    SetPlayerInfo 2 character_savegame = <savegame>
    SetPlayerInfo 2 character_id = GH_Rocker_Johnny
    BotPlayOn player = 2
    SetPlayerInfo 2 bot_show_debug_widget = 0
    SetPlayerInfo 2 bot_hit_percent = 1.0
    destroyBotDebugWidget player = 2
    Change re_battle_cpu_bot = 1
endscript

script re_battle_remove_cpu
    if ($re_battle_cpu_bot = 0)
        return
    endif
    Change re_battle_cpu_bot = 0
    BotPlayOff player = 2
    SetPlayerInfo 2 in_game = 0
endscript

script re_battle_init_game
    re_battle_load_pak
    Change re_battle_over = 0
    Change re_battle_sudden_death = 0
    Change re_battle_health_p1 = 1.0
    Change re_battle_health_p2 = 1.0
    re_battle_set_cards player = 1 count = 0
    re_battle_set_cards player = 2 count = 0
    Change re_battle_p1_last = 0
    Change re_battle_p2_last = 0
    Change re_battle_p1_diffup = 0
    Change re_battle_p2_diffup = 0
    Change re_battle_p1_lefty = 0
    Change re_battle_p2_lefty = 0
    Change re_battle_p1_broken_left = 0
    Change re_battle_p2_broken_left = 0
    Change re_battle_cpu_recent_miss = 0
    Change re_battle_cpu_next_fire = 0
    Change re_battle_cpu_next_card = 30000
    Change re_battle_ctrl_p1 = -1
    Change re_battle_ctrl_p2 = -1
    re_battle_clear_effects player = 1
    re_battle_clear_effects player = 2

    // 1 jugador: contra la CPU (jugador 2 bot si se pudo crear; si no, una CPU sin autopista)
    GetNumPlayersInGame
    if ($re_battle_cpu_bot = 1)
        Change re_battle_vs_cpu = 1
        Change re_battle_human_player = 1
        Change re_battle_cpu_player = 2
        re_battle_diff_index player = 1
        Change re_battle_cpu_diff = <idx>
    elseif (<num_players> <= 1)
        Change re_battle_vs_cpu = 1
        Change re_battle_human_player = 1
        Change re_battle_cpu_player = 2
        if (<num_players> = 0)
            SetPlayerInfo 1 in_game = 1
            SetPlayerInfo 1 band = 1
        endif
        // la CPU toca en la dificultad del jugador
        re_battle_diff_index player = 1
        Change re_battle_cpu_diff = <idx>
    else
        Change re_battle_vs_cpu = 0
        Change re_battle_human_player = 1
        Change re_battle_cpu_player = 2
    endif
    // con bot_play el mando del jugador es el del bot: get_actual_controller da el real
    get_actual_controller player = 1
    Change re_battle_ctrl_p1 = <controller>
    if ($re_battle_vs_cpu = 0)
        get_actual_controller player = 2
        Change re_battle_ctrl_p2 = <controller>
    endif
    Change re_battle_active = 1
endscript

script re_battle_kill_scripts
    KillSpawnedScript name = re_battle_cpu_loop
    KillSpawnedScript name = re_battle_song_watcher
    KillSpawnedScript name = re_battle_cpu_phrase
    KillSpawnedScript name = re_battle_cpu_repair
    KillSpawnedScript name = re_battle_repair_string
    KillSpawnedScript name = re_battle_repair_whammy
    KillSpawnedScript name = re_battle_death_drain
    KillSpawnedScript name = re_battle_difficulty_up
    KillSpawnedScript name = re_battle_lefty
    KillSpawnedScript name = re_battle_steal_hand
    KillSpawnedScript name = re_battle_finish
    KillSpawnedScript name = re_battle_input_loop
    KillSpawnedScript name = re_battle_amp_overload
    KillSpawnedScript name = re_battle_sway_highway
    KillSpawnedScript name = re_battle_card_fly
    KillSpawnedScript name = re_battle_set_difficulty
endscript

// al empezar (o reiniciar) cada cancion de batalla
script re_battle_start_song
    Change re_dbg_mark = 401
    re_battle_kill_scripts
    re_battle_init_game
    Change re_dbg_mark = 402
    if ($re_battle_cpu_bot = 1)
        SetPlayerInfo 2 bot_show_debug_widget = 0
        SetPlayerInfo 2 bot_hit_percent = 1.0
        destroyBotDebugWidget player = 2
    endif
    re_battle_create_hud
    Change re_dbg_mark = 403
    SpawnScriptNow re_battle_song_watcher
    SpawnScriptNow re_battle_input_loop
    if ($re_battle_vs_cpu = 1)
        SpawnScriptNow re_battle_cpu_loop
    endif
    Change re_dbg_mark = 404
endscript

script re_battle_end_game
    re_battle_kill_scripts
    if ($re_battle_active = 1)
        re_battle_clear_effects player = 1
        re_battle_clear_effects player = 2
    endif
    Change re_battle_active = 0
    Change re_battle_mask_p1 = 0
    Change re_battle_mask_p2 = 0
    re_battle_destroy_hud
endscript


// =============================================================================
// Enganches al motor de Warriors of Rock
// ('battle' es una regla del modo competitivo que registra qb_bridge.cpp copiando la de faceoff)
// =============================================================================
hook update_game_rule_box is_game_rule_playable game_rules_choose_rule_set GuitarEvent_StarSequenceBonus star_power_activate competitive_main_enter competitive_main_exit band_lobby_check_continue_private_competitive band_lobby_satisfy_min_players band_lobby_continue_vs band_lobby_start_public_matchmaking songlist_continue ui_create_play_song_spawned competitive_song_started GuitarEvent_HitNotes GuitarEvent_MissedNote

// nota acertada / fallada: vida de batalla y cuenta de los solos
script GuitarEvent_HitNotes
    re_orig_GuitarEvent_HitNotes <...>
    re_solo_nota <...> good = 1                 // secciones de solo (qb/solos.q)
    if ($re_battle_active = 1)
        re_battle_player_note player = <player> good = 1
    endif
endscript

script GuitarEvent_MissedNote extended_miss = 0
    re_orig_GuitarEvent_MissedNote <...>
    if (<extended_miss> = 0)
        re_solo_nota <...> good = 0             // secciones de solo (qb/solos.q)
    endif
    if ($re_battle_active = 1)
        if (<extended_miss> = 0)
            re_battle_player_note player = <player> good = 0
        endif
    endif
endscript

// frase de Star Power completada: carta de ataque (en vez de Star Power)
script GuitarEvent_StarSequenceBonus
    if ($re_battle_active = 1)
        re_battle_is_cpu player = <player>
        if (<cpu> = 1)
            SpawnScriptNow re_battle_cpu_phrase
        else
            re_battle_award player = <player>
        endif
        return
    endif
    re_orig_GuitarEvent_StarSequenceBonus <...>
endscript

// Star Power (inclinar o boton): lanzar la carta de arriba
script star_power_activate
    if ($re_battle_active = 1)
        re_battle_fire player = <player>
        return
    endif
    re_orig_star_power_activate <...>
endscript

script competitive_main_enter
    re_orig_competitive_main_enter <...>
    if ($competitive_rules = battle)
        re_battle_load_pak
    endif
endscript

script competitive_main_exit
    if ($competitive_rules = battle)
        re_battle_end_game
        re_battle_remove_cpu
    endif
    re_orig_competitive_main_exit <...>
endscript

// el modo batalla se puede jugar con un jugador (contra la CPU)
script is_game_rule_playable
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

script update_game_rule_box
    if (<rules> = battle or $competitive_rules = battle)
        title = "MODO BATALLA"
        desc = "La batalla de Guitar Hero III: las frases de Star Power dan ataques que se lanzan inclinando la guitarra. Gana quien deje sin vida al rival. Con un solo jugador, contra la CPU."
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

script game_rules_choose_rule_set
    if (<rules> = battle or <rule_set> = battle)
        Change competitive_rules = battle
    endif
    re_orig_game_rules_choose_rule_set <...>
endscript

// lobby privado con 1 jugador
script band_lobby_check_continue_private_competitive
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

script band_lobby_satisfy_min_players team = 0 game_rule = faceoff
    if ($competitive_rules = battle or <game_rule> = battle)
        return true
    endif
    GetNumPlayersInGame
    if (<num_players> <= 1)
        return true
    endif
    if re_orig_band_lobby_satisfy_min_players <...>
        return true
    endif
    return false
endscript

// con 1 jugador o en batalla: a la lista de canciones sin buscar partida
script band_lobby_continue_vs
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

script band_lobby_start_public_matchmaking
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

script songlist_continue
    if ($competitive_rules = battle or $g_lobby_state = vs)
        Change is_network_game = 0
        Change g_lobby_net_state = local
        Change net_ready_to_start = 1
    endif
    re_orig_songlist_continue <...>
endscript

// arranque de la cancion de batalla sin red
script ui_create_play_song_spawned
    gamemode_gettype
    if (<type> = competitive and $competitive_rules = battle)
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
        Change re_dbg_mark = 301
        re_battle_setup_cpu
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

// las herramientas de 2 jugadores del competitivo no van con la CPU: la batalla lleva las suyas
script competitive_song_started
    if ($competitive_rules = battle)
        Change re_dbg_mark = 501
        SpawnScriptNow re_battle_start_song
        return
    endif
    re_orig_competitive_song_started <...>
endscript
