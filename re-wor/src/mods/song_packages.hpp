#pragma once
// Canciones en carpeta: mods/songs/<juego>/<cancion>/ (formato descrito en mods/songs/LEEME.md)
//   <cancion>.toml      ficha (id, titulo, artista...)
//   data/               <id>_song.pak.xen, <id>_1/_2/_3/_preview.fsb.xen y, si se quiere, *.edfx
//   data/models/        modelos 3D propios: <nombre>.mdl (o .skin) + <nombre>.tex
//   data/models/data.q  que hace cada modelo: cuando sale, donde, como se mueve y gira (tambien vale data/data.q)
//   shader/*.hlsl       pasada de imagen propia mientras suena la cancion
//
// Al arrancar, el juego lee las fichas y mete en su lista (qb.pab y textos qs) las canciones que falten. Nunca quita
// ni reordena las que ya estan: la partida guarda un registro por cancion.
// Sin dependencias del motor: tools/song_packages_test lo prueba fuera del juego.
#include <cstdint>
#include <filesystem>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "mods/game_icons.hpp"
#include "mods/virtual_cas.hpp"

namespace re_wor::mods {

struct SongPackage {
  std::string id, title, artist, game, genre, singer;
  int year = 0, duration = 0;
  std::map<std::string, int> difficulty;               // guitar, bass, vocals, drums, band
  std::filesystem::path dir;
  std::vector<std::string> errors;                     // por que no se carga (vacio = bien)
  std::vector<std::pair<std::string, std::filesystem::path>> files;   // ruta en el juego (con /) -> archivo
  std::vector<std::pair<std::filesystem::path, std::filesystem::path>> models;   // (.tex, malla), por nombre
  std::filesystem::path objects;                       // data.q ("" = no hay)
  std::filesystem::path shader;                        // shader/*.hlsl ("" = no hay)
};

using Log = std::function<void(const std::string&)>;

// Todas las canciones de <raiz>/songs/<juego>/<cancion>/ (las que tienen errors no hay que cargarlas)
std::vector<SongPackage> ScanSongs(const std::vector<std::filesystem::path>& mods_roots);

// Las canciones sin errores de la ultima carga, para buscar por id sin volver al disco
void SetLoadedSongs(std::vector<SongPackage> songs);
const SongPackage* LoadedSong(const std::string& id);
const std::vector<SongPackage>& LoadedSongs();

// Pak de la cancion con sus modelos dentro, en <cache>/<id>_song.pak.xen (se reutiliza si nada ha cambiado)
std::filesystem::path BuildSongPak(const SongPackage& s, const std::filesystem::path& cache);

// data.q -> texto .edfx (lo que entienden edfx.cpp y native_fx.cpp). Lanza std::runtime_error con la linea mala.
std::string ObjectsToEdfx(const SongPackage& s);

// Lista de canciones. base: "qb.pak.xen", "qb.pab.xen", "qs*.pak.xen" -> archivo que se usaria ahora.
// Cada juego (icons/juegos.toml) es una fuente de la lista, con su icono en re_icons.pak.xen.
// Devuelve los archivos nuevos (vacio = todas las canciones estaban ya). before_write(n) se llama si va a cambiar la
// lista respecto a la ultima vez, antes de escribir nada (para copiar la partida).
std::map<std::string, std::filesystem::path> RegisterSongs(
    const std::vector<SongPackage>& songs, const std::map<std::string, std::filesystem::path>& base,
    const std::filesystem::path& cache, const std::filesystem::path& order_file,
    const std::function<void(size_t)>& before_write, const Log& log, const std::filesystem::path& icons = {},
    const DecodePng& decode = {}, const std::vector<VirtualCasCharacter>& characters = {});

}  // namespace re_wor::mods
