// =============================================================================
// z_accounts.q - Cuentas locales de PC usando create_dialog_box del tema activo
// y auto-seleccion de almacenamiento (sin avisos de memcard de consola).
// =============================================================================

hook create_dialog_box ui_create_band_lobby ui_create_mainmenu_spawned

int re_acc_req = 0
int re_acc_signin_req = 0
int re_acc_sel = 0
int re_acc_count = 1
int re_acc_active = 0
int re_acc_changed = 0
int re_acc_typing = 0
int re_acc_char = 65
int re_acc_mode = 0       // 0 = lista de cuentas, 1 = crear nueva cuenta
int re_acc_building = 0   // 1 = estamos abriendo nuestro propio dialog_box de cuentas
string re_acc_name = "User                                                           "
string re_acc_draft = "                                                               "
string re_acc_slot0 = "User                                                           "
string re_acc_slot1 = "                                                               "
string re_acc_slot2 = "                                                               "
string re_acc_slot3 = "                                                               "
string re_acc_slot4 = "                                                               "
string re_acc_slot5 = "                                                               "
string re_acc_slot6 = "                                                               "
string re_acc_slot7 = "                                                               "

// -----------------------------------------------------------------------------
// Auto-aceptar avisos vacios o dialogos de almacenamiento/memcard en PC
// -----------------------------------------------------------------------------
script create_dialog_box
    re_acc_ensure_watcher
    if (($re_acc_building) = 0)
        if NOT GotParam template
            if GotParam options
                GetArraySize <options>
                if (<array_size> = 1)
                    auto_accept = 0
                    if NOT GotParam body_text
                        auto_accept = 1
                    elseif (<body_text> = w"")
                        auto_accept = 1
                    elseif ScriptIsRunning memcard_sequence_begin_single_player
                        auto_accept = 1
                    elseif ScriptIsRunning memcard_sequence_begin_boot
                        auto_accept = 1
                    elseif ScriptIsRunning memcard_sequence_begin_autosave
                        auto_accept = 1
                    endif
                    if (<auto_accept> = 1)
                        opt0 = (<options> [ 0 ])
                        if StructureContains structure = <opt0> func
                            if StructureContains structure = <opt0> func_params
                                SpawnScriptNow (<opt0>.func) params = (<opt0>.func_params)
                            else
                                SpawnScriptNow (<opt0>.func)
                            endif
                            return menu_id = dialog_box_vmenu
                        endif
                    endif
                endif
            endif
        endif
    endif
    re_orig_create_dialog_box <...>
endscript

// -----------------------------------------------------------------------------
// Sincronizacion del nombre de cuenta con el jugador 1 (lobby y marcadores)
// -----------------------------------------------------------------------------
script re_acc_sync_player1
    FormatText textname = gt "%s" s = ($re_acc_name)
    SetPlayerInfo 1 gamertag = <gt>
endscript

script re_acc_apply_save_reload
    re_acc_sync_player1
    if (($re_acc_changed) = 1)
        Change re_acc_changed = 0
        ctrl = ($primary_controller)
        if (<ctrl> < 0)
            ctrl = 0
        endif
        if ScriptExists reset_savegame
            reset_savegame savegame = <ctrl>
        endif
        Wait 2 gameframes
        if ScriptExists memcard_sequence_begin_single_player
            SpawnScriptNow memcard_sequence_begin_single_player params = { StorageSelectorForce = 0 controller = <ctrl> }
        endif
    endif
endscript

script re_acc_ensure_watcher
    if NOT ScriptIsRunning re_acc_signin_watcher
        SpawnScriptNow re_acc_signin_watcher
    endif
endscript

script re_acc_signin_watcher
    SetScriptCannotPause
    begin
        if (($re_acc_signin_req) = 1)
            Change re_acc_signin_req = 0
            if ScreenElementExists id = dialog_box_desc_id
                destroy_dialog_box
            endif
            re_acc_open
        endif
        Wait 3 gameframes ignoreslomo
    repeat
endscript

script ui_create_mainmenu_spawned
    re_acc_ensure_watcher
    re_orig_ui_create_mainmenu_spawned <...>
endscript

// -----------------------------------------------------------------------------
// Entrada en Opciones y boton rapido en el Lobby
// -----------------------------------------------------------------------------
script re_acc_label
    FormatText textname = text w"CUENTA: %s" s = ($re_acc_name)
    return text = <text>
endscript

script re_acc_add_option
    if ScreenElementExists id = options_menu_id
        re_acc_label
        mainmenu_setup_option {
            choose_script = re_acc_open
            back_script = ui_options_pad_back_script
            menu_item_text = <text>
            screen_id = options_menu_id
            helper_text = qs(0x03ac90f0)
        }
    endif
