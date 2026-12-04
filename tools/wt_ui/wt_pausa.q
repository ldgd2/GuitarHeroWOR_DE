// Entrada de la pausa de World Tour. La plantilla es pausa() de descs.py; la crea wt_dialog.q.

// el puno entra desde abajo y rebota, y luego su borde late (ui_pausemenu_animate_in de WT)
script re_wt_pause_move off = (0.0, 0.0) t = 0.0 motion = linear
    SE_SetProps {
        wt_fist_pos = ((365.0, 0.0) + <off>)
        wt_glow_pos = ((365.0, 0.0) + <off>)
        wt_banner_pos = ((429.0, 219.0) + <off>)
        wt_title_pos = ((418.0, -163.0) + <off>)
        wt_barrel_pos = ((323.0, -155.0) + <off>)
        time = <t>
        motion = <motion>
    }
    SE_WaitProps
endscript

script re_wt_pause_anim
    re_wt_pause_move off = (100.0, 800.0)
    re_wt_pause_move t = 0.2 motion = ease_in
    re_wt_pause_move off = (20.0, 40.0) t = 0.15 motion = ease_out
    re_wt_pause_move t = 0.15 motion = ease_in
    begin
        SE_SetProps wt_glow_alpha = 0.4 time = 0.45 motion = ease_out
        SE_WaitProps
        SE_SetProps wt_glow_alpha = 1.0 time = 0.45 motion = ease_in
        SE_WaitProps
    repeat
endscript
