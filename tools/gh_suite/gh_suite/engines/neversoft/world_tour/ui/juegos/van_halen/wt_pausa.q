// Pausa de Van Halen (pause_menu, ventanas.pausa): la cadena de la izquierda gira mientras dura (chain_rot_angle).
script re_wt_pause_anim
    begin
        SE_SetProps wt_chain_rot_angle = 0.0
        SE_SetProps wt_chain_rot_angle = 360.0 time = 6.0 motion = linear
        SE_WaitProps
    repeat
endscript
