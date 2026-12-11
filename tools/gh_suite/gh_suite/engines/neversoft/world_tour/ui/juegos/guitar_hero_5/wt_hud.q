// Medidores de Guitar Hero 5: las plantillas del juego en zones/z_in_game.pak. WoR las maneja igual (mismos nombres).

hook setup_band_hud

script setup_band_hud
    re_wt_load_fonts
    re_orig_setup_band_hud <...>
endscript
