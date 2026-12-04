// La caja de la puntuacion de Smash Hits: barra de avance hacia la siguiente estrella, cuantas van y, en banda, el
// multiplicador en la bombilla. Esos datos los lleva el medidor de estrellas de WoR, que sigue vivo pero oculto: se copian.

script re_wt_hud_caja num = 1
    if NOT ScreenElementExists id = hud_star_meter_id
        return
    endif
    // la batalla final de la mision se sigue en el de WoR
    if ($is_ampzilla_battle = 0)
        hud_star_meter_id :SE_SetProps hide
    endif
    gamemode_gettype
    box_full = 306.0
    if (<type> = career)
        box_full = 372.0
    endif
    box_scale = 1.0
    if (<num> = 1)
        box_scale = 0.7
    endif
    re_wt_meter :Obj_SpawnScript re_wt_star_box params = { box_full = <box_full> box_scale = <box_scale> box_num = <num> }
endscript

// SE_GetProps deja sus propiedades como variables (scale, pos...): las nuestras llevan box_ para que no las pise
script re_wt_star_box box_full = 306.0 box_scale = 1.0 box_num = 1
    box_old = -1.0
    begin
        if NOT ScreenElementExists id = hud_star_meter_id
            break
        endif
        hud_star_meter_id :SE_GetProps
        if GotParam star_filler_dims
            box_f = ((<star_filler_dims> [ 0 ]) / <box_full>)
            if (<box_f> > 1.0)
                box_f = 1.0
            endif
            if (<box_f> < 0.0)
                box_f = 0.0
            endif
            if NOT (<box_f> = <box_old>)
                SE_SetProps star_filler_scale = (((1.0, 0.0) * (<box_f> * <box_scale>)) + (0.0, 1.0))
                box_old = <box_f>
            endif
        endif
        if GotParam star_meter_num_text
            SE_SetProps star_meter_num_text = <star_meter_num_text>
        endif
        if GotParam band_HUD_gold_star_glow_alpha
            SE_SetProps band_HUD_gold_star_glow_alpha = <band_HUD_gold_star_glow_alpha>
        endif
        if (<box_num> > 1)
            if GotParam band_HUD_multiplier_texture
                SE_SetProps band_HUD_multiplier_texture = <band_HUD_multiplier_texture>
            endif
        endif
        Wait 4 gameframes
    repeat
endscript

// colores del multiplicador (hud_attach_widget_multiplier); en x1 no hay ni numero ni sombra
script re_wt_mult_color m = 1 sp = 0
    if (<m> < 2)
        SE_SetProps mult_bg_alpha = 0.0
        return
    endif
    rgba = [ 226 125 251 255 ]
    if (<sp> = 1)
        rgba = [ 0 200 200 255 ]
    elseif (<m> = 2)
        rgba = [ 247 247 119 255 ]
    elseif (<m> = 3)
        rgba = [ 113 215 113 255 ]
    endif
    SE_SetProps mult_bg_alpha = 1.0 nixie_rgba = <rgba>
endscript
