// HUD de World Tour sobre los datos de WoR: medidor de rock con aguja, bombillas de poder estelar, puntuacion y racha,
// y el multiplicador con sus luces al lado del mastil. WoR sigue llevando la partida; sus medidores quedan ocultos.
// En los modos competitivos, practica y lecciones se deja el HUD de WoR.

int re_wt_hud = 1                // 0 = HUD de WoR

hook setup_band_hud setup_sidebar_rockmeter setup_sidebar_ns_meter vocal_highway_hud_init_combo_meter

script re_wt_hud_check
    if ($re_wt_hud = 0)
        return wt = 0
    endif
    if ($calibrate_lag_enabled = 1)
        return wt = 0
    endif
    if ($cheat_hudfreemode >= 1)
        return wt = 0
    endif
    if ($end_credits = 1)
        return wt = 0
    endif
    gamemode_gettype
    if (<type> = quickplay)
        return wt = 1
    endif
    if (<type> = career)
        return wt = 1
    endif
    return wt = 0
endscript

// ---------------------------------------------------------------- medidor de rock

script setup_band_hud
    re_orig_setup_band_hud <...>
    re_wt_hud_check
    if (<wt> = 0)
        return
    endif
    if NOT ScreenElementExists id = hud_root
        return
    endif
    re_wt_load_fonts
    if ScreenElementExists id = re_wt_meter
        DestroyScreenElement id = re_wt_meter
    endif
    ResolveScreenElementID id = { hud_root child = 0 } param = hud_container
    GetNumPlayersInGame on_screen
    if (<num_players_shown> = 1)
        re_wt_meter_solo parent = <hud_container>
    else
        re_wt_meter_band parent = <hud_container>
    endif
    gamemode_gettype
    if (<type> = quickplay)
        if ScreenElementExists id = hud_star_meter_id
            hud_star_meter_id :SE_SetProps hide
        endif
    endif
endscript

// aguja, luces y color del fondo segun la salud (0..2)
script re_wt_attach_health
    AttachHudWidget {
        input = { object = <object> value = health }
        outputs = [
            { type = descpropertyfloat desc_id = re_wt_meter property = needle_rot_angle value_range = [ 0.0 2.0 ] range = [ -62.0 62.0 ] }
            { type = screenelementconditionalfloat desc_id = re_wt_meter property = red_light_alpha value_range = [ 0.0 0.6666 ] }
            { type = screenelementconditionalfloat desc_id = re_wt_meter property = yellow_light_alpha value_range = [ 0.6667 1.3333 ] }
            { type = screenelementconditionalfloat desc_id = re_wt_meter property = green_light_alpha value_range = [ 1.3334 2.0 ] }
            { type = screenelementconditionalfloat desc_id = re_wt_meter property = hud_meter_red_bg_alpha value_range = [ 0.0 0.6666 ] }
            { type = screenelementconditionalfloat desc_id = re_wt_meter property = hud_meter_yellow_bg_alpha value_range = [ 0.6667 1.3333 ] }
            { type = screenelementconditionalfloat desc_id = re_wt_meter property = hud_meter_green_bg_alpha value_range = [ 1.3334 2.0 ] }
        ]
    }
endscript

script re_wt_meter_solo
    CreateScreenElement {
        type = descinterface desc = "solo_play_rock_meter" id = re_wt_meter parent = <parent>
        pos = (-20.0, 402.0) just = [ left top ] z_priority = 5
    }
    GetFirstPlayer
    GetPlayerInfo <player> hud_id
    re_wt_attach_health object = <hud_id>
    AttachHudWidget {
        input = { object = <hud_id> value = score }
        output = { type = seinttostring desc_id = re_wt_meter property = score_text }
    }
    // el contador de racha solo se ve desde 25 notas seguidas
    AttachHudWidget {
        input = { object = <hud_id> value = note_streak }
        outputs = [
            { type = seinttostring desc_id = re_wt_meter property = streak_number_text }
            { type = screenelementconditionalint desc_id = re_wt_meter property = wt_streak_alpha value_range = [ 25 1000000 ] }
        ]
    }
    re_wt_meter :Obj_SpawnScript re_wt_bulbs params = { solo = 1 size = 0.3 }
endscript

