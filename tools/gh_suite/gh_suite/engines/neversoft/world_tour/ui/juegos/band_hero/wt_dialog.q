// Avisos, pausa, 'no superada' y listas de WoR con el estilo y animaciones de Band Hero (plantillas en estilo.py).

hook create_dialog_box ui_create_universal_help generic_barrel_menu_item_focus generic_barrel_menu_item_unfocus
hook pause_menu_create_desc setup_pause_curtain

script create_dialog_box
    re_wt_load_fonts         // un aviso puede salir antes que el primer menu
    re_orig_create_dialog_box <...>
    re_wt_anima id = dialog_box_desc_id alias = alias_speaker_r que = ui_frazzmatazz_03
    re_wt_anima id = dialog_box_desc_id alias = alias_bkg_anim que = ui_alphablast
    re_wt_anima id = dialog_box_desc_id alias = alias_bkg_plain_anim que = ui_alphablast
    re_wt_anima id = dialog_box_desc_id alias = alias_diamondbling que = anim_bling_horizontal_crown con = { minwidth = 25 maxwidth = 50 maxtime = 0.5 color = ntsc_white }
    re_wt_anima id = dialog_box_desc_id alias = alias_diamondbling2 que = anim_bling_horizontal_crown con = { minwidth = 25 maxwidth = 50 maxtime = 0.5 color = ntsc_white }
    return menu_id = dialog_box_vmenu
endscript

script ui_create_universal_help
    re_wt_load_fonts
    re_orig_ui_create_universal_help <...>
endscript

script generic_barrel_menu_item_focus
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_orig_generic_barrel_menu_item_focus <...>
    <id> :SE_SetProps menurow_txt_item_font = bh_title_a1 menurow_txt_item_char_spacing = 0 menurow_txt_item_rgba = [ 225 225 225 255 ] menurow_highlight_bar_alpha = 0.0
    <id> :SE_SetProps menurow_scale = 1.5 time = 0.1 motion = ease_in
endscript

script generic_barrel_menu_item_unfocus
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_orig_generic_barrel_menu_item_unfocus <...>
    <id> :Obj_GetIntegerTag tag_name = focusable
    if NOT (<integer_value> = 0)
        <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a1 menurow_txt_item_char_spacing = 5 menurow_txt_item_rgba = [ 170 170 170 200 ]
    endif
endscript

script pause_menu_create_desc
    re_wt_load_fonts
    re_orig_pause_menu_create_desc <...>
endscript

// el juego deja ver el escenario detras de la pausa
script setup_pause_curtain
    Change g_pause_curtain_max_alpha = 0.4
    re_orig_setup_pause_curtain <...>
endscript
