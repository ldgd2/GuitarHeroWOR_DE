// =============================================================================
// ghwt_assets.q - escenarios y personajes importados (GHWT, Smash Hits, Metallica, Van Halen, GH5,
// Band Hero y customs de GHWT:DE) y alineacion de la banda.
//
// Este archivo es FIJO (va al repositorio): no lleva datos de nadie. Los datos los genera
// tools/universal_mod_converter.py en el mod re-wor/mods/_importados/qb/re_importados.qb.xen,
// que re-wor carga despues de los scripts de qb/. Si ese mod no existe, todo esto no hace nada.
// Scripts que aporta el mod (todos opcionales):
//   re_imported_register           anade los escenarios a LevelZones/LevelZoneArray y los personajes a
//                                  CAS_Full_Body y Preset_Musician_Profiles_Locked
//   re_imported_band_list          devuelve more_ids = [...] more_names = [...] (selector de banda)
//   re_imported_profile_items      devuelve items = [...] (perfiles para el menu de personajes)
//   re_imported_is_venue venue=x   return true si x es un escenario importado (zona o load_<zona>)
// =============================================================================

int re_ghwt_assets_registered = 0

// alineacion de la banda (las lee y escribe re-wor: src/de/de_config.cpp y gfx_options.cpp)
name re_band_vocalist = none
name re_band_drummer = none
name re_band_bassist = none
name re_band_guitarist = none

int re_band_voc_idx = 0
int re_band_drum_idx = 1
int re_band_bass_idx = 2
int re_band_guit_idx = 3

// zona que se esta cargando, para las luces de los escenarios importados
name re_last_zone = none

// los 12 rockers de WoR van primero y en este orden: el indice lo usa re-wor (RockerIndexFromName)
script re_band_list
    ids = [
        GH_Rocker_Echo GH_Rocker_Axel GH_Rocker_Judy GH_Rocker_Johnny GH_Rocker_Casey GH_Rocker_Lars
        GH_Rocker_Clive GH_Rocker_Midori GH_Rocker_Xavier GH_Rocker_Pandora GH_Rocker_Austin GH_Rocker_Eddie
    ]
    names = [
        "Echo Tesla" "Axel Steel" "Judy Nails" "Johnny Napalm" "Casey Lynch" "Lars Umlaut"
        "Clive Winston" "Midori" "Xavier Stone" "Pandora" "Austin Tejas" "Eddie Knox"
    ]
    if ScriptExists re_imported_band_list
        re_imported_band_list
        GetArraySize <more_ids>
        if (<array_size> > 0)
            i = 0
            begin
                AddArrayElement array = <ids> element = (<more_ids> [ <i> ])
                ids = <array>
                AddArrayElement array = <names> element = (<more_names> [ <i> ])
                names = <array>
                i = (<i> + 1)
            repeat <array_size>
        endif
    endif
    return ids = <ids> names = <names>
endscript

// nombre del musico <idx> de la lista (con el indice fuera de rango, el primero)
script re_band_name idx = 0
    re_band_list
    GetArraySize <names>
    if (<idx> < 0)
        idx = 0
    endif
    if (<idx> >= <array_size>)
        idx = 0
    endif
    return name = (<names> [ <idx> ]) id = (<ids> [ <idx> ])
endscript

// siguiente indice de la lista en la direccion dir (da la vuelta)
script re_band_step idx = 0 dir = 1
    re_band_list
    GetArraySize <ids>
    v = (<idx> + <dir>)
    if (<v> < 0)
        v = (<array_size> - 1)
    endif
    if (<v> >= <array_size>)
        v = 0
    endif
    return idx = <v> id = (<ids> [ <v> ])
endscript

script re_band_voc_text
    re_band_name idx = ($re_band_voc_idx)
    FormatText textname = text w"Vocalist:   %b" b = <name>
    return text = <text>
endscript

script re_band_voc_change dir = 1
    re_band_step idx = ($re_band_voc_idx) dir = <dir>
    Change re_band_voc_idx = <idx>
    Change re_band_vocalist = <id>
    re_apply_band_members
    UI_SFX menustate = generic uitype = select
    re_band_voc_text
    if ScreenElementExists id = re_band_voc_item
        re_band_voc_item :SE_SetProps menurow_txt_item_text = <text>
    endif
endscript

script re_band_guit_text
    re_band_name idx = ($re_band_guit_idx)
    FormatText textname = text w"Guitarist:   %b" b = <name>
    return text = <text>
endscript

