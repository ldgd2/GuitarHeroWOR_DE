# Interfaces de la familia de World Tour sobre Warriors of Rock

World Tour, Metallica, Smash Hits y Van Halen comparten motor, formatos y casi todos los nombres. Esta herramienta saca
la interfaz de la copia que tengas de cualquiera de ellos y la pone sobre WoR, que conserva su lógica: opciones, saltos,
guardado. No incluye nada de los juegos.

## Hacer un tema

Hace falta la versión de **Xbox 360** ya extraída (archivos `.xen`, carpeta `DATA/COMPRESSED`).

```
python tools/port_gh_ui.py --data "<carpeta del juego>" --inventario          # qué tiene y qué le falta; no escribe
python tools/port_gh_ui.py --data "<Metallica>" --base "<World Tour>"         # hace el tema
```

- El juego se reconoce por sus escenarios; si no, `--juego metallica|smash_hits|van_halen|world_tour`.
- `--base` es de donde sale lo que el juego no tenga. Sin ella, la pantalla a la que le falte algo se queda como en WoR.
- `--piezas sala lista ...` hace solo esas pantallas.
- El tema va a `re-wor/assets/data/pak/mods/ui/<tema>` y se instala al abrir con `run_game.bat`. Puede haber varios
  instalados: en el juego, Options > Visual elige de cuál salen los menús, el HUD y la lista de canciones (por defecto,
  Warriors of Rock) y se aplica al reiniciar. Dentro, `LEEME.txt` dice de dónde salió cada cosa.

## Estado

| Juego | Estado |
|---|---|
| World Tour | Probado en el juego |
| Smash Hits | Hecho con su disco, sin tomar nada de World Tour. Vistos en el juego: menú principal y Camerino, lista con iconos, sala, elegir personaje, carga, pausa, fallo, resultados y HUD de un jugador. Sin ver: HUD de banda, galería, vídeos, marcadores y ayuda |
| Metallica, Van Halen | Sin probar con sus archivos. Las fichas salen de las listas de nombres del SDK y la herramienta se ha probado simulando lo que les falta |

## Partes y prefijos

- Cada pieza lleva su `parte` (`menus`, `hud` o `setlist`). `mod.toml` apunta en `[interfaz]` qué archivo es de cada una;
  lo que no está en ninguna lista va con `menus`, y `comun` se carga con cualquiera. re-wor filtra con `ModInfo::Uses`.
- Para que dos temas convivan, cada juego tiene su `prefijo`: `wt_frontend` pasa a ser `ghm_frontend`, `re_wt_hud` a
  `re_ghm_hud`, etc. Lo hace `piezas.py` al escribir; en el código todo se sigue llamando `wt_*`.
- `wt_comun.q` no puede envolver (`hook`) nada de WoR: solo un tema puede envolver cada script.

## Reglas que cierran el juego si se olvidan

- Pantalla de carga propia: con el 3D parado (`PushDisableRendering`). Si no, se dibuja el escenario que se descarga.
- `script x = $global` pasa una referencia: para guardarla en otra global, copiarla antes a una variable local.

## Cómo está hecho

| Archivo | Qué es |
|---|---|
| `juegos/<id>.toml` | Ficha del juego: nombre, textos, cámaras, escenario y `[nombres]` (nombre de WT = nombre en ese juego). Hereda de `world_tour` |
| `juego.py` | Busca una imagen, fuente, plantilla o escenario por su nombre de World Tour: en el juego y, si no está, en la base. Si no aparece, `Falta` |
| `piezas.py` | Cada pantalla es una pieza independiente con sus archivos, su script y sus interruptores. Si le falta algo, solo se cae ella |
| `descs.py` | Edita las plantillas `uidesc_*` de WoR. `SCREENS` dice qué pak, qué plantillas y qué imágenes |
| `carga.py`, `wt_loading.q` | Pantalla de carga: el vídeo del juego (`loading_flipbook`) y sus consejos en los cinco idiomas. No usa el hilo de carga de WoR: con un disco 2D propio a veces no se quitaba |
| `ICONOS` en `piezas.py` | Iconos de `ui_shared` que se cambian en su sitio. El archivo no puede crecer ni un byte: solo entran imágenes del mismo tamaño o menores |
| `zona.py` | Convierte el escenario 3D del menú |
| `wt_*.q` | Scripts. Los datos del juego van como `@camaras.sala.pos@` y se rellenan con la ficha |
| `contrato.json` | Propiedades de las plantillas que usan los scripts (se genera solo). Si la de un juego no las tiene, se usa la de la base |
| `tests/test_juegos.py` | World Tour y Smash Hits con sus discos (`GHWT_DATA`, `GHSH_DATA`) y los demás simulados |

### Un juego con aspecto propio

Si no basta con la ficha, el juego tiene carpeta: `juegos/<id>/` (ejemplo: `juegos/smash_hits/`).

- `estilo.py`: sus plantillas (`SCREENS`, `WT_DESCS`...). Opcionales: `PIEZAS`, `NO_USA`, `hud_desc()` y `wt_desc()`.
- `wt_*.q` y `frontend/*.txt`: sustituyen a los compartidos del mismo nombre.

Medidas, al escribir plantillas: la `pos` de la raíz se **suma** a la que se da al crearla, y el hijo de un `TextBlock` se
coloca desde la esquina de arriba a la izquierda del texto, aunque lleve `pos_anchor`.

Si en un escenario faltan mallas y se ve el fondo rosa, su material usa una plantilla que WoR no tiene: se pone la
equivalente en `TPL_ALIAS` de `tools/wtde2wor/gh_scene.py`.

### Lo que Smash Hits hace y World Tour no

Los scripts compartidos llevan huecos (`@seccion.clave@`) que en `world_tour.toml` están vacíos: así World Tour sale igual
byte a byte. Smash Hits los rellena desde su ficha:

- **Iconos en la lista** (`[iconos]`, `wt_lista_iconos.q`): la canción elegida enseña el icono de su juego. Primero, las
  de Smash Hits por el juego que les da su disco; luego las de WoR y las importadas, por el `game` de su paquete. Si el
  juego no está en `[iconos]`, sale el logotipo genérico. Para otro juego, una línea más ahí.
- **Banda en la sala** (`[sala]`, `wt_sala_columna.q`): cada músico se mantiene de frente sobre su columna, y la que se
  está eligiendo o configurando lleva marco dorado y flecha.
- **Carga que no se para** (`carga.py`, `animacion()`): al cambiar de escenario hay que apagar el dibujado y el vídeo se
  congela unos 2 s. El tema trae en `carga/` los trozos del vídeo que se mueven y el ejecutable
  (`re-wor/src/de/loading_anim.cpp`) los repite encima hasta que sale la canción. Solo sirve con vídeos que son un bucle
  corto, y para hacer el tema hace falta OpenCV (`pip install opencv-python`); sin él, se congela como antes.

### Añadir un juego

1. Una ficha en `juegos/` con `hereda = "world_tour"`, `tema` y `reconocer` (escenarios que solo tiene él).
2. `--inventario`: lista lo que falta y lo que se le parece. Los equivalentes van en `[nombres]`.

### Añadir una pantalla

1. Una función en `descs.py` que cambie las plantillas y su línea en `SCREENS`.
2. Una línea en `PIEZAS` (`piezas.py`).

Reglas que cuestan un cierre del juego: los nodos de una plantilla no se borran ni se reordenan (se esconden con
`gone()`); una imagen no puede ir con el mismo nombre en dos paks de pantalla; `ui_shared` no puede crecer.
