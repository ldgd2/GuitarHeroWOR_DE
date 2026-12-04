// La partida vale aunque cambie la lista de canciones.
//
// WoR guarda con la partida una suma que incluye la clave de cada canción de la lista (setupsongtags) y, al cargarla
// (sub_822AFBA8), la rechaza entera si no coincide con la actual: con una canción más o menos la partida no se cargaba
// al arrancar, el juego soltaba el dispositivo y ya no se volvía a guardar nada.
//
// El archivo no depende de la lista: cada dato va con su clave (clave, tipo, contenido). Aquí, si la suma es otra, se
// recorre el archivo con los tamaños de ahora; si todos los registros cuadran, se carga. Después el propio juego añade
// los datos en blanco de las canciones que no estaban (scan_globaltag_downloads, pensado para los DLC). Los de las
// canciones quitadas se quedan en la partida: si vuelven, vuelven con sus récords.
//
// El hueco para datos de canciones era de 1600; como las quitadas también lo ocupan, se amplía a kSongs. El archivo
// mide 2 MB fijos: 209 bytes por canción sobre 1,04 MB de lo demás, así que caben.
#include <cstdint>

#include "core/crash_handler.hpp"
#include "generated/re_wor_pch.h"

extern "C" void sub_822AF758(PPCContext& __restrict ctx, uint8_t* base);   // suma guardada en los datos
extern "C" void sub_822A96D0(PPCContext& __restrict ctx, uint8_t* base);   // busca una clave en la tabla
extern "C" void sub_82394AB0(PPCContext& __restrict ctx, uint8_t* base);   // estructura vacía
extern "C" void sub_82395A00(PPCContext& __restrict ctx, uint8_t* base);   // la suelta
extern "C" void sub_8239A0C0(PPCContext& __restrict ctx, uint8_t* base);   // la lee del archivo; devuelve el final
extern "C" void sub_82395C20(PPCContext& __restrict ctx, uint8_t* base);   // valor de un parámetro, con su tipo
extern "C" void sub_82397CA8(PPCContext& __restrict ctx, uint8_t* base);   // pone una clave (tipo 13)
extern "C" void sub_82397B78(PPCContext& __restrict ctx, uint8_t* base);   // pone un entero (tipo 1)

namespace {
constexpr uint32_t kSongs = 4096, kSongsOriginal = 1600;
constexpr uint32_t kRegistry = 0x82820700;      // tipos de datos compactos: vector de punteros en +12
constexpr uint32_t kTagSum = 0x33FFBCC2;        // globaltag_checksum
constexpr uint32_t kSongType = 13;              // songtags_global
constexpr uint32_t kOwnStruct = 255;

using Fn = void(PPCContext& __restrict, uint8_t*);

uint32_t Call(const PPCContext& ctx, uint8_t* base, Fn* fn, uint32_t a, uint32_t b = 0, uint32_t c = 0, uint32_t d = 0) {
  PPCContext t = ctx;
  t.r1.u32 = ctx.r1.u32 - 0x200;
  t.r3.u64 = a;
  t.r4.u64 = b;
  t.r5.u64 = c;
  t.r6.u64 = d;
  fn(t, base);
  return t.r3.u32;
}

struct Walk {
  bool ok = false, own_sum = false;
  uint32_t records = 0, songs = 0, song_sum = 0, stop = 0;
};

// Recorre los datos generales del archivo. Cada registro: clave (4), tipo (1) y contenido; acaba en una clave 0.
Walk WalkTags(const PPCContext& ctx, uint8_t* base, uint32_t save, uint32_t p, uint32_t end) {
  Walk w;
  const uint32_t scratch = ctx.r1.u32 - 0x100;
  const uint32_t types = REX_LOAD_U32(kRegistry + 12);
  const uint32_t count = (REX_LOAD_U32(kRegistry + 16) - types) / 4;
  while (p + 5 <= end) {
    w.stop = p;
    const uint32_t key = REX_LOAD_U32(p);
    p += 4;
    if (!key) {
      // detras van los retos (cuantos, y 20484 bytes cada uno): tienen que caber
      w.ok = w.own_sum && w.songs && REX_LOAD_U32(p) <= REX_LOAD_U32(save + 52);
      return w;
    }
    const uint32_t type = REX_LOAD_U8(p);   // la macro evalua dos veces lo que recibe
    ++p;
    if (type == kOwnStruct) {
      Call(ctx, base, sub_82394AB0, scratch);
      const uint32_t next = Call(ctx, base, sub_8239A0C0, scratch, p);
      Call(ctx, base, sub_82395A00, scratch);
      if (next <= p) return w;
      p = next;
    } else {
      if (type >= count) return w;
      p += REX_LOAD_U32(REX_LOAD_U32(types + type * 4) + 8);
      if (type == kSongType) {
        ++w.songs;
        w.song_sum += key;
      }
    }
    ++w.records;
    w.own_sum |= key == kTagSum;
  }
  return w;
}

uint32_t CurrentSum(const PPCContext& ctx, uint8_t* base, uint32_t save) {
  const uint32_t out = ctx.r1.u32 - 0x100;
  return REX_LOAD_U32(Call(ctx, base, sub_822AF758, out, save));
}
}  // namespace

