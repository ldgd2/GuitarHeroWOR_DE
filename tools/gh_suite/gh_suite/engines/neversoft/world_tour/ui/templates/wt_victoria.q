// Animacion al ganar la cancion (YOU ROCK) con la plantilla del juego (qb/uidesc_wt_you_rock, pieza "victoria").
// WoR la pide con Create_MushroomCloudHand text = <texto del ganador>; aqui se hace la del juego, la que diga
// [victoria] estilo de su ficha:
//   manos  World Tour   las dos manos se juntan con rayos (Create_HandsOfGod / Anim_HandsOfGod)
//   alas   Smash Hits   alas con el texto, giro y destello (Create_YouRock / Anim_YouRock)
//   brazo  Metallica    el brazo rompe las cuerdas y sale el texto (Create_you_rock / Anim_you_rock)
// Los rayos y destellos son los de WoR (HandofGod_FX_01, HandofGod_ElectricCenter_Flare_02). Se quita cuando WoR
// limpia sus textos de fin de cancion (destroy_all_exploding_text: al salir, reintentar o pasar a resultados).

int re_wt_victoria = 1           // 0 = la de WoR

hook Create_MushroomCloudHand destroy_all_exploding_text

script Create_MushroomCloudHand text = qs(0x6f6d143d)
    if ($re_wt_victoria = 0)
        re_orig_Create_MushroomCloudHand <...>
        return
    endif
    re_wt_load_fonts
    re_wt_victoria_quita
    re_wt_victoria_@victoria.estilo@ text = <text>
endscript

script destroy_all_exploding_text
    re_orig_destroy_all_exploding_text <...>
    re_wt_victoria_quita
endscript

script re_wt_victoria_quita
    KillSpawnedScript name = re_wt_anim_manos
    KillSpawnedScript name = re_wt_brillo
    KillSpawnedScript name = re_wt_anim_alas
    KillSpawnedScript name = re_wt_alas_giro
    KillSpawnedScript name = re_wt_alas_rayos
    KillSpawnedScript name = re_wt_alas_temblor
    KillSpawnedScript name = re_wt_alas_destello
    KillSpawnedScript name = re_wt_anim_brazo
    KillSpawnedScript name = re_wt_borde_naranja
    if ScriptExists re_wt_anim_pancartas
        KillSpawnedScript name = re_wt_anim_pancartas
    endif
    if ScreenElementExists id = re_wt_yourock
        DestroyScreenElement id = re_wt_yourock
    endif
endscript

// uno de la lista, al azar
script re_wt_azar lista = [ 0 ]
    GetArraySize <lista>
    GetRandomValue name = i a = 0 b = (<array_size> - 1) integer
    return azar = (<lista> [ <i> ])
endscript

// ---------------------------------------------------------------- manos (World Tour)

script re_wt_victoria_manos text = qs(0x6f6d143d)
    re_orig_destroy_all_exploding_text
    SpawnScriptNow create_exploding_text params = { text = <text> }
    CreateScreenElement {
        parent = root_window
        id = re_wt_yourock
        type = descinterface
        desc = "wt_you_rock"
        z_priority = 0
    }
    re_wt_yourock :obj_spawnscriptnow re_wt_anim_manos
    re_wt_yourock :obj_spawnscriptnow re_wt_brillo
endscript

