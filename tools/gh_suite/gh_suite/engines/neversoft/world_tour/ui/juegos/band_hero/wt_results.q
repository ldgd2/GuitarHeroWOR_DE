// Resultados y estadisticas de Band Hero: plantillas del juego con sus animaciones de fondo, nubes y destellos.

hook ui_create_song_breakdown_normal ui_create_song_summary_details ui_create_qp_earned_stars gamerpic_set_screenelement_texture

script ui_create_song_breakdown_normal
    re_wt_load_fonts
    re_orig_ui_create_song_breakdown_normal <...>
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_clouds_anim que = ui_frazzmatazz
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_highlight_glow que = ui_scaleout
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_bkg_anim que = ui_alphablast
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_diamondbling que = anim_bling_small con = { maxradius = 50 minradius = 10 maxtime = 1 }
    re_wt_anima id = song_breakdown_noncompetitive_id alias = alias_diamondbling2 que = anim_bling_small con = { maxradius = 50 minradius = 10 maxtime = 1 }
endscript

script ui_create_song_summary_details
    re_wt_load_fonts
    re_orig_ui_create_song_summary_details <...>
    re_wt_anima id = song_summary_details_id alias = alias_bkg_anim que = ui_alphablast
    re_wt_anima id = song_summary_details_id alias = alias_diamondbling que = anim_bling_horizontal con = { minwidth = 100 maxwidth = 500 maxtime = 0.5 }
    re_wt_anima id = song_summary_details_id alias = alias_diamondbling2 que = anim_bling_horizontal con = { minwidth = 100 maxwidth = 500 maxtime = 0.5 }
endscript

script ui_create_qp_earned_stars
    re_wt_load_fonts
    re_orig_ui_create_qp_earned_stars <...>
endscript

// Sin foto de jugador, WoR pone su propio logo: aqui sale el icono de Band Hero
script gamerpic_set_screenelement_texture
    if ($re_icons_pak = 1)
        if GotParam failure_texture
            if (<failure_texture> = icon_gh6)
                failure_texture = re_ico_bh
            endif
        endif
    endif
    re_orig_gamerpic_set_screenelement_texture <...>
endscript
