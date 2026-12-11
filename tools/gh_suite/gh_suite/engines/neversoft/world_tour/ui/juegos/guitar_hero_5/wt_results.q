// Resultados y estadisticas de Guitar Hero 5: plantillas del juego, con las nubes y el marco en movimiento.

hook ui_create_song_breakdown_normal ui_create_song_summary_details ui_create_qp_earned_stars gamerpic_set_screenelement_texture

script ui_create_song_breakdown_normal
    re_wt_load_fonts
    re_orig_ui_create_song_breakdown_normal <...>
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_clouds_anim que = ui_frazzmatazz
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_clouds_anim que = ui_shakey
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_illo_kingwing que = ui_shakey
endscript

script ui_create_song_summary_details
    re_wt_load_fonts
    re_orig_ui_create_song_summary_details <...>
endscript

script ui_create_qp_earned_stars
    re_wt_load_fonts
    re_orig_ui_create_qp_earned_stars <...>
endscript

// Sin foto de jugador, WoR pone su propio logo
script gamerpic_set_screenelement_texture
    if ($re_icons_pak = 1)
        if GotParam failure_texture
            if (<failure_texture> = icon_gh6)
                failure_texture = re_ico_gh5
            endif
        endif
    endif
    re_orig_gamerpic_set_screenelement_texture <...>
endscript