script re_wt_anim_manos
    SetScriptCannotPause
    re_wt_yourock :se_setprops {
        hand_of_god_1_pos = (630.0, -550.0) hand_of_god_1_rot_angle = 40 hand_of_god_1_alpha = 0
        hand_of_god_2_pos = (-685.0, 373.0) hand_of_god_2_rot_angle = 40 hand_of_god_2_alpha = 0 time = 0
    }
    Wait 1.2 seconds
    re_wt_yourock :se_setprops {
        hand_of_god_1_rot_angle = 0 hand_of_god_1_alpha = 1 hand_of_god_2_rot_angle = 0 hand_of_god_2_alpha = 1
        time = 0.2 motion = ease_in
    }
    re_wt_yourock :se_waitprops
    SpawnScriptNow HandofGod_FX_01
    re_wt_yourock :se_setprops hand_of_god_1_rot_angle = 5 hand_of_god_2_rot_angle = 5 time = 0.1 motion = ease_out
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops hand_of_god_1_rot_angle = 0 hand_of_god_2_rot_angle = 0 time = 0.2 motion = ease_in
    re_wt_yourock :se_waitprops
    Wait 0.7 seconds
    SpawnScriptNow HandofGod_FX_02
    begin
        re_wt_azar lista = [ 2 -2 4 -4 0 ]
        a = <azar>
        re_wt_azar lista = [ 2 -1 4 -4 0 ]
        b = <azar>
        re_wt_azar lista = [ ease_in ease_out ]
        re_wt_yourock :se_setprops hand_of_god_1_rot_angle = <a> hand_of_god_2_rot_angle = <b> time = 0.1 motion = <azar>
        re_wt_yourock :se_waitprops
    repeat 12
    re_wt_yourock :se_setprops {
        hand_of_god_1_rot_angle = 360 hand_of_god_2_rot_angle = 360 hand_of_god_1_alpha = 0 hand_of_god_2_alpha = 0
        time = 1.5 motion = ease_out
    }
    re_wt_yourock :se_waitprops
    DestroyScreenElement id = re_wt_yourock
    re_orig_destroy_all_exploding_text
endscript

// el brillo que gira en la mano de arriba (rotate_highlight_sparkle_glow)
script re_wt_brillo
    SetScriptCannotPause
    Wait 1.25 seconds
    if NOT re_wt_yourock :desc_resolvealias name = alias_highlight_sparkle_glow param = brillo
        return
    endif
    rot1 = 360
    rot2 = 180
    a1 = 0.6
    a2 = 0.4
    begin
        <brillo> :se_setprops {
            highlight_glow_rot_angle = <rot1> highlight_glow_alpha = <a1>
            highlight_sparkle_rot_angle = <rot2> highlight_sparkle_alpha = <a2> time = 3
        }
        rot1 = (<rot1> + 360)
        rot2 = (<rot2> + 180)
        if (<a1> = 0)
            a1 = 0.6
            a2 = 0.4
        else
            a1 = 0
            a2 = 0
        endif
        Wait 3 seconds
    repeat
endscript

// ---------------------------------------------------------------- alas (Smash Hits)

script re_wt_victoria_alas text = qs(0x6f6d143d)
    CreateScreenElement {
        parent = root_window
        id = re_wt_yourock
        type = descinterface
        desc = "wt_you_rock"
        pos = (640.0, 360.0)
        just = [ center center ]
        z_priority = 475
    }
    re_wt_yourock :obj_spawnscriptnow re_wt_anim_alas params = { text = <text> }
endscript

// color entre p1 y p2 (f de 0 a 100)
script re_wt_mezcla p1 = [ 0 0 0 0 ] p2 = [ 0 0 0 0 ] f = 0
    c = [ 0 0 0 0 ]
    i = 0
    begin
        v = (((((<p2> [ <i> ]) - (<p1> [ <i> ])) * <f>) / 100) + (<p1> [ <i> ]))
        SetArrayElement arrayName = c index = <i> newValue = <v>
        i = (<i> + 1)
    repeat 4
    return color = <c>
endscript

// un paso de la animacion de Smash Hits: tamano de las alas (sobre 300), alfa, destello (0-100) y fotogramas a 12/s
script re_wt_alas_paso escala = 0.0 alfa = 0.0 motion = ease_in blast = 0 frames = 0
    re_wt_mezcla p1 = [ 255 255 255 255 ] p2 = [ 210 235 255 255 ] f = <blast>
    alas = <color>
    re_wt_mezcla p1 = [ 203 151 51 255 ] p2 = [ 210 235 255 255 ] f = <blast>
    t = (<frames> / 12.0)
    re_wt_yourock :se_setprops {
        Wings_YouRock_scale = (<escala> / 300.0)
        Wings_YouRock_alpha = <alfa>
        BlastedWings_alpha = (<blast> / 100.0)
        YouRock_rgba = <color>
        Wings_YouRock_rgba = <alas>
        motion = <motion>
        time = <t>
    }
    Wait <t> seconds