script re_wt_meter_band
    CreateScreenElement {
        type = descinterface desc = "band_meter" id = re_wt_meter parent = <parent>
        pos = (-76.0, 8.0) just = [ left top ] z_priority = 11
    }
    AttachHudWidget {
        input = { value = band1_score }
        output = { type = seinttostring desc_id = re_wt_meter property = score_text }
    }
    // el contador de racha solo se ve desde 25 notas seguidas
    AttachHudWidget {
        input = { value = band1_streak }
        outputs = [
            { type = seinttostring desc_id = re_wt_meter property = streak_number_text }
            { type = screenelementconditionalint desc_id = re_wt_meter property = wt_streak_alpha value_range = [ 25 1000000 ] }
        ]
    }
    AttachHudWidget {
        input = { value = band1_multiplier }
        output = { type = seinttostring desc_id = re_wt_meter property = multiplier_text }
    }
    re_wt_meter :SE_SetProps band_hud_instrument_p1_alpha = 0.0 band_hud_instrument_p2_alpha = 0.0 band_hud_instrument_p3_alpha = 0.0 band_hud_instrument_p4_alpha = 0.0
    re_wt_meter :SE_SetProps band_hud_instrument_glow_p1_alpha = 0.0 band_hud_instrument_glow_p2_alpha = 0.0 band_hud_instrument_glow_p3_alpha = 0.0 band_hud_instrument_glow_p4_alpha = 0.0
    GetNumPlayersInGame on_screen
    GetFirstPlayer on_screen
    lane = 1
    begin
        re_wt_lane player = <player> lane = <lane>
        lane = (<lane> + 1)
        GetNextPlayer player = <player> on_screen
    repeat <num_players_shown>
    re_wt_meter :Obj_SpawnScript re_wt_bulbs params = { solo = 0 size = 1.0 }
endscript

// carril de un jugador en el medidor de banda: se llena con su salud
script re_wt_lane
    if (<lane> > 4)
        return
    endif
    FormatText checksumname = p_dims "band_HUD_p%l_mask_dims" l = <lane>
    FormatText checksumname = p_rgba "band_HUD_p%l_fill_rgba" l = <lane>
    FormatText checksumname = p_tex "band_HUD_instrument_p%l_texture" l = <lane>
    FormatText checksumname = p_alpha "band_HUD_instrument_p%l_alpha" l = <lane>
    GetPlayerInfo <player> hud_id
    GetPlayerInfo <player> part
    icon = wth_band_hud_guitar
    switch <part>
        case bass
            icon = wth_band_hud_bass
        case drum
            icon = wth_band_hud_drums
        case vocals
            icon = wth_band_hud_microphone
    endswitch
    AddParam structure_name = props name = <p_tex> value = <icon>
    AddParam structure_name = props name = <p_alpha> value = 1.0
    re_wt_meter :SE_SetProps <props>
    AttachHudWidget {
        input = { object = <hud_id> value = health }
        outputs = [
            { type = descpropertypair desc_id = re_wt_meter property = <p_dims> value_range = [ 0.0 2.0 ] range = [ (128.0, 0.0) (128.0, 64.0) ] }
            { type = rgbaswap desc_id = re_wt_meter property = <p_rgba> value_range = [ 0.0 0.6667 1.3333 ] colors = [ [ 220 20 10 160 ] [ 240 190 20 160 ] [ 40 220 30 160 ] ] }
        ]
    }
endscript

// salud de la banda: la media de sus musicos (WoR la lleva por musico)
script re_wt_band_needle
    h = (<h> / <n>)
    SE_SetProps needle_rot_angle = ((<h> * 62.0) - 62.0)
    r = 0.0
    y = 0.0
    g = 0.0
    if (<h> < 0.6667)
        r = 1.0
    else
        if (<h> < 1.3334)
            y = 1.0
        else
            g = 1.0
        endif
    endif
    SE_SetProps red_light_alpha = <r> yellow_light_alpha = <y> green_light_alpha = <g>
    SE_SetProps hud_meter_red_bg_alpha = <r> hud_meter_yellow_bg_alpha = <y> hud_meter_green_bg_alpha = <g>
endscript

