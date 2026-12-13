// Resultados: la fila de estrellas de World Tour (song_complete) sobre los datos de WoR, y sin sus destellos de estrella.

hook song_breakdown_assign_band_data create_ui_star_particles create_ui_star_particles_multi

script song_breakdown_assign_band_data
    if ScriptExists re_wt_victoria_quita
        re_wt_victoria_quita
    endif
    if ScriptExists destroy_all_exploding_text
        destroy_all_exploding_text
    endif
    re_orig_song_breakdown_assign_band_data <...>
    if NOT ScreenElementExists id = song_breakdown_noncompetitive_id
        return
    endif
    if ScreenElementExists id = re_wt_stars
        return
    endif
    pos = (640.0, 276.0)
    if NOT song_breakdown_is_single_player_game
        pos = (380.0, 262.0)
    endif
    CreateScreenElement {
        type = ContainerElement
        id = re_wt_stars
        parent = song_breakdown_noncompetitive_id
        pos = <pos>
        dims = (10.0, 10.0)
        just = [center center]
        z_priority = 6
    }
    re_wt_stars :obj_spawnscriptnow re_wt_show_stars
endscript

script re_wt_show_stars
    begin
        if NOT ScreenElementExists id = song_breakdown_noncompetitive_id
            return
        endif
        song_breakdown_noncompetitive_id :getsingletag num_stars
        if GotParam num_stars
            if (<num_stars> >= 0)
                break
            endif
        endif
        wait 1 gameframe
    repeat
    if (<num_stars> < 1)
        return
    endif
    x = (<num_stars> * -23.0 + 23.0)
    begin
        CreateScreenElement {
            type = SpriteElement
            parent = re_wt_stars
            texture = wt_res_star
            dims = (44.0, 44.0)
            just = [center center]
            pos_anchor = [center center]
            pos = ((1.0, 0.0) * <x>)
            rgba = @colores.estrella@
            z_priority = 6
            scale = 2.2
            alpha = 0
        }
        <id> :se_setprops scale = 1.0 alpha = 1.0 time = 0.15
        x = (<x> + 46.0)
        wait 0.2 seconds
    repeat <num_stars>
endscript

script create_ui_star_particles
    if ScreenElementExists id = re_wt_stars
        return
    endif
    re_orig_create_ui_star_particles <...>
endscript

script create_ui_star_particles_multi
    if ScreenElementExists id = re_wt_stars
        return
    endif
    re_orig_create_ui_star_particles_multi <...>
endscript