endscript

script re_wt_anim_alas text = qs(0x6f6d143d)
    SetScriptCannotPause
    re_wt_yourock :se_setprops Wings_YouRock_scale = 0 Wings_YouRock_alpha = 0 yourock_text = <text>
    re_wt_yourock :se_getprops
    if GotParam YouRock_dims
        if (((<YouRock_dims> [ 0 ]) * (<YouRock_scale> [ 0 ])) > 940)
            re_wt_yourock :se_setprops YouRock_scale = ((940.0 / (<YouRock_dims> [ 0 ])) * (1.0, 1.0)) YouRock_line_scale = 0.8
        elseif ((<YouRock_dims> [ 1 ]) > 250)
            re_wt_yourock :se_setprops YouRock_scale = (0.8, 0.8) YouRock_line_scale = 0.8
        endif
    endif
    re_wt_azar lista = [ 1440 -1440 ]
    re_wt_yourock :obj_spawnscriptnow re_wt_alas_giro params = { angle_start = <azar> angle_end = 0 motion = ease_out time = 0.6666 }
    re_wt_alas_paso escala = 69.3 alfa = 0.0 motion = ease_in blast = 0 frames = 0
    re_wt_alas_paso escala = 413.0 alfa = 0.8 motion = ease_out blast = 0 frames = 8
    re_wt_alas_paso escala = 420.0 alfa = 1.0 motion = ease_out blast = 0 frames = 1
    re_wt_yourock :obj_spawnscriptnow re_wt_alas_rayos
    re_wt_alas_paso escala = 374.1 alfa = 1.0 motion = ease_in blast = 0 frames = 3
    re_wt_alas_paso escala = 384.1 alfa = 1.0 motion = ease_in blast = 0 frames = 3
    re_wt_alas_paso escala = 364.1 alfa = 1.0 motion = ease_out blast = 0 frames = 4
    re_wt_alas_paso escala = 375.1 alfa = 1.0 motion = ease_in blast = 0 frames = 4
    re_wt_alas_paso escala = 358.1 alfa = 1.0 motion = ease_out blast = 12 frames = 5
    re_wt_alas_paso escala = 388.1 alfa = 1.0 motion = ease_in blast = 24 frames = 5
    re_wt_alas_paso escala = 345.1 alfa = 1.0 motion = ease_in blast = 64 frames = 5
    re_wt_yourock :obj_spawnscriptnow re_wt_alas_destello
    re_wt_alas_paso escala = 700.0 alfa = 0.8 motion = ease_in blast = 100 frames = 2
    re_wt_alas_paso escala = 74.6 alfa = 0.0 motion = ease_out blast = 100 frames = 7
    Wait 0.5 seconds
    DestroyScreenElement id = re_wt_yourock
endscript

script re_wt_alas_giro angle_start = 0 angle_end = 0 motion = ease_in time = 0.5
    SetScriptCannotPause
    re_wt_yourock :se_setprops rot_angle = <angle_start>
    Wait 1 gameframe
    re_wt_yourock :se_setprops rot_angle = <angle_end> motion = <motion> time = <time>
endscript

script re_wt_alas_rayos
    SetScriptCannotPause
    if ($game_mode = tutorial)
        return
    endif
    if ($game_mode = training)
        return
    endif
    re_wt_yourock :obj_spawnscriptnow re_wt_alas_temblor
    HandofGod_FX_01
endscript

script re_wt_alas_temblor
    SetScriptCannotPause
    Wait 0.35 seconds
    begin
        GetRandomValue name = x a = -12.0 b = 12.0
        GetRandomValue name = y a = -12.0 b = 12.0
        GetRandomValue name = r a = -2.0 b = 2.0
        re_wt_yourock :se_setprops rot_angle = <r> pos = ((640.0, 380.0) + ((1.0, 0.0) * <x>) + ((0.0, 1.0) * <y>))
        Wait 2 gameframe
    repeat
endscript