endscript

script ui_create_band_lobby
    re_acc_ensure_watcher
    re_acc_apply_save_reload
    re_orig_ui_create_band_lobby <...>
    if ScreenElementExists id = band_lobby_desc_id
        band_lobby_desc_id :SE_SetProps event_handlers = [
            { pad_option re_acc_open }
        ]
    endif
    FormatText textname = acc_help w"CUENTA: %s" s = ($re_acc_name)
    add_user_control_helper text = <acc_help> button = blue z = 100 all_buttons
endscript

// -----------------------------------------------------------------------------
// Modal de cuentas PC construido con create_dialog_box del tema activo
// -----------------------------------------------------------------------------
script re_acc_open
    Change re_acc_mode = 0
    SpawnScriptNow re_acc_show_modal
endscript

script re_acc_close_dialog
    UI_SFX menustate = generic uitype = back
    Change re_acc_typing = 0
    KillSpawnedScript name = re_acc_draft_watch
    if ScreenElementExists id = dialog_box_desc_id
        destroy_dialog_box
    endif
    if ScreenElementExists id = current_menu
        LaunchEvent type = focus target = current_menu
    endif
endscript

script re_acc_slot_name idx = 0
    switch <idx>
        case 0
            s = ($re_acc_slot0)
        case 1
            s = ($re_acc_slot1)
        case 2
            s = ($re_acc_slot2)
        case 3
            s = ($re_acc_slot3)
        case 4
            s = ($re_acc_slot4)
        case 5
            s = ($re_acc_slot5)
        case 6
            s = ($re_acc_slot6)
        default
            s = ($re_acc_slot7)
    endswitch
    return name = <s>
endscript

script re_acc_show_modal
    KillSpawnedScript name = re_acc_draft_watch
    if ScreenElementExists id = dialog_box_desc_id
        destroy_dialog_box
        Wait 1 gameframe
    endif
    Change re_acc_building = 1
    if (($re_acc_mode) = 0)
        Change re_acc_typing = 0
        FormatText textname = body_txt w"Cuenta activa: %s" s = ($re_acc_name)
        opts = [
            { func = re_acc_switch_to_new text = w"+ CREAR NUEVA CUENTA" }
        ]
        cnt = ($re_acc_count)
        if (<cnt> > 5)
            cnt = 5
        endif
        i = 0
        begin
            if NOT (<i> < <cnt>)
                break
            endif
            re_acc_slot_name idx = <i>
            if (<i> = ($re_acc_active))
                FormatText textname = row_txt w"[ACTIVA] %s" s = <name>
            else
                FormatText textname = row_txt w"%s" s = <name>
            endif
            AddArrayElement array = <opts> element = {
                func = re_acc_choose_slot
                func_params = { idx = <i> }
                text = <row_txt>
            }
            opts = <array>
            i = (<i> + 1)
        repeat
        AddArrayElement array = <opts> element = {
            func = re_acc_close_dialog
            text = w"VOLVER"
        }
        opts = <array>
        create_dialog_box {
            heading_text = w"CUENTAS PC"
            body_text = <body_txt>
            player_device = ($primary_controller)
            back_button_script = re_acc_close_dialog
            options = <opts>
        }
    else
        Change re_acc_typing = 1
        re_acc_draft_text
        confirm_txt = <text>
        re_acc_char_text
        char_txt = <text>
        opts = [
            { func = re_acc_new_confirm text = <confirm_txt> }
            { func = re_acc_new_add_char text = <char_txt> }
            { func = re_acc_new_backspace text = w"BORRAR LETRA" }
            { func = re_acc_new_cancel text = w"CANCELAR" }
        ]
        create_dialog_box {
            heading_text = w"NUEVA CUENTA"
            body_text = w"Escribe el nombre con el teclado de PC o elige letras abajo:"
            player_device = ($primary_controller)
            back_button_script = re_acc_new_cancel
            options = <opts>
        }
        if ScreenElementExists id = dialog_box_vmenu
            if GetScreenElementChildren id = dialog_box_vmenu
                (<children> [ 1 ]) :SE_SetProps event_handlers = [
                    { pad_left re_acc_new_cycle_char params = { dir = -1 } }
                    { pad_right re_acc_new_cycle_char params = { dir = 1 } }
                ]
            endif
        endif
        SpawnScriptNow re_acc_draft_watch
    endif
    Change re_acc_building = 0
endscript

script re_acc_switch_to_new
    Change re_acc_req = 7
    Change re_acc_mode = 1
    SpawnScriptNow re_acc_show_modal