// bombillas de poder estelar: seis, se llenan una tras otra; azules cuando ya se puede activar. En banda, la media.
script re_wt_bulbs solo = 1 size = 1.0
    old = -1
    old_on = -1
    begin
        total = 0.0
        health = 0.0
        n = 0
        on = 0
        if (<solo> = 1)
            GetFirstPlayer
            GetPlayerInfo <player> star_power_amount
            GetPlayerInfo <player> star_power_used
            total = <star_power_amount>
            n = 1
            on = <star_power_used>
        else
            GetNumPlayersInGame on_screen
            if (<num_players_shown> > 0)
                GetFirstPlayer on_screen
                begin
                    GetPlayerInfo <player> star_power_amount
                    GetPlayerInfo <player> star_power_used
                    GetPlayerInfo <player> current_health
                    health = (<health> + <current_health>)
                    total = (<total> + <star_power_amount>)
                    n = (<n> + 1)
                    if (<star_power_used> = 1)
                        on = 1
                    endif
                    GetNextPlayer player = <player> on_screen
                repeat <num_players_shown>
            endif
        endif
        if (<n> > 0)
            if (<solo> = 0)
                re_wt_band_needle h = <health> n = <n>
            endif
            pct = (<total> / <n>)
            q = <pct>
            CastToInteger q
            if ((<q> >= 50) or (<on> = 1))
                on = 1
            endif
            if NOT (<q> = <old>)
                re_wt_bulbs_draw pct = <pct> size = <size>
                old = <q>
            endif
            if NOT (<on> = <old_on>)
                tex = wth_hud_rock_tube_glow_full
                if (<on> = 1)
                    tex = wth_hud_rock_tube_glow_full_b
                endif
                SE_SetProps glow0_texture = <tex> glow1_texture = <tex> glow2_texture = <tex> glow3_texture = <tex> glow4_texture = <tex> glow5_texture = <tex>
                old_on = <on>
            endif
        endif
        Wait 2 gameframes
    repeat
endscript

script re_wt_bulbs_draw
    i = 0
    begin
        f = ((<pct> - (<i> * 16.6667)) / 16.6667)
        if (<f> > 1.0)
            f = 1.0
        endif
        if (<f> < 0.0)
            f = 0.0
        endif
        sx = <size>
        if (<f> = 0.0)
            sx = 0.0
        endif
        sc = (((1.0, 0.0) * <sx>) + ((0.0, 1.0) * (<size> * <f>)))
        switch <i>
            case 0
                SE_SetProps glow0_scale = <sc>
            case 1
                SE_SetProps glow1_scale = <sc>
            case 2
                SE_SetProps glow2_scale = <sc>
            case 3
                SE_SetProps glow3_scale = <sc>
            case 4
                SE_SetProps glow4_scale = <sc>
            case 5
                SE_SetProps glow5_scale = <sc>
        endswitch
        i = (<i> + 1)
    repeat 6
endscript

// ---------------------------------------------------------------- al lado del mastil

script setup_sidebar_rockmeter player = 1
    re_orig_setup_sidebar_rockmeter <...>
    re_wt_hud_check
    if (<wt> = 0)
        return
    endif
    FormatText checksumname = left_rock_id "sidebar_left_rock_meterp%p" p = <player> addtostringlookup = true
    if ScreenElementExists id = <left_rock_id>
        <left_rock_id> :SE_SetProps hide
    endif
    FormatText checksumname = right_sp_id "sidebar_right_sp_meterp%p" p = <player> addtostringlookup = true
    if ScreenElementExists id = <right_sp_id>
        <right_sp_id> :SE_SetProps hide
    endif
endscript

script setup_sidebar_ns_meter
    re_orig_setup_sidebar_ns_meter <...>
    re_wt_hud_check
    if (<wt> = 0)
        return
    endif
    FormatText checksumname = ns_id "sidebar_right_ns_meterp%p" p = <player> addtostringlookup = true
    FormatText checksumname = cont "sidebar_container_rightp%p" p = <player>
    FormatText checksumname = mult_id "re_wt_mult_p%p" p = <player>
    if ScreenElementExists id = <ns_id>
        <ns_id> :SE_SetProps hide
    endif
    if ScreenElementExists id = <mult_id>
        DestroyScreenElement id = <mult_id>
    endif
    // al lado del borde derecho, donde WoR pone el suyo (highway_pos_table: cambia con el numero de mastiles)
    idx = (<player> - 1)
    table = ($highway_pos_table [ <idx> ])
    sc = ((<table>.ns_meter_scale) / 0.45)
    pos = ((<table>.ns_meter_pos) + ((-36.0, 46.0) * <sc>))
    GetNumPlayersInGame on_screen
    if (<num_players_shown> > 1)
        pos = (<pos> + (13.0, 7.0))
    endif
    CreateScreenElement {
        type = descinterface desc = "player_mult_1g" id = <mult_id> parent = <cont> dims = (100.0, 100.0)
        pos = <pos> just = [ center center ] pos_anchor = [ center center ] scale = <sc> rot_angle = 25 z_priority = 4
    }
    <mult_id> :Obj_SpawnScript re_wt_mult params = { player = <player> }
