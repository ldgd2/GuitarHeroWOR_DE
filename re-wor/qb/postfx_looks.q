// =============================================================================
// Filtros de las canciones de Metallica / Smash Hits en Warriors of Rock.
//
// Esas canciones cambian el post-proceso con los scripts TOD_Proxim_Apply_* (cada uno pone un perfil de
// tod_profiles, p. ej. Metal_BW_Grainy_tod_manager: blanco y negro con grano). WoR no tiene ni los scripts ni los
// perfiles. Aqui cada script deja el perfil en re_postfx_look; re-wor (src/de/postfx_looks.cpp) busca el look con
// ese perfil en mods/postfx/*.toml y lo pinta en su pasada propia. Remove/Reapply vuelven al look del escenario.
// Lista sacada de scripts/engine/tod_proxims.qb de Smash Hits. re_postfx_look vuelve a none en cada cancion.
// =============================================================================

name re_postfx_look = none

script TOD_Proxim_Remove_MetallicaFX
    Change re_postfx_look = none
endscript

script TOD_Proxim_Reapply_MetallicaFX
    Change re_postfx_look = none
endscript

script TOD_Proxim_Apply_BW_Contrast
    Change re_postfx_look = Metal_BW_Contrast_tod_manager
endscript

script TOD_Proxim_Apply_Vignette
    Change re_postfx_look = Metal_Vignette_tod_manager
endscript

script TOD_Proxim_Apply_BW_Grainy2
    Change re_postfx_look = Metal_BW_Grainy2_tod_manager
endscript

script TOD_Proxim_Apply_BW_Grainy
    Change re_postfx_look = Metal_BW_Grainy_tod_manager
endscript

script TOD_Proxim_Apply_CoolBlue
    Change re_postfx_look = Metal_BlueTint_tod_manager
endscript

script TOD_Proxim_Apply_HotBlue
    Change re_postfx_look = Metal_HotBlue_tod_manager
endscript

script TOD_Proxim_Apply_Sepia
    Change re_postfx_look = Metal_Sepia_tod_manager
endscript

script TOD_Proxim_Apply_Yellow
    Change re_postfx_look = Metal_Yellow_tod_manager
endscript

script TOD_Proxim_Apply_Green
    Change re_postfx_look = Metal_Green_tod_manager
endscript

script TOD_Proxim_Apply_Forest
    Change re_postfx_look = Metal_Forest_tod_manager
endscript

script TOD_Proxim_Apply_DesatRed
    Change re_postfx_look = Metal_DesatRed_tod_manager
endscript

script TOD_Proxim_Apply_InkBlotch_Red
    Change re_postfx_look = Metal_InkBlotch_tod_manager
endscript

script TOD_Proxim_Apply_InkBlotch_TurqPink
    Change re_postfx_look = Metal_TurqPink_tod_manager
endscript

script TOD_Proxim_Apply_BloomSat
    Change re_postfx_look = Metal_BloomSat_tod_manager
endscript

script TOD_Proxim_Apply_InkBlotch2
    Change re_postfx_look = Metal_BW_InkBlotch_tod_manager
endscript

script TOD_Proxim_Apply_CareerIntroFX
    Change re_postfx_look = Metal_CareerIntro_tod_manager
endscript

script TOD_Proxim_Apply_CareerIntro_02_FX
    Change re_postfx_look = Metal_CareerIntro_02_tod_manager
endscript

script TOD_Proxim_Apply_CareerIntro_Cut1_FX
    Change re_postfx_look = Metal_CareerIntro_Cut1_tod_manager
endscript

script TOD_Proxim_Apply_Noisy
    Change re_postfx_look = Metal_NoisyDefault_tod_manager
endscript

script TOD_Proxim_Apply_Inkblotch3
    Change re_postfx_look = Metal_InkBlotch3_tod_manager
endscript

script TOD_Proxim_Apply_WarmStreaks
    Change re_postfx_look = Metal_SatRedStreaks_tod_manager
endscript

script TOD_Proxim_Apply_CoolStreaks
    Change re_postfx_look = Metal_TurqPinkStreaks_tod_manager
endscript

script TOD_Proxim_Apply_BW_Splots
    Change re_postfx_look = Metal_BW_Splots_tod_manager
endscript

script TOD_Proxim_Apply_DesatSplots_01
    Change re_postfx_look = Metal_DesatSplots_01_tod_manager
endscript

script TOD_Proxim_Apply_ContrastyVignette
    Change re_postfx_look = Metal_ContrastyVignette_tod_manager
endscript

script TOD_Proxim_Apply_BW_Grungy
    Change re_postfx_look = Metal_BW_Grungy_tod_manager
endscript

script TOD_Proxim_Apply_BW_Streaks
    Change re_postfx_look = Metal_BW_Streaks_tod_manager
endscript