script re_band_guit_change dir = 1
    re_band_step idx = ($re_band_guit_idx) dir = <dir>
    Change re_band_guit_idx = <idx>
    Change re_band_guitarist = <id>
    re_apply_band_members
    UI_SFX menustate = generic uitype = select
    re_band_guit_text
    if ScreenElementExists id = re_band_guit_item
        re_band_guit_item :SE_SetProps menurow_txt_item_text = <text>
    endif
endscript

script re_band_bass_text
    re_band_name idx = ($re_band_bass_idx)
    FormatText textname = text w"Bassist:   %b" b = <name>
    return text = <text>
endscript

script re_band_bass_change dir = 1
    re_band_step idx = ($re_band_bass_idx) dir = <dir>
    Change re_band_bass_idx = <idx>
    Change re_band_bassist = <id>
    re_apply_band_members
    UI_SFX menustate = generic uitype = select
    re_band_bass_text
    if ScreenElementExists id = re_band_bass_item
        re_band_bass_item :SE_SetProps menurow_txt_item_text = <text>
    endif
endscript

script re_band_drum_text
    re_band_name idx = ($re_band_drum_idx)
    FormatText textname = text w"Drummer:   %b" b = <name>
    return text = <text>
endscript

script re_band_drum_change dir = 1
    re_band_step idx = ($re_band_drum_idx) dir = <dir>
    Change re_band_drum_idx = <idx>
    Change re_band_drummer = <id>
    re_apply_band_members
    UI_SFX menustate = generic uitype = select
    re_band_drum_text
    if ScreenElementExists id = re_band_drum_item
        re_band_drum_item :SE_SetProps menurow_txt_item_text = <text>
    endif
endscript

// Valor de un puesto de default_band para el perfil <id>. El juego acepta SavedBandMember (el de la partida)
// o la ESTRUCTURA del perfil; con el id suelto (GH_Rocker_Axel) el motor lo lee como estructura y se cierra
// (AV en sub_823990F0, target = id + 4) al arrancar la demo o al elegir rockero. Si el perfil no existe, se
// deja SavedBandMember (lo de siempre).
script re_band_member_value id = none
    if (<id> = none)
        return value = SavedBandMember
    endif
    CharacterProfileGetStruct name = <id>
    if GotParam profile_struct
        return value = <profile_struct>
    endif
    return value = SavedBandMember
endscript

// DESACTIVADO (re_band_force = 0): default_band solo admite SavedBandMember; con un perfil (id o estructura)
// el juego se cierra en la demo y al elegir rockero (AV en sub_823990F0, target = id + 4). La banda se elige
// en el menu normal del juego, que ya incluye a los personajes importados.
int re_band_force = 0

script re_apply_band_members
    if ($re_band_force = 0)
        return
    endif
    if ($re_band_vocalist != none)
        re_band_member_value id = ($re_band_vocalist)
        db = ($default_band)
        db = { (<db>) vocalist = <value> }
        Change default_band = <db>
    endif
    if ($re_band_drummer != none)
        re_band_member_value id = ($re_band_drummer)
        db = ($default_band)
        db = { (<db>) drummer = <value> }
        Change default_band = <db>
    endif
    if ($re_band_bassist != none)
        re_band_member_value id = ($re_band_bassist)
        db = ($default_band)
        db = { (<db>) bassist = <value> }
        Change default_band = <db>
    endif
    if ($re_band_guitarist != none)
        re_band_member_value id = ($re_band_guitarist)
        db = ($default_band)
        db = { (<db>) Guitarist = <value> }
        Change default_band = <db>
    endif
endscript

// lo llama re-wor una vez, al terminar de cargar los scripts (src/de/qb_bridge.cpp)
script re_register_ghwt_assets
    if ($re_ghwt_assets_registered = 1)
        return
    endif
    Change re_ghwt_assets_registered = 1
    if ScriptExists re_imported_register
        re_imported_register
        // re_imported_register anade las zonas a GHZones, pero el mapa "zones" de PakMan copia GHZones al
        // arrancar (memory_create_zone_maps), antes de que re-wor cargue estos scripts: sin rehacerlo,
        // SetPakManCurrentBlock no abre zones/<zona>.pak.xen y el escenario sale negro
        if ($re_zone_map_enable = 1)
            SpawnScriptNow re_rebuild_zone_map
        endif
    endif
    // re_register_imported_profiles
    re_apply_band_members
endscript

