// "Disc Read Error": el motor la muestra con sub_8242C3F8 (-> sub_826C35F0 -> XamShowDirtyDiscErrorUI, que en el
// SDK abre el aviso y hace exit(1)). La llaman las funciones del lector asincrono de archivos (streams .fsb, paks
// grandes...) cuando CreateFile / GetFileSize / SetFilePointer / ReadFile / GetOverlappedResult fallan con un error
// que no es "no existe" (2/3) ni los de "medio no disponible" (1110, 1117, 1167, 1392, 1617, 4319).
// Todas reciben en r4 la peticion de lectura, con la ruta en +276.
//
// En la consola eso solo pasaba con el disco rayado. En PC (archivos de mods, rutas que no existen en el disco
// original...) cerraba el juego entero por un solo archivo. Aqui:
//   - se apunta en re_wor_trace.log que archivo fallo, con que error y desde que funcion;
//   - NO se llama al aviso: la peticion termina como fallida (estado 5, lo que ya hace el codigo del motor justo
//     despues de la llamada), igual que un archivo que no existe, y el juego sigue.
#include <atomic>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <set>
#include <string>

#include "core/crash_handler.hpp"
#include "generated/re_wor_pch.h"

namespace {
thread_local uint32_t t_request = 0;     // peticion de lectura en curso (r4 de las funciones del lector)
thread_local const char* t_stage = "?";

const char* ErrorName(uint32_t e) {
  switch (e) {
    case 0: return "sin codigo";
    case 5: return "acceso denegado";
    case 6: return "handle invalido";
    case 21: return "dispositivo no listo";
    case 23: return "CRC/datos";
    case 32: return "archivo en uso por otro proceso";
    case 38: return "fin de archivo";
    case 87: return "parametro invalido";
    case 123: return "nombre de archivo invalido";
    case 1784: return "buffer invalido";
    default: return "otro";
  }
}

std::string RequestPath(uint8_t* base, uint32_t req) {
  if (!req) return "(desconocida)";
  const char* p = reinterpret_cast<const char*>(base + req + 276);
  size_t n = 0;
  while (n < 260 && p[n]) ++n;
  return n ? std::string(p, n) : std::string("(vacia)");
}
}  // namespace

extern "C" void __imp__sub_8242C3F8(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_8242C3F8) {
  const uint32_t err = ctx.r3.u32;
  const uint32_t req = t_request;
  const std::string path = RequestPath(base, req);
  {
    static std::mutex mx;
    static std::set<std::string> seen;
    std::lock_guard lk(mx);
    if (seen.size() < 128 && seen.insert(path + "#" + std::to_string(err)).second) {
      uint32_t size = 0, offset = 0, handle = 0, event_h = 0, flags = 0;
      if (req) {
        size = REX_LOAD_U32(req + 576);
        offset = REX_LOAD_U32(req + 552);
        handle = REX_LOAD_U32(req + 540);
        event_h = REX_LOAD_U32(req + 560);
        flags = REX_LOAD_U32(req + 564);
      }
      TRACE("[DiscRead] el motor iba a mostrar 'Disc Read Error' y cerrar el juego: '" << path << "' error="
                                                                                       << err << " (" << ErrorName(err)
                                                                                       << ") en " << t_stage
                                                                                       << " tamano=" << size
                                                                                       << " offset=" << offset
                                                                                       << " handle=0x" << std::hex << handle
                                                                                       << " event=0x" << event_h
                                                                                       << " flags=0x" << flags << std::dec
                                                                                       << "; la lectura se da por fallida y el juego sigue");
    }
  }
  // No se llama a __imp__sub_8242C3F8: el que llama ya deja la peticion en estado de error al volver.
  (void)base;
}

#define REWOR_DISC_READER(addr, stage)                                    \
  extern "C" void __imp__sub_##addr(PPCContext& __restrict ctx, uint8_t* base); \
  extern "C" REX_FUNC(sub_##addr) {                                       \
    const uint32_t prev_req = t_request;                                  \
    const char* prev_stage = t_stage;                                     \
    t_request = ctx.r4.u32;                                               \
    t_stage = stage;                                                      \
    __imp__sub_##addr(ctx, base);                                         \
    t_request = prev_req;                                                 \
    t_stage = prev_stage;                                                 \
  }

REWOR_DISC_READER(8256CB38, "abrir (CreateFile/GetFileSize)")
REWOR_DISC_READER(8256BB80, "esperar lectura (GetOverlappedResult)")
REWOR_DISC_READER(8256D330, "leer (ReadFile)")
REWOR_DISC_READER(8256CF68, "posicion (SetFilePointer)")
REWOR_DISC_READER(8256F1E8, "terminar lectura (GetOverlappedResult)")
REWOR_DISC_READER(8256CFF8, "buscar (SetFilePointer)")
#undef REWOR_DISC_READER
