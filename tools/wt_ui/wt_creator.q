// Eleccion y creador de rockero: filas y listas con la letra y los colores de World Tour. Las plantillas las cambia
// descs.py (creador). La logica es la de WoR.

hook make_character_selection_menu ui_create_character_selection make_generic_menu
hook focus_car_menu_text_item unfocus_car_menu_text_item focus_generic_menu_text_item unfocus_generic_menu_text_item
hook focus_car_menu_icon_item unfocus_car_menu_icon_item add_car_menu_text_item add_car_hub_text_item add_car_menu_icon_item menu_list_focus menu_list_unfocus

script make_character_selection_menu
    re_wt_load_fonts
    re_orig_make_character_selection_menu <...>
endscript

script ui_create_character_selection
    re_orig_ui_create_character_selection <...>
    if ScreenElementExists id = character_select_num_custom_profiles
        character_select_num_custom_profiles :SE_SetProps pos = (186.0, 240.0) dims = (318.0, 34.0) font = fontgrid_text_a6 rgba = [ 150 140 120 255 ]
    endif
endscript

script make_generic_menu
    re_wt_load_fonts
    re_orig_make_generic_menu <...>
    return desc_id = generic_menu
endscript

// filas del creador de rockeros y de los menus genericos
script re_wt_row_on prefix = text
    if ($re_wt_fonts_loaded = 1)
        if (<prefix> = text)
            <id> :SE_SetProps generic_menu_smenu_textitem_text_font = fontgrid_text_a6_fire generic_menu_smenu_textitem_text_rgba = [ 255 255 255 255 ]
        else
            <id> :SE_SetProps generic_menu_smenu_iconitem_text_font = fontgrid_text_a6_fire generic_menu_smenu_iconitem_text_rgba = [ 255 255 255 255 ]
        endif
    endif
endscript

script re_wt_row_off prefix = text
    if ($re_wt_fonts_loaded = 1)
        if (<prefix> = text)
            <id> :SE_SetProps generic_menu_smenu_textitem_text_font = fontgrid_text_a6 generic_menu_smenu_textitem_text_rgba = [ 150 140 120 255 ]
        else
            <id> :SE_SetProps generic_menu_smenu_iconitem_text_font = fontgrid_text_a6 generic_menu_smenu_iconitem_text_rgba = [ 150 140 120 255 ]
        endif
    endif
endscript

script focus_car_menu_text_item
    re_orig_focus_car_menu_text_item <...>
    re_wt_row_on id = <id> prefix = text
endscript

script unfocus_car_menu_text_item
    re_orig_unfocus_car_menu_text_item <...>
    re_wt_row_off id = <id> prefix = text
endscript

script focus_generic_menu_text_item
    re_orig_focus_generic_menu_text_item <...>
    re_wt_row_on id = <id> prefix = text
endscript

script unfocus_generic_menu_text_item
    re_orig_unfocus_generic_menu_text_item <...>
    re_wt_row_off id = <id> prefix = text
endscript

script focus_car_menu_icon_item
    re_orig_focus_car_menu_icon_item <...>
    re_wt_row_on id = <id> prefix = icon
endscript

script unfocus_car_menu_icon_item
    re_orig_unfocus_car_menu_icon_item <...>
    re_wt_row_off id = <id> prefix = icon
endscript

script add_car_menu_text_item
    re_orig_add_car_menu_text_item <...>
    if NOT GotParam not_focusable
        re_wt_row_off id = <item_container_id> prefix = text
    endif
    return item_container_id = <item_container_id>
endscript

script add_car_hub_text_item
    re_orig_add_car_hub_text_item <...>
    if NOT GotParam not_focusable
        re_wt_row_off id = <item_container_id> prefix = text
    endif
    return item_container_id = <item_container_id>
endscript

script add_car_menu_icon_item
    re_orig_add_car_menu_icon_item <...>
    if NOT GotParam not_focusable
        re_wt_row_off id = <item_container_id> prefix = icon
    endif
    return item_container_id = <item_container_id>
endscript

// listas emergentes del creador
script menu_list_focus
    re_orig_menu_list_focus <...>
    if ($re_wt_fonts_loaded = 1)
        if ScreenElementExists id = <id>
            <id> :SE_SetProps generic_list_menu_item_text_font = fontgrid_text_a6_fire generic_list_menu_item_text_rgba = [ 255 255 255 255 ]
        endif
    endif
endscript

script menu_list_unfocus
    re_orig_menu_list_unfocus <...>
    if ($re_wt_fonts_loaded = 1)
        if ScreenElementExists id = <id>
            <id> :SE_SetProps generic_list_menu_item_text_font = fontgrid_text_a6 generic_list_menu_item_text_rgba = [ 160 155 145 255 ]
        endif
    endif
endscript