// El gestor de perfiles del juego copia Preset_Musician_Profiles_Locked al arrancar
// (register_initial_character_profiles), antes de que re-wor cargue estos scripts: anadir el perfil al
// array no basta, CharacterProfileGetStruct no lo encuentra y no sale en la lista de rockeros. Se registra
// aparte, como los "locked" del juego. Hay hueco: CharacterProfileInit reserva sitio para los perfiles de
// depuracion (Preset_Musician_Profiles_Debug), que el juego final no registra.
int re_imp_prof_state = 0
script re_register_imported_profiles
    Change re_imp_prof_state = 1
    if ScriptExists re_imported_profile_items
        re_imported_profile_items
    else
        return
    endif
    Change re_imp_prof_state = 2
    GetArraySize ($Preset_Musician_Profiles_Debug)
    room = <array_size>
    GetArraySize <items>
    if (<array_size> > 0)
        Change re_imp_prof_state = 3
        i = 0
        begin
            it = (<items> [ <i> ])
            if CharacterProfileExists name = (<it>.name)
            else
                if (<room> > 0)
                    // con profiles = <global> el gestor no lo registra; con Profile = <struct> si, pero se
                    // queda solo con parte de los campos (pierde allowed_parts): ver is_allowed_part
                    CharacterProfileRegister type = constant category = locked Profile = <it> character_id_callback = agora_character_id_callback
                    room = (<room> - 1)
                    Change re_imp_prof_state = 4
                endif
            endif
            i = (<i> + 1)
        repeat <array_size>
    endif
endscript

int re_rand_p1 = 0
int re_rand_p2 = 0
int re_rand_p3 = 0
int re_rand_p4 = 0

script re_ensure_random_custom_profile
    if CharacterProfileExists name = GH_Talent_random_custom
        return
    endif
    if NOT ScriptExists re_imported_profile_items
        return
    endif
    re_imported_profile_items
    GetArraySize <items>
    if (<array_size> = 0)
        return
    endif
    first = (<items> [ 0 ])
    prof = {
        name = GH_Talent_random_custom
        fullname = "Random Custom"
        blurb = "Random Custom"
        allowed_parts = [ bass drum guitar vocals ]
        preset_icon = photo_Eddie
        appearance = (<first>.appearance)
    }
    CharacterProfileRegister type = constant category = locked Profile = <prof> character_id_callback = agora_character_id_callback
endscript

script re_get_imported_band_list
    if GlobalExists name = re_native_band_ids
        GetArraySize ($re_native_band_ids)
        if (<array_size> > 0)
            return more_ids = ($re_native_band_ids) more_names = ($re_native_band_names)
        endif
    endif
    if ScriptExists re_imported_band_list
        re_imported_band_list
        return more_ids = <more_ids> more_names = <more_names>
    endif
    return more_ids = [ ] more_names = [ ]
endscript

script re_pick_random_char_id
    re_get_imported_band_list
    GetArraySize <more_ids>
    if (<array_size> = 0)
        return picked = none
    endif
    GetRandomValue name = idx a = 0 b = (<array_size> - 1) integer
    return picked = (<more_ids> [ <idx> ])
endscript

script re_set_rand_flag player = 1 val = 0
    switch <player>
        case 1
            Change re_rand_p1 = <val>
        case 2
            Change re_rand_p2 = <val>
        case 3
            Change re_rand_p3 = <val>
        case 4
            Change re_rand_p4 = <val>
    endswitch
endscript

script re_pick_random_custom_for_song
    if (($re_rand_p1) = 1)
        re_pick_random_char_id
        if NOT (<picked> = none)
            SetPlayerInfo 1 character_id = <picked> character_savegame = 0
        endif
    endif
    if (($re_rand_p2) = 1)
        re_pick_random_char_id
        if NOT (<picked> = none)
            SetPlayerInfo 2 character_id = <picked> character_savegame = 0
        endif
    endif
    if (($re_rand_p3) = 1)
        re_pick_random_char_id
        if NOT (<picked> = none)
            SetPlayerInfo 3 character_id = <picked> character_savegame = 0
        endif
    endif
    if (($re_rand_p4) = 1)
        re_pick_random_char_id
        if NOT (<picked> = none)
            SetPlayerInfo 4 character_id = <picked> character_savegame = 0
        endif
    endif
endscript

// true si id es un personaje importado (re_imported_band_list)
script re_is_imported_profile id = none
    if (<id> = GH_Talent_random_custom)
        return true
    endif
    re_get_imported_band_list
    if ArrayContains array = <more_ids> contains = <id>
        return true
    endif
    return false