script re_wt_alas_destello
    SetScriptCannotPause
    SpawnScriptNow HandofGod_ElectricCenter_Flare_02
    KillSpawnedScript name = re_wt_alas_temblor
    re_wt_yourock :se_setprops pos = (640.0, 360.0)
    Wait 0.3 seconds
    re_wt_azar lista = [ 270 -270 ]
    re_wt_alas_giro angle_start = 0 angle_end = <azar> motion = ease_in time = 0.5
endscript

// ---------------------------------------------------------------- brazo (Metallica)

script re_wt_victoria_brazo text = qs(0x6f6d143d)
    CreateScreenElement {
        parent = root_window
        id = re_wt_yourock
        type = descinterface
        desc = "wt_you_rock"
        z_priority = 0
    }
    re_wt_yourock :obj_spawnscriptnow re_wt_anim_brazo params = { text = <text> }
endscript

// el brazo tiembla de lado: <veces> golpes de los <valores> (pixeles) al azar
script re_wt_brazo_tiembla org = (0.0, 0.0) valores = [ 0 ] t = 0.02 veces = 1
    begin
        re_wt_azar lista = <valores>
        x = <azar>
        re_wt_azar lista = [ ease_in ease_out ]
        re_wt_yourock :se_setprops arm_pos = (<org> + ((1.0, 0.0) * <x>)) time = <t> motion = <azar>
        re_wt_yourock :se_waitprops
    repeat <veces>
endscript

script re_wt_borde_naranja
    SetScriptCannotPause
    begin
        re_wt_azar lista = [ 0 1 2 ]
        if (<azar> = 0)
            re_wt_yourock :se_setprops orange_border_alpha = 1 orange_border_blur_alpha = 0
        elseif (<azar> = 1)
            re_wt_yourock :se_setprops orange_border_alpha = 0.5 orange_border_blur_alpha = 1
        else
            re_wt_yourock :se_setprops orange_border_alpha = 0 orange_border_blur_alpha = 1
        endif
        re_wt_azar lista = [ 0.02 0.01 0.03 ]
        Wait <azar> seconds
    repeat
endscript