endscript

script re_acc_wait_req
    i = 0
    begin
        if (($re_acc_req) = 0)
            break
        endif
        Wait 1 gameframe
        i = (<i> + 1)
        if (<i> > 30)
            break
        endif
    repeat
endscript

script re_acc_choose_slot idx = 0
    Change re_acc_sel = <idx>
    Change re_acc_req = 3
    re_acc_wait_req
    re_acc_apply_save_reload
    re_acc_close_dialog
endscript

// -----------------------------------------------------------------------------
// Creacion de cuenta con nombre (teclado fisico PC + mando)
// -----------------------------------------------------------------------------
script re_acc_draft_text
    FormatText textname = text w"CREAR: %s_" s = ($re_acc_draft)
    return text = <text>
endscript

script re_acc_char_text
    c = ($re_acc_char)
    FormatText textname = text w"ANADIR LETRA (%i)   (< / >)" i = <c>
    if (<c> = 65)
        text = w"ANADIR: A   (< / >)"
    elseif (<c> = 66)
        text = w"ANADIR: B   (< / >)"
    elseif (<c> = 67)
        text = w"ANADIR: C   (< / >)"
    elseif (<c> = 68)
        text = w"ANADIR: D   (< / >)"
    elseif (<c> = 69)
        text = w"ANADIR: E   (< / >)"
    elseif (<c> = 70)
        text = w"ANADIR: F   (< / >)"
    elseif (<c> = 71)
        text = w"ANADIR: G   (< / >)"
    elseif (<c> = 72)
        text = w"ANADIR: H   (< / >)"
    elseif (<c> = 73)
        text = w"ANADIR: I   (< / >)"
    elseif (<c> = 74)
        text = w"ANADIR: J   (< / >)"
    elseif (<c> = 75)
        text = w"ANADIR: K   (< / >)"
    elseif (<c> = 76)
        text = w"ANADIR: L   (< / >)"
    elseif (<c> = 77)
        text = w"ANADIR: M   (< / >)"
    elseif (<c> = 78)
        text = w"ANADIR: N   (< / >)"
    elseif (<c> = 79)
        text = w"ANADIR: O   (< / >)"
    elseif (<c> = 80)
        text = w"ANADIR: P   (< / >)"
    elseif (<c> = 81)
        text = w"ANADIR: Q   (< / >)"
    elseif (<c> = 82)
        text = w"ANADIR: R   (< / >)"
    elseif (<c> = 83)
        text = w"ANADIR: S   (< / >)"
    elseif (<c> = 84)
        text = w"ANADIR: T   (< / >)"
    elseif (<c> = 85)
        text = w"ANADIR: U   (< / >)"
    elseif (<c> = 86)
        text = w"ANADIR: V   (< / >)"
    elseif (<c> = 87)
        text = w"ANADIR: W   (< / >)"
    elseif (<c> = 88)
        text = w"ANADIR: X   (< / >)"
    elseif (<c> = 89)
        text = w"ANADIR: Y   (< / >)"
    elseif (<c> = 90)
        text = w"ANADIR: Z   (< / >)"
    endif
    return text = <text>
endscript

script re_acc_draft_watch
    begin
        if NOT ScreenElementExists id = dialog_box_desc_id
            break
        endif
        if NOT (($re_acc_mode) = 1)
            break
        endif
        if ScreenElementExists id = dialog_box_vmenu
            if GetScreenElementChildren id = dialog_box_vmenu
                re_acc_draft_text
                (<children> [ 0 ]) :SE_SetProps menurow_txt_item_text = <text>
                re_acc_char_text
                (<children> [ 1 ]) :SE_SetProps menurow_txt_item_text = <text>
            endif
        endif
        Wait 3 gameframes
    repeat
endscript

script re_acc_new_cycle_char dir = 1
    c = (($re_acc_char) + <dir>)
    if (<c> < 65)
        c = 90
    elseif (<c> > 90)
        c = 65
    endif
    Change re_acc_char = <c>
endscript

script re_acc_new_add_char
    Change re_acc_req = 6
endscript

script re_acc_new_backspace
    Change re_acc_req = 5
endscript

script re_acc_new_confirm
    Change re_acc_typing = 0
    Change re_acc_req = 4
    re_acc_wait_req
    re_acc_apply_save_reload
    Change re_acc_mode = 0
    SpawnScriptNow re_acc_show_modal
endscript

script re_acc_new_cancel
    Change re_acc_typing = 0
    Change re_acc_mode = 0
    SpawnScriptNow re_acc_show_modal
endscript