endscript

// el medidor del vocalista va arriba a la izquierda, justo donde WT pone el de la banda: se corre a su derecha
script vocal_highway_hud_init_combo_meter
    re_orig_vocal_highway_hud_init_combo_meter <...>
    re_wt_hud_check
    if (<wt> = 0)
        return
    endif
    GetNumPlayersInGame on_screen
    if (<num_players_shown> = 1)
        return
    endif
    FormatText checksumname = m "vocal_combo_meter_p%p" p = <player>
    if ScreenElementExists id = <m>
        <m> :GetTags
        x = (<start_x_pos> + 175)
        <m> :SetTags start_x_pos = <x> dest_x_pos = <x>
        <m> :SE_SetProps pos = ((1.0, 0.0) * <x>)
    endif
endscript

// multiplicador y luces: cada luz son dos notas, cada diez notas sube el multiplicador
script re_wt_mult
    SE_SetProps note_streak_text = w"" nixie_texture = wth_band_hud_score_1a
    old = -1
    old_sp = -1
    old_m = -1
    begin
        GetPlayerInfo <player> current_run
        GetPlayerInfo <player> star_power_used
        GetPlayerInfo <player> multiplier
        if NOT (<multiplier> = <old_m>)
            re_wt_mult_number m = <multiplier>
            old_m = <multiplier>
        endif
        changed = 0
        if NOT (<current_run> = <old>)
            changed = 1
        endif
        if NOT (<star_power_used> = <old_sp>)
            changed = 1
        endif
        if (<changed> = 1)
            re_wt_mult_lights run = <current_run> sp = <star_power_used>
            old = <current_run>
            old_sp = <star_power_used>
        endif
        Wait 1 gameframe
    repeat
endscript

script re_wt_mult_number
    tex = wth_band_hud_score_1a
    txt = w""
    switch <m>
        case 0
            tex = wth_band_hud_score_1a
        case 1
            tex = wth_band_hud_score_1a
        case 2
            tex = wth_band_hud_score_2a
        case 3
            tex = wth_band_hud_score_3a
        case 4
            tex = wth_band_hud_score_4a
        case 6
            tex = wth_band_hud_score_6b
        case 8
            tex = wth_band_hud_score_8b
        default
            FormatText textname = txt w"x%m" m = <m>
    endswitch
    SE_SetProps nixie_texture = <tex> note_streak_text = <txt>
endscript

script re_wt_mult_lights
    t0 = wth_hud_score_light_0
    t1 = wth_hud_score_light_1
    t2 = wth_hud_score_light_2
    if (<run> >= 30)
        t0 = wth_hud_score_light_0_purple
        t1 = wth_hud_score_light_1_purple
        t2 = wth_hud_score_light_2_purple
    else
        if (<run> >= 20)
            t0 = wth_hud_score_light_0_green
            t1 = wth_hud_score_light_1_green
            t2 = wth_hud_score_light_2_green
        endif
    endif
    if (<sp> = 1)
        t0 = wth_hud_score_light_0_blue
        t1 = wth_hud_score_light_1_blue
        t2 = wth_hud_score_light_2_blue
    endif
    r = <run>
    if (<r> >= 30)
        r = 10
    else
        if (<r> >= 20)
            r = (<r> - 20)
        else
            if (<r> >= 10)
                r = (<r> - 10)
            endif
        endif
    endif
    i = 0
    begin
        t = <t0>
        if (<r> = 1)
            t = <t1>
        endif
        if (<r> > 1)
            t = <t2>
        endif
        switch <i>
            case 0
                SE_SetProps light0_texture = <t>
            case 1
                SE_SetProps light1_texture = <t>
            case 2
                SE_SetProps light2_texture = <t>
            case 3
                SE_SetProps light3_texture = <t>
            case 4
                SE_SetProps light4_texture = <t>
        endswitch
        r = (<r> - 2)
        i = (<i> + 1)
    repeat 5
endscript
