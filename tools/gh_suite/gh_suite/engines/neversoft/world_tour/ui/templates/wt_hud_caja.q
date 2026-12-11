// Lo que cada juego ensena ademas del medidor: aqui el multiplicador de la banda (World Tour). En Smash Hits es una caja con
// la puntuacion y la estrella (juegos/smash_hits/wt_hud_caja.q). re_wt_meter ya existe cuando se llama.

script re_wt_hud_caja num = 1
    if (<num> > 1)
        AttachHudWidget {
            input = { value = band1_multiplier }
            output = { type = seinttostring desc_id = re_wt_meter property = multiplier_text }
        }
    endif
    gamemode_gettype
    if (<type> = quickplay)
        if ScreenElementExists id = hud_star_meter_id
            hud_star_meter_id :SE_SetProps hide
        endif
    endif
endscript
