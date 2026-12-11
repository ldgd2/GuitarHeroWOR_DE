# Canciones: formato de carpeta

Cada canción es una carpeta. Da igual de qué juego venga: todas son iguales. El juego las lee al arrancar; no hay que
instalar ni registrar nada.

```
mods/songs/
  <juego>/                      world_tour, smash_hits, customs... (solo para ordenar; el nombre es libre)
    <cancion>/
      <cancion>.toml            ficha: título, artista...
      data/
        <id>_song.pak.xen       notas, animaciones, cámaras y letra
        <id>_1.fsb.xen          audio: batería
        <id>_2.fsb.xen          audio: guitarra, bajo y voz
        <id>_3.fsb.xen          audio: resto y público
        <id>_preview.fsb.xen    audio: fragmento del menú
        models/                 (opcional) modelos 3D propios
          dragon.mdl
          dragon.tex
          data.q                qué hace cada modelo: cuándo sale, dónde, cómo se mueve y gira
      shader/                   (opcional) un .hlsl: efecto de imagen propio de la canción
      venue/                    (reservada, todavía no funciona; ver abajo)
```

Para empezar, copia `_plantilla/`. Las carpetas que empiezan por `_` no se cargan.

## La ficha

```toml
format = 1                      # versión de este formato
id = "mi_cancion"               # nombre interno: minúsculas sin acentos, números y _. Es el de los archivos de data/
title = "Mi canción"
artist = "Mi grupo"
year = 2026
duration = 215                  # segundos
game = "Guitar Hero World Tour" # opcional: su apartado y su icono en la lista; sin él va a Custom
genre = "rock"                  # opcional
singer = "female"               # opcional: male o female
author = "quién hizo el mod"    # opcional
description = "..."             # opcional

[difficulty]                    # opcional, de 1 a 10
guitar = 6
bass = 4
vocals = 5
drums = 7
band = 6
```

`game` decide el apartado de la canción en la lista. Los nombres conocidos, con su icono, están en `icon/juegos.toml`, junto
al juego; un nombre que no esté ahí crea un apartado nuevo con el icono de Custom.

Obligatorios: `format`, `id`, `title`, `duration`, el `.pak` y los cuatro `.fsb`. El `id` no se puede repetir ni cambiar
después: la partida guarda los récords con él.

Géneros: modern rock, classic rock, metal, alternative, grunge, speed metal, nu metal, death metal, hard rock, southern
rock, rock, blues rock, pop rock, punk, indie rock, pop punk, glam rock, prog rock, industrial.

## La partida guardada

Puedes añadir y quitar canciones: la partida se sigue cargando. Las canciones nuevas empiezan sin récords. Los récords de
las que quites se quedan guardados y vuelven si las pones otra vez con el mismo id.

Caben récords de 4096 canciones, contando las del juego y las que hayas quitado. Cuando la lista cambia, el juego copia
antes la partida en `user_backups/`, junto al .exe.

## Modelos 3D: `data/models/`

Cada modelo son dos archivos con el mismo nombre, `.mdl` (malla) y `.tex` (textura). Se sacan de un `.obj`:

```
python tools/obj_a_wor.py dragon.obj -o RUTA_DE_LA_CANCION/data/models
```

También se pueden poner desde DE Studio o desde Blender (addon WoR Bridge); esos van dentro del `.pak` y no necesitan
`data.q`.

`data.q` dice qué hace cada cosa. Una orden por línea, con `nombre = valor`; `//` y `#` son comentarios. Segundos de la
canción, metros del escenario (Y arriba) y grados.

```
// un dragón que aparece en el segundo 10, va a la derecha y gira sin parar
model     name = dragon  file = 'dragon'  t = 10  dur = 20  pos = (0, 0, 2)  rot = (0, 180, 0)
move      name = dragon  t = 14  pos = (3, 2, 2)  rot = (0, 90, 0)
move      name = dragon  t = 18  pos = (0, 0, 2)
spin      name = dragon  axis = y  speed = 90

particles asset = 'gp_fx_fireplume_01'  t = 12  dur = 4  pos = (2, 0, 0)
light     t = 12  dur = 4  pos = (0, 6, 0)  color = (1, 0.2, 0.1)  range = 10  radius = 1.5
fx        type = flash  t = 30  dur = 0.5  amount = 1
```

