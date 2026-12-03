// Pantalla de carga de World Tour: su video (el cuaderno que se abre y se llena de pegatinas), un consejo escrito en la
// etiqueta y "Cargando". El video lo reproduce el motor (bink) desde los scripts, como hacia World Tour.
//
// No se usa el hilo de carga de WoR (DisplayLoadingScreen): con el disco 2D a veces no se quitaba al terminar y la
// carga no acababa nunca (2026-12-03). Por eso a create_loading_screen se le pide el tipo "empty": WoR lleva las cuentas
// (is_changing_levels, g_in_loading_screen) y lo que se ve lo pone este archivo.

int re_wt_loading = 1            // 0 = pantalla de carga de WoR
int re_wt_loading_on = 0         // 1 = hay una nuestra puesta
int re_wt_loading_busy = 0       // 1 = el video esta en memoria
int re_wt_loading_last = -1      // para no repetir consejo dos veces seguidas

hook create_loading_screen destroy_loading_screen

script create_loading_screen loading_screen_type = static
    if ($re_wt_loading = 0)
        re_orig_create_loading_screen <...>
        return
    endif
    if NOT (<loading_screen_type> = static)
        re_orig_create_loading_screen <...>
        return
    endif
    if (($is_changing_levels = 1) or ($g_in_loading_screen = 1))
        re_orig_create_loading_screen <...>
        return
    endif
    re_orig_create_loading_screen <...> loading_screen_type = empty
    re_wt_loading_show
endscript

script destroy_loading_screen
    re_wt_loading_hide
    re_orig_destroy_loading_screen <...>
endscript

script re_wt_loading_show
    re_wt_loading_hide
    Change re_wt_loading_on = 1
    // Sin 3D mientras se cambia de escenario, como con la pantalla de WoR: si no, se dibujaba el que se estaba
    // descargando y el juego se cerraba (sub_825EEEF8, sub_8254ABC8 y sub_822D8500, 2026-12-03)
    PushDisableRendering context = re_wt_loading type = unchecked
    // por debajo del video (200000): tapa el juego mientras el video entra en memoria
    CreateScreenElement {
        type = SpriteElement
        parent = root_window
        id = re_wt_load_back
        texture = white
        rgba = [ 0 0 0 255 ]
        dims = (1280.0, 720.0)
        pos = (640.0, 360.0)
        just = [ center center ]
        z_priority = 199000
    }
    CreateScreenElement {
        type = ContainerElement
        parent = root_window
        id = re_wt_load_front
        dims = (1280.0, 720.0)
        pos = (0.0, 0.0)
        just = [ left top ]
        z_priority = 500000
        alpha = 0.0
    }
    re_wt_loading_texts
    SpawnScriptNow re_wt_loading_play
endscript

// textos: "Cargando" es el de WoR; los consejos no los tiene y van en el tema en los cinco idiomas (re_lang_boot)
script re_wt_loading_texts
    font = fontgrid_text_a6
    font_foot = fontgrid_text_a8
    if ($re_wt_fonts_loaded = 0)
        font = fontgrid_title_a1
        font_foot = fontgrid_title_a1
    endif
    re_wt_loading_tips
    GetArraySize <tips>
    GetRandomValue name = i a = 0 b = (<array_size> - 1) integer
    if (<i> = $re_wt_loading_last)
        i = (<i> + 1)
        if (<i> = <array_size>)
            i = 0
        endif
    endif
    Change re_wt_loading_last = <i>
    FormatText textname = text "%t" t = (<tips> [ <i> ])
    CreateScreenElement {
        type = TextBlockElement
        parent = re_wt_load_front
        font = <font>
        text = <text>
        rgba = @carga.color@
        dims = @carga.tam@
        pos = @carga.pos@
        just = [ left top ]
        internal_just = [ center center ]
        internal_scale = @carga.escala@
        fit_width = wrap
        fit_height = #0x044f94fb   // scale down if larger
        line_spacing = 0.8
    }
    CreateScreenElement {
        type = TextBlockElement
        parent = re_wt_load_front
        font = <font_foot>
        text = qs(0xfab8f6e7)
        rgba = [ 0 0 0 215 ]
        dims = @carga.tam_pie@
        pos = @carga.pos_pie@
        just = [ left top ]
        internal_just = [ center center ]
        internal_scale = @carga.escala_pie@
    }
endscript

// Nunca hay dos a la vez (una carga puede empezar nada mas acabar otra): la segunda espera a que la primera suelte la
// memoria del video.
script re_wt_loading_play
    SetScriptCannotPause
    begin
        if ($re_wt_loading_busy = 0)
            break
        endif
        Wait 1 gameframe ignoreslomo
    repeat
    if ($re_wt_loading_on = 0)
        return
    endif
    Change re_wt_loading_busy = 1
    KillAllMovies
    FreeMovieBuffer buffer_slot = 0
    MemPushContext heap_bink
    AllocateMovieBuffer buffer_slot = 0 movie = "@carga.pelicula@"
    MemPopContext
    LoadMovieIntoBufferAsync buffer_slot = 0 movie = "@carga.pelicula@"
    begin
        if IsMovieInBuffer movie = "@carga.pelicula@"
            break
        endif
        Wait 1 gameframe ignoreslomo
    repeat 600
    if ($re_wt_loading_on = 1)
        // sin bucle: al acabar se queda en el ultimo fotograma, como en World Tour
        PlayMovie buffer_slot = 0 textureslot = 2 texturepri = 200000 no_looping
        Wait @carga.texto_s@ seconds ignoreslomo
        if ScreenElementExists id = re_wt_load_front
            re_wt_load_front :SE_SetProps alpha = 1.0 time = 0.2
        endif
        begin
            if ($re_wt_loading_on = 0)
                break
            endif
            Wait 1 gameframe ignoreslomo
        repeat
        KillMovie textureslot = 2
        Wait 2 gameframes ignoreslomo
    endif
    FreeMovieBuffer buffer_slot = 0
    Change re_wt_loading_busy = 0
endscript

script re_wt_loading_hide
    if ($re_wt_loading_on = 1)
        PopDisableRendering context = re_wt_loading type = unchecked delay = 4
    endif
    Change re_wt_loading_on = 0
    if ScreenElementExists id = re_wt_load_back
        DestroyScreenElement id = re_wt_load_back
    endif
    if ScreenElementExists id = re_wt_load_front
        DestroyScreenElement id = re_wt_load_front
    endif
endscript

// consejos en cada idioma (los pone carga.py)
@carga.guion@
