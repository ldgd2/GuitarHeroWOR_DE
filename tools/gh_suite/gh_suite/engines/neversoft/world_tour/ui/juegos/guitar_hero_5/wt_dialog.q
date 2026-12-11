// Avisos, pausa, 'no superada' y listas de WoR con el marco de Guitar Hero 5 (plantillas en estilo.py).

hook create_dialog_box ui_create_universal_help generic_barrel_menu_item_focus generic_barrel_menu_item_unfocus
hook pause_menu_create_desc setup_pause_curtain

script create_dialog_box
    re_wt_load_fonts         // un aviso puede salir antes que el primer menu
    re_orig_create_dialog_box <...>
    re_wt_anima id = dialog_box_desc_id alias = alias_dialog_frame_animate que = ui_shakey
    re_wt_anima id = dialog_box_desc_id alias = alias_skullborder_animate que = ui_shakey
    re_wt_anima id = dialog_box_desc_id alias = alias_skullborder_animate que = ui_frazzmatazz
    re_wt_anima id = dialog_box_desc_id alias = alias_flame2_container que = ui_shakey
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
    <id> :SE_SetProps menurow_txt_item_rgba = ($menu_focus_color) menurow_highlight_bar_alpha = 0.3
endscript

script generic_barrel_menu_item_unfocus
    if NOT GotParam id
        Obj_GetID
        id = <ObjID>
    endif
    re_orig_generic_barrel_menu_item_unfocus <...>
    <id> :Obj_GetIntegerTag tag_name = focusable
    if NOT (<integer_value> = 0)
        <id> :SE_SetProps menurow_txt_item_rgba = ($menu_unfocus_color)
    endif
endscript

script pause_menu_create_desc
    re_wt_load_fonts
    re_orig_pause_menu_create_desc <...>
    re_wt_anima id = pause_menu_desc_id alias = alias_bkg_anim que = ui_shakey
    re_wt_anima id = pause_menu_desc_id alias = alias_bkg_anim que = ui_frazzmatazz_02
    re_wt_anima id = pause_menu_desc_id alias = alias_clown2_container que = ui_shakey
    re_wt_anima id = pause_menu_desc_id alias = alias_clown2_container que = ui_frazzmatazz
    re_wt_anima id = pause_menu_desc_id alias = alias_lil_skull_container que = ui_shakey
    re_wt_anima id = pause_menu_desc_id alias = alias_lil_skull_container que = ui_frazzmatazz
    re_wt_anima id = pause_menu_desc_id alias = alias_lil_skull2_container que = ui_shakey
    re_wt_anima id = pause_menu_desc_id alias = alias_lil_skull2_container que = ui_frazzmatazz
endscript

// el juego deja ver el escenario detras de la pausa
script setup_pause_curtain
    Change g_pause_curtain_max_alpha = 0.4
    re_orig_setup_pause_curtain <...>
endscript