endscript

int re_zone_map_rebuilt = 0
int re_zone_map_enable = 0

// Rehace el mapa de paks de zonas con GHZones ya ampliado. Hay que descargar la zona y esperar a que
// terminen las cargas: destruir el mapa con una zona cargada o en carga cierra el juego.
script re_rebuild_zone_map
    if ($re_zone_map_rebuilt = 1)
        return
    endif
    Change re_zone_map_rebuilt = 2
    if not ExistsPakManMap map = zones
        return
    endif
    Change re_zone_map_rebuilt = 3
    GetPakManCurrent map = zones
    prev = <pak>
    Change re_zone_map_rebuilt = 4
    SetPakManCurrentBlock map = zones pak = none
    Wait 30 gameframes
    BlockPendingPakManLoads map = zones
    DestroyPakManMap map = zones
    Wait 5 gameframes
    memory_create_zone_maps
    Change re_zone_map_rebuilt = 1
    if NOT (<prev> = none)
        SetPakManCurrentBlock map = zones pak = <prev>
    endif
endscript

script re_is_imported_venue venue = none
    if ScriptExists re_imported_is_venue
        if re_imported_is_venue venue = <venue>
            return true
        endif
    endif
    return false
endscript

// anade a list (lista de ids) los ids que no esten ya
script re_append_unique_ids list = [ ] ids = [ ]
    GetArraySize <ids>
    n = <array_size>
    if (<n> > 0)
        i = 0
        begin
            id = (<ids> [ <i> ])
            found = 0
            GetArraySize <list>
            if (<array_size> > 0)
                j = 0
                begin
                    if ((<list> [ <j> ]) = <id>)
                        found = 1
                        break
                    endif
                    j = (<j> + 1)
                repeat <array_size>
            endif
            if (<found> = 0)
                AddArrayElement array = <list> element = <id>
                list = <array>
            endif
            i = (<i> + 1)
        repeat <n>
    endif
    return array = <list>
endscript

// anade a list los perfiles de items que no esten ya (mismo name)
script re_append_unique_profiles list = [ ] items = [ ]
    GetArraySize <items>
    n = <array_size>
    if (<n> > 0)
        i = 0
        begin
            it = (<items> [ <i> ])
            it_name = (<it>.name)
            found = 0
            GetArraySize <list>
            if (<array_size> > 0)
                j = 0
                begin
                    e = (<list> [ <j> ])
                    if ((<e>.name) = <it_name>)
                        found = 1
                        break
                    endif
                    j = (<j> + 1)
                repeat <array_size>
            endif
            if (<found> = 0)
                AddArrayElement array = <list> element = <it>
                list = <array>
            endif
            i = (<i> + 1)
        repeat <n>
    endif
    return array = <list>
endscript

hook is_allowed_part get_fullname_of_character is_venue_unlocked band_lobby_build_select_venue_submenu quickplay_choose_random_venue band_lobby_build_select_rocker_submenu band_lobby_add_characters_to_menu band_lobby_select_rocker LS_SetupVenueLights lightshow_zone_init load_venue

// Los personajes importados valen para cualquier instrumento. El perfil registrado pierde allowed_parts
// (ver re_register_imported_profiles) y sin esto la lista de rockeros no los muestra.
script is_allowed_part
    if GotParam profile_struct
        if StructureContains structure = <profile_struct> name
            if re_is_imported_profile id = (<profile_struct>.name)
                return true
            endif
        endif
    endif
    if re_orig_is_allowed_part <...>
        return true
    endif
    return false
endscript

// nombre de los importados (el perfil registrado puede no conservar fullname)
script get_fullname_of_character
    if GotParam id
        if (<id> = GH_Talent_random_custom)
            return fullname = "Random Custom"
        endif
        if re_is_imported_profile id = <id>
            re_get_imported_band_list
            GetArraySize <more_ids>
            i = 0
            begin
                if ((<more_ids> [ <i> ]) = <id>)
                    return fullname = (<more_names> [ <i> ])
                endif
                i = (<i> + 1)
            repeat <array_size>
        endif
    endif
    re_orig_get_fullname_of_character <...>
    return fullname = <fullname>
endscript

// los escenarios importados siempre estan disponibles; los de WoR siguen las reglas del juego (carrera)
script is_venue_unlocked venue = none
    if re_is_imported_venue venue = <venue>
        return true
    endif
    if re_orig_is_venue_unlocked <...>
        return true
    endif
    return false
