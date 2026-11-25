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
