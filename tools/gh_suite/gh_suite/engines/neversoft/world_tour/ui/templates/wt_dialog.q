// Dialogos y menus de lista de WoR con el aspecto de World Tour.
//
// Las plantillas (fondo de tela, titulo, filas) salen de tools/wt_ui/descs.py. Aqui solo lo que WoR pone por script:
// la letra y los colores de cada fila (menu_popup_focus / retail_menu_focus de WT: letras de fuego en la elegida) y el
// parche de detras del menu, que solo va en los avisos con opciones.

int re_wt_dialog = 1             // 0 = colores y letra de WoR
int re_wt_dark_rows = 0          // filas en negro: las opciones de 'no superada' van sobre tela gris

hook create_dialog_box destroy_dialog_box ui_create_universal_help generic_barrel_menu_item_focus generic_barrel_menu_item_unfocus pause_menu_create_desc setup_pause_curtain

script create_dialog_box
    if ($re_wt_dialog = 1)
        re_wt_load_fonts         // un aviso puede salir antes que el primer menu
    endif
    Change re_wt_dark_rows = 0
    if GotParam template
        if (<template> = fail_song)
            Change re_wt_dark_rows = 1
        endif
    endif
    re_orig_create_dialog_box <...>
    if ($re_wt_dialog = 0)
        return menu_id = dialog_box_vmenu
    endif
    if NOT ScreenElementExists id = dialog_box_desc_id
        return menu_id = dialog_box_vmenu
    endif
    a = 0.0
    if GotParam options
        GetArraySize <options>
        if (<array_size> > 0)
            a = 1.0
        endif
    endif
    dialog_box_desc_id :SE_SetProps wt_menu_alpha = <a>
    @aviso.al_crear@
endscript

script ui_create_universal_help
    if ($re_wt_dialog = 1)
        re_wt_load_fonts
    endif
    re_orig_ui_create_universal_help <...>
endscript

script generic_barrel_menu_item_focus
    if NOT GotParam id
        Obj_GetID
        id = <objid>
    endif
    re_orig_generic_barrel_menu_item_focus <...>
    if ($re_wt_fonts_loaded = 1)
        <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6_fire menurow_txt_item_rgba = @colores.foco@ menurow_highlight_bar_alpha = 0.0
        @fx.foco@
    endif
endscript

script generic_barrel_menu_item_unfocus
    if NOT GotParam id
        Obj_GetID
        id = <objid>
    endif
    re_orig_generic_barrel_menu_item_unfocus <...>
    if ($re_wt_fonts_loaded = 1)
        @fx.sin_foco@
        if ($re_wt_dark_rows = 1)
            <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6 menurow_txt_item_rgba = @colores.fila_oscura@
            return
        endif
        <id> :Obj_GetIntegerTag tag_name = focusable
        if (<integer_value> = 0)
            <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6 menurow_txt_item_rgba = @colores.fila_no@
        else
            <id> :SE_SetProps menurow_txt_item_font = fontgrid_text_a6 menurow_txt_item_rgba = @colores.fila@
        endif
    endif
endscript

script pause_menu_create_desc
    re_wt_load_fonts
    re_orig_pause_menu_create_desc <...>
    if ScreenElementExists id = pause_menu_desc_id
        RunScriptOnScreenElement id = pause_menu_desc_id re_wt_pause_anim
    endif
endscript

// WT deja ver el escenario detras de la pausa; el telon de WoR lo tapa casi entero
script setup_pause_curtain
    Change g_pause_curtain_max_alpha = 0.4
    re_orig_setup_pause_curtain <...>
endscript

script destroy_dialog_box
    Change re_wt_dark_rows = 0
    re_orig_destroy_dialog_box <...>
endscript
