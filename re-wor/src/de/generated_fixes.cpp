// ARREGLOS DEL CODIGO RECOMPILADO. generated/ no se sube al repositorio (cada uno lo genera con
// `cmake --build . --target re_wor_codegen`), asi que nunca se edita a mano: lo que haya que cambiar en una
// funcion recompilada se hace aqui, sustituyendola (las funciones generadas son debiles; __imp__sub_X es la original).
//
// Protecciones contra puntero nulo: estas funciones de la 360 reciben a veces r3 = 0 (objeto ya destruido o sin
// crear) y en el PC eso es un acceso a la direccion 0 de la memoria del juego. Antes eran ediciones a mano en
// generated/re_wor_recomp.{10,12,13,95,116}.cpp.
//   sub_82581F10 (y su llamada a sub_8258F448 con el campo +592 del objeto, que puede ser 0)
//   sub_8258F408, sub_8258F448, sub_824E0530, sub_82581D00
#include "generated/re_wor_pch.h"
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

static bool rewor_is_guest_mem(uint8_t* base, uint32_t addr, uint32_t size, bool need_write) {
  if (addr < 0x10000 || (addr & 3) != 0 || addr >= 0xE0000000) return false;
  if (static_cast<uint64_t>(addr) + size > 0xE0000000ULL) return false;
  MEMORY_BASIC_INFORMATION mbi{};
  if (!VirtualQuery(base + addr, &mbi, sizeof(mbi))) return false;
  if (mbi.State != MEM_COMMIT) return false;
  const DWORD prot = mbi.Protect & 0xFF;
  if (prot == PAGE_NOACCESS || (mbi.Protect & PAGE_GUARD)) return false;
  if (need_write) {
    if (prot != PAGE_READWRITE && prot != PAGE_EXECUTE_READWRITE &&
        prot != PAGE_WRITECOPY && prot != PAGE_EXECUTE_WRITECOPY) {
      return false;
    }
  }
  const uintptr_t end_in_region = reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
  return reinterpret_cast<uintptr_t>(base + addr) + size <= end_in_region;
}

#define REWOR_NULL_GUARD(addr)                                                    \
  extern "C" void __imp__sub_##addr(PPCContext& __restrict ctx, uint8_t* base);   \
  extern "C" REX_FUNC(sub_##addr) {                                               \
    if (ctx.r3.u32 == 0) return;                                                  \
    __imp__sub_##addr(ctx, base);                                                 \
  }

REWOR_NULL_GUARD(82581F10)
REWOR_NULL_GUARD(8258F408)
REWOR_NULL_GUARD(8258F448)
REWOR_NULL_GUARD(824E0530)
REWOR_NULL_GUARD(82581D00)
REWOR_NULL_GUARD(82425B38)

// sub_82425A88 recorre una lista enlazada de objetos; al cambiar rapido de rockero en el lobby,
// un nodo o su objeto puede quedar liberado o desalineado (ej. 0x3ea1118b). Validamos punteros antes de leer.
extern "C" void sub_823A4FC0(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void __imp__sub_82425A88(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_82425A88) {
  auto valid_ptr = [](uint32_t p) { return p >= 0x10000 && p < 0xA0000000 && (p & 3) == 0; };
  if (!valid_ptr(ctx.r3.u32)) return;

  const uint32_t list_head = REX_LOAD_U32(ctx.r3.u32 + 16);
  if (!valid_ptr(list_head)) return;

  uint32_t node = list_head;
  for (int guard = 0; guard < 4096 && valid_ptr(node); ++guard) {
    const uint32_t obj = REX_LOAD_U32(node + 4);
    if (!valid_ptr(obj)) break;
    const uint32_t next_ptr = REX_LOAD_U32(node + 12);
    const uint32_t flags = REX_LOAD_U32(obj + 356);
    if ((flags & 1) == 0) {
      const uint32_t sub = REX_LOAD_U32(obj + 16);
      if (valid_ptr(sub) && (flags & 2) == 0) {
        PPCContext call = ctx;
        call.r1.u32 = ctx.r1.u32 - 0x80;
        call.r3.u64 = sub;
        sub_823A4FC0(call, base);
      }
    }
    node = next_ptr;
  }
}

// sub_825B1170 busca en una tabla de bloques; si el objeto/tabla se libero al cambiar rapido de personaje,
// devolvemos 0 en vez de leer una direccion invalida (ej. 0x858706c8).
extern "C" void __imp__sub_825B1170(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_825B1170) {
  auto valid_ptr = [](uint32_t p) { return p >= 0x10000 && p < 0x85000000 && (p & 3) == 0; };
  if (!valid_ptr(ctx.r3.u32)) {
    ctx.r3.u64 = 0;
    return;
  }
  for (uint32_t i = 0; i < 3; ++i) {
    const uint32_t slot = REX_LOAD_U32(ctx.r3.u32 + i * 4);
    if (slot == 0) continue;
    if (!valid_ptr(slot)) {
      ctx.r3.u64 = 0;
      return;
    }
    const uint32_t cnt = REX_LOAD_U32(slot + 4);
    const uint32_t arr = REX_LOAD_U32(slot + 0);
    if (cnt > 0 && (!valid_ptr(arr) || cnt > 16384)) {
      ctx.r3.u64 = 0;
      return;
    }
  }
  __imp__sub_825B1170(ctx, base);
}

// sub_826F7390 relocaliza punteros de D3DTexture; si la textura ya fue liberada o queda
// corrupta al cambiar de rockero en el lobby (ej. 0x58028bbd / 0x3fd5c818), evitamos el crash.
extern "C" void __imp__sub_826F7390(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_826F7390) {
  if (!rewor_is_guest_mem(base, ctx.r3.u32, 64, true)) {
    return;
  }
  __imp__sub_826F7390(ctx, base);
}