script re_wt_anim_brazo text = qs(0x6f6d143d)
    SetScriptCannotPause
    re_wt_yourock :se_getprops arm_pos
    org = <arm_pos>
    re_wt_yourock :se_getprops text_pos
    org_text = <text_pos>
    re_wt_yourock :se_setprops orange_borders_scale = (4.3, 4.4)
    re_wt_yourock :se_setprops arm_pos = (<org> + (0.0, 500.0))
    Wait 0.083 seconds
    re_wt_yourock :se_setprops orange_borders_scale = (1.3, 1.4) time = 0.1 motion = ease_in
    re_wt_yourock :se_setprops arm_pos = (<org> - (0.0, 120.0)) arm_rot_angle = 85 time = 0.1 motion = ease_in
    re_wt_yourock :se_setprops arm_scale = (2.0, 2.0) time = 0.1 motion = smooth
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops arm_pos = (<org> - (0.0, 100.0)) time = 0.3 motion = ease_in
    re_wt_yourock :se_setprops arm_scale = (1.6, 1.6) time = 0.1 motion = smooth
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops orange_borders_scale = (1.4, 1.5) time = 0.1 motion = ease_in
    re_wt_yourock :se_setprops arm_pos = <org> time = 0.2 motion = smooth
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops black_solid_alpha = 0.5
    re_wt_yourock :obj_spawnscriptnow re_wt_borde_naranja
    re_wt_brazo_tiembla org = <org> valores = [ 10 -5 10 -45 0 ] t = 0.02 veces = 5
    re_wt_yourock :se_setprops arm_rot_angle = 85 time = 0.03
    re_wt_brazo_tiembla org = <org> valores = [ 5 -15 20 -32 0 ] t = 0.01 veces = 5
    re_wt_yourock :se_setprops arm_rot_angle = 90 time = 0.03
    re_wt_brazo_tiembla org = <org> valores = [ 5 -30 2 -20 0 ] t = 0.02 veces = 5
    re_wt_brazo_tiembla org = <org> valores = [ 10 -5 2 -10 0 ] t = 0.01 veces = 5
    re_wt_brazo_tiembla org = <org> valores = [ 10 -30 20 -20 0 ] t = 0.02 veces = 2
    // se rompe la cuerda de la izquierda
    re_wt_yourock :se_setprops arm_pos = (<org> + (50.0, 0.0)) arm_rot_angle = 110
    re_wt_yourock :se_setprops left_rope_pos = (180.0, 250.0)
    re_wt_yourock :se_setprops broken_left_rope_alpha = 1
    re_wt_yourock :se_setprops left_rope_pos = (500.0, 500.0)
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops arm_pos = (<org> + (250.0, -50.0)) time = 0.02 motion = smooth
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops arm_pos = (<org> + (200.0, -50.0)) arm_rot_angle = 90 time = 0.1 motion = ease_in
    Wait 0.3 seconds
    re_wt_brazo_tiembla org = <org> valores = [ 10 -30 32 -20 0 ] t = 0.01 veces = 1
    re_wt_brazo_tiembla org = <org> valores = [ 5 -5 5 -5 0 ] t = 0.01 veces = 2
    // y la de la derecha
    re_wt_yourock :se_setprops arm_pos = (<org> - (10.0, 50.0)) arm_rot_angle = 80
    re_wt_yourock :se_setprops right_rope_pos = (500.0, 500.0)
    re_wt_yourock :se_setprops broken_right_rope_alpha = 1
    re_wt_yourock :se_setprops arm_pos = (<org> - (310.0, 50.0)) time = 0.02 motion = smooth
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops arm_pos = (<org> - (300.0, 50.0)) time = 0.1 motion = ease_in
    re_wt_yourock :se_waitprops
    Wait 0.1 seconds
    re_wt_yourock :se_setprops arm_scale = (1.2, 1.2) time = 0.1 motion = smooth
    re_wt_yourock :se_setprops arm_pos = (<org> + (-300.0, 175.0)) time = 0.1 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops arm_rot_angle = 110 time = 0.03 motion = ease_in
    re_wt_yourock :se_setprops arm_pos = (<org> + (-300.0, 450.0)) time = 0.05 motion = smooth
    re_wt_yourock :se_waitprops
    Wait 0.1 seconds
    re_wt_yourock :se_setprops arm_pos = (<org> + (-300.0, 390.0)) time = 0.1 motion = smooth
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops arm_scale = (1.95, 1.95) time = 0.1 motion = linear
    re_wt_yourock :se_setprops you_rock_texture_alpha = 0.5 time = 0.1
    re_wt_yourock :se_setprops arm_pos = (<org> + (80.0, -60.0)) time = 0.01 motion = ease_in
    re_wt_yourock :se_waitprops
    // sale el texto y el brazo se va
    re_wt_yourock :se_setprops text_alpha = 1 text_text = <text>
    re_wt_yourock :se_setprops orange_borders_scale = (4.3, 4.4) time = 0.1 motion = linear
    re_wt_yourock :se_setprops arm_pos = (<org> + (200.0, 900.0)) time = 0.35 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops black_solid_alpha = 0
    begin
        re_wt_azar lista = [ 0.02 0.01 0.03 0.04 ]
        t = <azar>
        re_wt_azar lista = [ -2.0 3.0 1.5 -1.0 0.0 ]
        y = <azar>
        re_wt_azar lista = [ ease_in ease_out ]
        re_wt_yourock :se_setprops text_pos = (<org_text> + ((1.0, 0.0) * <y>)) time = <t> motion = <azar>
        re_wt_yourock :se_waitprops
        re_wt_yourock :se_setprops text_pos = (<org_text> + ((1.0, 1.0) * <y>)) time = <t> motion = <azar>
        re_wt_yourock :se_waitprops
        re_wt_yourock :se_setprops text_pos = (<org_text> + ((-2.0, -1.0) * <y>)) time = <t> motion = <azar>
        re_wt_yourock :se_waitprops
    repeat 35
    KillSpawnedScript name = re_wt_borde_naranja
    re_wt_yourock :se_setprops text_alpha = 0 orange_border_alpha = 0 orange_border_blur_alpha = 0 you_rock_texture_alpha = 0 time = 0.2
    re_wt_yourock :se_waitprops
    DestroyScreenElement id = re_wt_yourock
endscript
