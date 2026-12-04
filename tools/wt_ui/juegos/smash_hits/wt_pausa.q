// Entrada de la pausa de Smash Hits (ui_pausemenu_animate_in): el ticket sube desde abajo.
script re_wt_pause_anim
    SE_SetProps wt_ticket_pos = (160.0, 750.0)
    Wait 1 gameframe ignoreslomo
    SE_SetProps wt_ticket_pos = (0.0, 0.0) time = 0.15 motion = linear
endscript