| Orden | Qué hace | Parámetros |
|---|---|---|
| `model` | pone un modelo | `file` (de `models/`) o `asset` (uno del juego), `t`, `dur`, `pos`, `rot`, `name` |
| `move` | lo lleva a otro sitio en el instante `t` | `name`, `t`, `pos`, `rot` |
| `spin` | lo hace girar todo el rato | `name`, `axis` (x, y o z), `speed` (grados por segundo) |
| `particles` | fuego, humo... del juego | `asset`, `t`, `dur`, `pos` |
| `light` | un foco | `t`, `dur`, `pos`, `color`, `range`, `radius`, `type` |
| `fx` | efecto de imagen o de cámara | `type`, `t`, `dur`, `amount` y los del efecto |

Los `fx` son los de DE Studio: `flash`, `strobe`, `lightning`, `flicker`, `vignette`, `blur`, `focus`, `letterbox`,
`shake`, `handheld`, `dutch`, `zoompunch`, `vertigo`, `fadein`, `fadeout`, `blackout`... (lista completa en
`DEStudio/web/src/camera/presets.js`).

Sin `dur`, dura hasta el final. Los cambios en `data.q` se ven al reiniciar el juego; con `live_reload` (más abajo),
en unos segundos. Añadir un modelo nuevo necesita reiniciar siempre. Los errores salen en `re_wor_trace.log` con la línea.

### Filtros de otros juegos (`mods/postfx/`)

Los perfiles de post-proceso de Smash Hits y World Tour que Warriors of Rock no tiene (blanco y negro con grano,
sepia, manchas y rayas de película, turquesa y rosa...) están en `mods/postfx/<juego>.toml`. Cada tabla es un filtro y
se usa como cualquier `fx`, con su nombre:

```
fx        type = sh_metal_bw_grainy  t = 30  dur = 12  amount = 1
```

En el `.edfx` de DE Studio es igual (`fx sh_metal_inkblotch <ms> <duración> <intensidad>`) y se anima con `fk`. Las
canciones convertidas de Metallica o Smash Hits que llaman a los scripts `TOD_Proxim_Apply_*` (p. ej.
`TOD_Proxim_Apply_BW_Grainy`) también funcionan: cada script pone su filtro y `TOD_Proxim_Remove_MetallicaFX` lo
quita. Para sacar los de otro juego: `gh_suite convert shaders RUTA_DEL_JUEGO`.

## Shader: `shader/*.hlsl`

Un solo archivo con esta función. Se aplica a la imagen del escenario (no al traste) mientras suena la canción:

```hlsl
// col = color del escenario, uv = 0..1. g_res.z = segundo de la canción
float3 SongImage(float3 col, float2 uv) {
  float g = dot(col, float3(0.3, 0.59, 0.11));
  return lerp(col, g.xxx, 0.5 + 0.5 * sin(g_res.z));
}
```

Se pueden usar `Sample(uv)`, `hash(...)` y `hsv(h)`, de `sandbox/sandbox.hlsl`. Se recarga al guardar. Solo funciona con
Direct3D 12.

## Escenario propio: `venue/`

Reservada: **el juego todavía no la lee.** Warriors of Rock se cierra al arrancar si se registra una zona más de las que ya
caben en su tabla, así que no basta con copiar el escenario. Los escenarios importados (`mods/venues/`) sí funcionan y se
eligen en el menú.

## Convertir canciones

| Origen | Orden |
|---|---|
| World Tour, Smash Hits, Metallica, Van Halen (Xbox 360) | `python tools/convert_ghwt.py --src RUTA/DATA` |
| Personalizada de GHWT: Definitive Edition | suelta su carpeta aquí, en `mods/songs/`, y abre el juego con `run_game.bat` |
| DLC oficiales de Warriors of Rock | `python tools/convert_wor_dlc.py CARPETA_DE_LOS_DLC` → `GH_WOR_DLC/` |
| Canción nueva | DE Studio |

Probados con su disco: World Tour y Smash Hits. Metallica y Van Halen usan los mismos formatos, pero no se han probado.

## Cuándo se leen

Todo se lee una vez, al abrir el juego. Si añades o cambias una canción o un efecto con el juego abierto, ciérralo y vuelve a
abrirlo. Para editar efectos viendo los cambios al guardar, activa `live_reload` en `[dev]` de `re_wor_de.toml` (o la casilla
de la pestaña Motor); mientras esté activo puede haber tirones.

## Si una canción no sale

Mira `re_wor_trace.log` y busca `[Canciones]`: dice qué carpeta no se carga y por qué.