endscript

// los escenarios de otros juegos no traen el juego de luces de WoR: luz blanca y focos para que se vea
// la banda. Los de WoR no se tocan.
script lightshow_zone_init zone = none
    Change re_last_zone = <zone>
    re_orig_lightshow_zone_init <...>
    if re_is_imported_venue venue = <zone>
        LightShow_OverrideColor color = [ 255 255 255 ] time = 0.0
        LightShow_EnableSpotlights true
    endif
endscript

script LS_SetupVenueLights
    re_orig_LS_SetupVenueLights <...>
    if re_is_imported_venue venue = ($re_last_zone)
        LightShow_OverrideColor color = [ 255 255 255 ] time = 0.0
        LightShow_EnableSpotlights true
    endif
endscript

script band_lobby_build_select_venue_submenu
    re_register_ghwt_assets
    re_apply_band_members
    re_orig_band_lobby_build_select_venue_submenu <...>
endscript

script quickplay_choose_random_venue
    re_register_ghwt_assets
    re_apply_band_members
    re_orig_quickplay_choose_random_venue <...>
endscript

script band_lobby_build_select_rocker_submenu
    re_register_ghwt_assets
    // re_register_imported_profiles
    re_apply_band_members
    re_orig_band_lobby_build_select_rocker_submenu <...>
endscript

script band_lobby_add_characters_to_menu
    re_register_ghwt_assets
    re_apply_band_members
    re_ensure_random_custom_profile
    // El original devuelve focus_index, menu_index y array (las filas del menu): hay que devolverlas o
    // la lista de rockeros sale vacia. profile_list (de CharacterProfileGetList) no se modifica:
    // anadirle ids con AddArrayElement cerraba el juego (AV en sub_823990F0). Los importados se anaden
    // con una segunda llamada al original con su propia lista.
    re_orig_band_lobby_add_characters_to_menu <...>
    if GotParam profile_list
        if NOT GotParam band_leader_character_grab
            if CharacterProfileExists name = GH_Talent_random_custom
                rand_ids = [ GH_Talent_random_custom ]
                if re_ids_missing list = <profile_list> ids = <rand_ids>
                    re_orig_band_lobby_add_characters_to_menu <...> profile_list = <rand_ids> focus_index = <focus_index> menu_index = <menu_index> array = <array>
                endif
            endif
            re_get_imported_band_list
            GetArraySize <more_ids>
            if (<array_size> > 0)
                if re_ids_missing list = <profile_list> ids = <more_ids>
                    re_orig_band_lobby_add_characters_to_menu <...> profile_list = <more_ids> focus_index = <focus_index> menu_index = <menu_index> array = <array>
                endif
            endif
        endif
    endif
    return focus_index = <focus_index> menu_index = <menu_index> array = <array>
endscript

// true si ninguno de los ids esta ya en list (solo se lee list)
script re_ids_missing list = [ ] ids = [ ]
    GetArraySize <ids>
    n = <array_size>
    if (<n> = 0)
        return false
    endif
    GetArraySize <list>
    m = <array_size>
    if (<m> > 0)
        i = 0
        begin
            id = (<ids> [ <i> ])
            j = 0
            begin
                if ((<list> [ <j> ]) = <id>)
                    return false
                endif
                j = (<j> + 1)
            repeat <m>
            i = (<i> + 1)
        repeat <n>
    endif
    return true
endscript

script band_lobby_select_rocker
    KillSpawnedScript name = re_lobby_rocker_apply
    SpawnScriptNow re_lobby_rocker_apply params = { <...> }
endscript

script re_lobby_rocker_apply
    Wait 15 gameframes
    target_p = 1
    if GotParam player
        target_p = <player>
    elseif GotParam submenu_index
        FormatText checksumname = sm_data "band_lobby_submenu_data_%i" i = <submenu_index>
        if GlobalExists name = <sm_data>
            target_p = ($<sm_data>.player)
        endif
    endif
    if GotParam character_id
        if (<character_id> = GH_Talent_random_custom)
            re_set_rand_flag player = <target_p> val = 1
            re_pick_random_char_id
            if NOT (<picked> = none)
                re_orig_band_lobby_select_rocker <...> character_id = <picked>
                return
            endif
        else
            re_set_rand_flag player = <target_p> val = 0
        endif
    endif
    re_orig_band_lobby_select_rocker <...>
endscript

script load_venue
    re_pick_random_custom_for_song
    re_orig_load_venue <...>
endscript