extern "C" void __imp__sub_822AFBA8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_822AFBA8) {
  const uint32_t save = ctx.r3.u32, reader = ctx.r4.u32;
  const uint32_t at = REX_LOAD_U32(reader + 12);
  const uint32_t theirs = REX_LOAD_U32(at), ours = CurrentSum(ctx, base, save);
  const Walk w = WalkTags(ctx, base, save, at + 4, REX_LOAD_U32(reader) + REX_LOAD_U32(reader + 8));
  TRACE("[Partida] cargar: " << w.records << " datos, " << w.songs << " canciones, resto de la suma 0x" << std::hex
                             << theirs - w.song_sum << ", suma 0x" << theirs << " (ahora 0x" << ours << ")" << std::dec);
  if (theirs == ours) {
    __imp__sub_822AFBA8(ctx, base);
    return;
  }
  if (!w.ok) {
    TRACE("[Partida] la lista es otra y los datos no cuadran (byte " << w.stop - REX_LOAD_U32(reader)
                                                                     << "): no se carga");
    ctx.r3.u64 = 0;
    return;
  }
  REX_STORE_U32(at, ours);
  __imp__sub_822AFBA8(ctx, base);
  REX_STORE_U32(at, theirs);
  if (!ctx.r3.u32) return;
  // la suma que viene en los datos es la de la lista antigua; la partida pasa a ser de la actual
  const PPCContext done = ctx;
  const uint32_t node = Call(done, base, sub_822A96D0, save + 4, kTagSum);
  if (node && !REX_LOAD_U32(node)) Call(done, base, sub_82397CA8, REX_LOAD_U32(node + 4), kTagSum, ours);
  TRACE("[Partida] la lista de canciones ha cambiado: partida cargada igualmente, con los records de " << w.songs
                                                                                                        << " canciones");
}

namespace {
bool Param(const PPCContext& ctx, uint8_t* base, uint32_t params, uint32_t key, uint32_t type, uint32_t* value) {
  const uint32_t out = ctx.r1.u32 - 0x100;
  if (!(Call(ctx, base, sub_82395C20, params, key, type, out) & 0xFF)) return false;
  *value = REX_LOAD_U32(out);
  return true;
}
}  // namespace

extern "C" void __imp__sub_822B4118(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_822B4118) {   // SetupPackedStructTypes: cuantos datos de cada tipo caben
  uint32_t list = 0, pool = 0;
  if (Param(ctx, base, ctx.r3.u32, 0xA6CF76CF /* types */, 12, &list) && REX_LOAD_U32(list + 4) > kSongType) {
    const uint32_t songs = REX_LOAD_U32(REX_LOAD_U32(list + 8) + kSongType * 4);
    if (Param(ctx, base, songs, 0x8E91CAD2 /* pool_size */, 1, &pool) && pool && pool % kSongsOriginal == 0) {
      Call(ctx, base, sub_82397B78, songs, 0x8E91CAD2, pool / kSongsOriginal * kSongs);
      TRACE("[Partida] sitio para los records de " << kSongs << " canciones (original " << kSongsOriginal << ")");
    }
  }
  __imp__sub_822B4118(ctx, base);
}

extern "C" void __imp__sub_822B0A10(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_822B0A10) {   // SaveGameSystemInit
  uint32_t total = 0;
  if (Param(ctx, base, ctx.r3.u32, 0x73FE4988 /* max_global_structs */, 1, &total) && total >= kSongsOriginal)
    Call(ctx, base, sub_82397B78, ctx.r3.u32, 0x73FE4988, total + kSongs - kSongsOriginal);
  __imp__sub_822B0A10(ctx, base);
}
