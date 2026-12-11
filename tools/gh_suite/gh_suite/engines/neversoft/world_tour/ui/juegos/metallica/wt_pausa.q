// Pausa de Metallica (pause_menu, ventanas.pausa): ui_pausemenu_animate_in del juego. Las cuatro puntas de la estrella
// entran volando desde fuera de la pantalla, el centro crece, y al final la estrella gira a su sitio (-18 grados).
// Va por fotogramas: con el juego en pausa las propiedades con time no siempre avanzan.
script re_wt_pause_anim
    SetScriptCannotPause
    n = 8
    i = 0
    begin
        i = (<i> + 1)
        f = (1.0 - (<i> / 8.0))
        c = (<i> / 8.0)
        SE_SetProps {
            wt_star_rot_angle = 0.0
            wt_star_bottom_pos = ((95.425, 347.832) + ((800.0, 700.0) * <f>))
            wt_star_left_pos = ((-346.98, 132.37) + ((-700.0, 800.0) * <f>))
            wt_star_top_pos = ((-121.607, -337.496) + ((-800.0, -700.0) * <f>))
            wt_star_right_pos = ((348.65, -105.234) + ((700.0, -800.0) * <f>))
            wt_star_center_scale = ((1.0, 1.0) * <c>)
        }
        Wait 1 gameframe ignoreslomo
    repeat <n>
    i = 0
    begin
        i = (<i> + 1)
        SE_SetProps wt_star_rot_angle = (-6.0 * <i>)
        Wait 1 gameframe ignoreslomo
    repeat 3
endscript
