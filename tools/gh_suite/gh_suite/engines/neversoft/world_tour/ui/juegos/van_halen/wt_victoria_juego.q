// pancartas: animacion al ganar la cancion, traducida tal cual de Anim_you_rock de Guitar Hero: Van Halen.
// La llama wt_victoria.q con [victoria] estilo = "pancartas".

script re_wt_victoria_pancartas text = qs(0x6f6d143d)
    CreateScreenElement {
        parent = root_window
        id = re_wt_yourock
        type = descinterface
        desc = "wt_you_rock"
        z_priority = 0
    }
    re_wt_yourock :obj_spawnscriptnow re_wt_anim_pancartas params = { text = <text> }
endscript

script re_wt_anim_pancartas text = qs(0x6f6d143d)
    SetScriptCannotPause
    re_wt_yourock :se_setprops background_01_scale = (0.01, 0.4)
    re_wt_yourock :se_setprops background_02_scale = (0.01, 0.42)
    re_wt_yourock :se_setprops background_04_scale = (0.01, 0.6)
    re_wt_yourock :se_setprops background_05_scale = (0.01, 0.42)
    re_wt_yourock :se_setprops background_06_scale = (0.01, 0.8)
    re_wt_yourock :se_setprops YR_bg_top_scale = (0.4, 0.01)
    re_wt_yourock :se_setprops YR_bg_bot_scale = (0.5, 0.01)
    re_wt_yourock :se_setprops YR_bg_bot_02_scale = (0.25, 0.01)
    re_wt_yourock :se_setprops YR_white_stripe_01_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_03_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_04_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_07_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_01_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_03_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_02_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_02B_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_01B_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_01B_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_01C_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_01D_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_05_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_09_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_10_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_06_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_02_alpha = 0
    re_wt_yourock :se_setprops YR_black_stripe_04_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_B01_alpha = 0
    re_wt_yourock :se_setprops YR_white_stripe_B02_alpha = 0
    re_wt_yourock :se_setprops YR_bg_top_alpha = 0
    re_wt_yourock :se_setprops YR_bg_bot_alpha = 0
    re_wt_yourock :se_setprops YR_bg_bot_02_alpha = 0
    re_wt_yourock :se_setprops title_alpha = 0
    re_wt_yourock :se_setprops text_alpha = 0
    Wait 0.8 seconds
    re_wt_yourock :se_setprops you_rock_master_alpha = 1
    re_wt_yourock :se_setprops background_01_alpha = 1
    re_wt_yourock :se_setprops background_01_scale = (3.0, 0.3) time = 0.03 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_B01_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_white_stripe_04_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_white_stripe_10_alpha = 1
    re_wt_yourock :se_setprops YR_white_stripe_10_scale = (0.12, 2.69) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_black_stripe_03_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_white_stripe_01_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops background_02_alpha = 1
    re_wt_yourock :se_setprops background_02_scale = (3.0, 0.42) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_B02_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_black_stripe_01D_alpha = 1
    re_wt_yourock :se_setprops YR_black_stripe_01D_scale = (0.095, 0.8) time = 0.02
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_03_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops background_04_alpha = 1
    re_wt_yourock :se_setprops background_04_scale = (3.0, 0.6) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_black_stripe_02_alpha = 1
    re_wt_yourock :se_setprops YR_black_stripe_02_scale = (0.05, 1.5) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_05_alpha = 1
    re_wt_yourock :se_setprops YR_white_stripe_05_scale = (0.045, 4.0) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_02_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops background_05_alpha = 1
    re_wt_yourock :se_setprops background_05_scale = (3.0, 0.42) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_02B_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_black_stripe_01_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_bg_bot_alpha = 1
    re_wt_yourock :se_setprops YR_bg_bot_scale = (0.5, 1.4) time = 0.02 motion = ease_in
    re_wt_yourock :se_setprops YR_bg_bot_02_alpha = 1
    re_wt_yourock :se_setprops YR_bg_bot_02_scale = (0.25, 1.5) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_black_stripe_06_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops background_06_alpha = 1
    re_wt_yourock :se_setprops background_06_scale = (3.0, 0.8) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_09_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_bg_top_alpha = 1
    re_wt_yourock :se_setprops YR_bg_top_scale = (0.4, 1.3) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_black_stripe_04_alpha = 1 time = 0.02
    re_wt_yourock :se_setprops YR_black_stripe_04_scale = (0.4, 1.3) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops YR_white_stripe_01B_alpha = 1 time = 0.02
    Wait 0.5 seconds
    re_wt_yourock :se_setprops background_03_alpha = 0 time = 0.1
    Wait 0.03 seconds
    re_wt_yourock :se_setprops background_05_alpha = 0 time = 0.1
    Wait 0.03 seconds
    re_wt_yourock :se_setprops YR_white_stripe_10_scale = (0.12, 0.69) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    Wait 0.03 seconds
    re_wt_yourock :se_setprops background_04_alpha = 0 time = 0.1
    Wait 0.03 seconds
    re_wt_yourock :se_setprops YR_white_stripe_05_scale = (0.045, 1.0) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    Wait 0.03 seconds
    re_wt_yourock :se_setprops background_06_alpha = 0 time = 0.1
    Wait 0.01 seconds
    re_wt_yourock :se_setprops YR_black_stripe_04_alpha = 0 time = 0.1
    Wait 0.03 seconds
    re_wt_yourock :se_setprops background_02_alpha = 0 time = 0.1
    Wait 0.03 seconds
    re_wt_yourock :se_setprops YR_black_stripe_01c_scale = (0.17, 0.9) time = 0.02 motion = ease_in
    re_wt_yourock :se_waitprops
    Wait 0.03 seconds
    re_wt_yourock :se_setprops text_scale = (1.0, 1.2)
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops text_text = <text>
    re_wt_yourock :se_setprops text_alpha = 1 time = 0.2
    Wait 0.02 seconds
    re_wt_yourock :se_setprops background_01_alpha = 0 time = 0.1
    Wait 0.03 seconds
    re_wt_yourock :se_setprops text_scale = (0.2, 0.5)
    re_wt_yourock :se_waitprops
    re_wt_yourock :se_setprops text_text = <text>
    re_wt_yourock :se_setprops text_alpha = 1 time = 0.02
    Wait 0.02 seconds
    re_wt_yourock :se_setprops text_scale = (4.5, 6.2) time = 0.03
    re_wt_yourock :se_waitprops
    Wait 1 gameframe
    re_wt_yourock :se_setprops text_scale = (1.0, 1.2) time = 0.02
    re_wt_yourock :se_waitprops
    Wait 1 gameframe
    re_wt_yourock :se_setprops text_scale = (2.3, 2.6) time = 0.02
    re_wt_yourock :se_waitprops
    Wait 1 gameframe
    re_wt_yourock :se_setprops text_scale = (1.5, 1.8) time = 0.02
    re_wt_yourock :se_waitprops
    Wait 2.0 seconds
    re_wt_yourock :se_setprops text_alpha = 0 time = 0.2
    re_wt_yourock :se_setprops YR_white_stripe_01_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_03_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_04_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_01_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_03_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_02_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_02B_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_01B_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_01B_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_01C_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_01D_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_05_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_09_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_10_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_06_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_02_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_black_stripe_04_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_B01_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_white_stripe_B02_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_bg_top_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_bg_bot_alpha = 0 time = 0.15
    re_wt_yourock :se_setprops YR_bg_bot_02_alpha = 0 time = 0.15
    Wait 0.25 seconds
    DestroyScreenElement id = re_wt_yourock
endscript
