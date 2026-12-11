// Options > Controls de re-wor (re-wor/qb/controls.q) con los colores y letras de este juego ([controles] de su ficha).
// controls.q dibuja su panel pidiendo los colores a re_ctl_estilo; aqui se envuelve y se dan los nuestros.

hook re_ctl_estilo

script re_ctl_estilo
    re_wt_load_fonts
    return fondo = @controles.fondo@ fondo_alpha = @controles.fondo_alpha@ acento = @controles.acento@ panel = @controles.panel@ texto = @controles.texto@ texto2 = @controles.texto2@ gris = @controles.gris@ foco_texto = @controles.foco_texto@ foco_sub = @controles.foco_sub@ letra_titulo = @controles.letra_titulo@ letra = @controles.letra@
endscript
