# `gh_suite` — Suite Modular y Polimórfica para Motores Guitar Hero y DJ Hero

Paquete unificado en `tools/gh_suite/` que organiza lectura, extracción, inspección y conversión de recursos por **capas de responsabilidad** y **herencia por familia de motor**, evitando código duplicado entre juegos que comparten motor.

---

## 1. Estructura general por capas

```text
tools/gh_suite/
├── pyproject.toml
├── README.md
├── gh_suite/
│   ├── containers/            # Lectores de contenedores binarios
│   │   ├── neversoft/         # pak/pab/chnk (wor_pak), snp, cas, fsb/crypto, Xbox 360 GOD
│   │   └── freestyle/         # FSAR (.FAR) y FSG-FILE-SYSTEM (DISC0.IMG.part*)
│   ├── formats/               # Decodificadores y formatos de datos
│   │   ├── qb/                # Scripts/tablas QB y registro de paquetes de canción
│   │   ├── audio/             # Análisis RMS / audio
│   │   ├── graphics/          # Escenas .scn, texturas .tex/.img, modelos .mdl/.obj, Granny2 .gr2
│   │   ├── charts/            # MIDI, notas WT y notas WoR
│   │   ├── animation/         # .ska, .ske, cámaras, luces, clips y tablas data/*.json
│   │   ├── manifests/         # XML de DJ Hero (DJList, EnvList, SamplePackList) y metadata GHWT
│   │   ├── textures/          # Texturas .img Xbox 360 (DXT1/DXT5 -> PNG)
│   │   ├── freestyle_ui/      # Escenas .msb (FSG*), entidades .cent y mundos .wld
│   │   ├── shaders/           # Tablas .psl/.vsl de DJ Hero y wrapper de xenos2hlsl
│   │   └── ui_script/         # Lenguaje/compilador y VM de interfaces (.py -> .wuib)
│   ├── engines/               # Jerarquía polimórfica de motores y lógica específica
│   │   ├── base.py            # EngineAdapter (ABC), EngineCapabilities y EngineRegistry
│   │   ├── neversoft/
│   │   │   ├── gh3/           # GH3Engine -> GHAerosmithEngine (+ battle importer)
│   │   │   ├── world_tour/    # WorldTourEngine -> SmashHits, VanHalen, Metallica (+ ui/)
│   │   │   └── gh5/           # GH5Engine(WorldTourEngine) -> BandHero, WarriorsOfRock
│   │   └── freestyle/         # DJHeroEngine -> DJHero2Engine (+ domains/{skins,venues,interfaces})
│   ├── importing/             # Casos de uso de inspección y listado por dominio
│   ├── exporting/             # Exportación de texturas PNG y paquetes
│   ├── converting/            # Orquestación de conversión hacia Warriors of Rock DE + cli/
│   └── cli/                   # CLI unificado (`python -m gh_suite`)
└── tests/                     # Pruebas de jerarquía, decodificadores, canciones, wt_ui y ui_script
```

---

## 2. Herencia y polimorfismo de motores (`engines/`)

Cada juego hereda de su motor padre y solo sobreescribe lo que realmente cambia en esa versión del motor:

```text
EngineAdapter (base.py)
├── GH3Engine                          # GOD / XDVDFS, battle assets, list_songs()
│   └── GHAerosmithEngine
├── WorldTourEngine                    # Canciones WT, list_venues(), UI heredable (ui/)
│   ├── SmashHitsEngine
│   ├── VanHalenEngine
│   ├── MetallicaEngine
│   └── GH5Engine                      # Hereda UI/venues de WorldTourEngine; usa gh5_song
│       ├── BandHeroEngine
│       └── WarriorsOfRockEngine       # Canciones/DLC WoR + compile_wui_script()
└── DJHeroEngine                       # .FAR (FSAR), XML, skins/venues/UI -> PNG
    └── DJHero2Engine                  # Hereda catálogo/exportación; lee desde DISC0.IMG.part*
```

### Cómo se resuelve un juego automáticamente
`EngineRegistry.detect(ruta)` evalúa primero los motores hijos más específicos y después los padres, devolviendo la instancia adecuada sin cadenas `if/elif` fuera del registro.

---

## 3. Comandos CLI (`python -m gh_suite`)

Configura `PYTHONPATH`:

```powershell
$env:PYTHONPATH = "tools/gh_suite"
```

| Comando | Qué hace | Ejemplo |
|---|---|---|
| `engines` | Lista los 11 motores registrados y su clase padre | `python -m gh_suite engines` |
| `inspect <ruta>` | Detecta el motor y muestra un resumen técnico | `python -m gh_suite inspect "C:\Users\ldgd2\Downloads\GH\DJ Hero 2"` |
| `inspect-asset <archivo>` | Lee cabeceras `.gr2`, `.msb`, `.cent`, `.wld`, `.psl`, `.vsl`, `.img` | `python -m gh_suite inspect-asset deck01.msb` |
| `import <dominio> <ruta>` | Lista `songs`, `venues`, `skins` o `ui` | `python -m gh_suite import venues "re-wor/assets"` |
| `export <dominio> <ruta> <pkg>` | Exporta texturas PNG de `ui`, `skins` o `venues` | `python -m gh_suite export skins "C:\...\DJ Hero" Deck01Skin01 --out out` |
| `convert <songs\|ui> <ruta>` | Convierte canciones o interfaces hacia WoR DE | `python -m gh_suite convert ui "RUTA_GHWT" --inventory` |
| `themes` | Lista fichas de interfaz disponibles en `world_tour/ui/juegos/` | `python -m gh_suite themes` |
| `ui <compile\|disassemble\|api>` | Compila/desensambla scripts `.py` → `.wuib` o imprime API | `python -m gh_suite ui api` |

---

## 4. Pruebas

```powershell
$env:PYTHONPATH = "tools/gh_suite"
python -m pytest tools/gh_suite/tests -q
```

Cubre:
- Jerarquía e identidad de métodos heredados (`test_engine_hierarchy.py`)
- Decodificadores `.gr2`, `.msb`, `.cent`, `.wld`, `.psl` y `list_venues` (`test_asset_decoders.py`)
- Compilación y conversión de UI (`test_wt_ui.py`)
- Paquetes y conversión de canciones (`tests/songs/`)
- Compilador y conformidad Python/JS de `ui_script` (`tests/ui_script/`)
