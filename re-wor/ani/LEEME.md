# ani/: la animación común de World Tour

Aquí va **solo** lo que las canciones de World Tour comparten y no llevan dentro. Lo que una canción trae en su `.pak` no
se repite aquí.

La usan los conversores para pasar canciones a Warriors of Rock con sus movimientos y cámaras reales. El juego no la lee al
jugar. Va en la versión publicada para que nadie tenga que extraer nada.

| Archivo de `wt/` | Contenido |
|---|---|
| `clips.json` | qué hace cada clip de banda: músicos, animación, dónde va cada mano, punto de partida y cámaras |
| `comunes/` | animaciones que piden las canciones y no viajan con ellas |
| `esqueletos/` | los dos esqueletos: músico y baterista |
| `indice.json` | clave de cada animación → archivo |
| `juego.json` | versión y recuento |

Smash Hits, Metallica y Van Halen no tienen carpeta: sus canciones se leen enteras de su disco al convertirlas. Si una
canción personalizada usa el clip de otra canción del disco, se lee de esa canción ya instalada en
`mods/songs/world_tour/`.

## Rehacerla

```
python tools/extraer_anim.py --src "RUTA/DATA"      (DATA del World Tour de Xbox 360)
```

El contenido sale de tu copia del juego y no se sube al repositorio (solo este archivo).

## Herramientas

- Convertir un juego entero: `python tools/convert_ghwt.py --src DATA`
- Rehacer las canciones instaladas sin tocar la lista ni la partida: `python tools/regenerar_canciones.py --src DATA`
  (`--prueba` no escribe nada)
- Medir brazos estirados, clips cortados y cámaras sin abrir el juego:
  `python tools/wtde2wor/revisa_anim.py re-wor/mods/songs --patron "wt_*"`

| Archivo de `tools/wtde2wor/` | Qué adapta |
|---|---|
| `anim_origen.py` | extrae y lee esta carpeta |
| `wt_clipdefs.py` | clips y manos (guitarra, mástil o sueltas) |
| `ska_bateria.py` | baterista: las baquetas cuelgan de otro sitio en WoR |
| `band_loops.py` | bucles de guitarra, bajo y voz (cantando / sin cantar) |
| `camaras_wt.py` | cortes de cámara en las dos pistas de WoR |
| `lista_juego.py` | título, artista, año, género y cantante de la lista del juego |
| `song_package.py` | lee y escribe la carpeta de una canción |
| `pose.py`, `revisa_anim.py` | cálculo de poses y verificador |
