// Arreglos de fallos del motor original (WoR) que en la consola pasaban de largo y en PC cierran el juego.
//
// SongFileManager (CFunc 0x821AF560): los scripts de la cancion le piden datos del archivo de la cancion (notas,
// efectos, luces...) por nombre. Para cada peticion busca en una tabla hash con sub_821AE590. Si el nombre no esta
// (pasa con canciones custom a las que les falta alguna seccion), sub_821AE590 devuelve basura de la pila (lee
// -16(r1) sin inicializar) y luego +12 de ella. En la Xbox esa basura solia ser un puntero valido; aqui es 0 y el
// juego se cierra (Access Violation en __imp__sub_821AE590 + 0x213, target 0x10000000c).
//
// Arreglo: dentro de SongFileManager la busqueda se hace aqui con comprobaciones. Si el nombre no esta, esa peticion
// se cancela: se restauran los registros del juego y SongFileManager devuelve 1 sin dar resultado, que para el
// script es lo mismo que una seccion vacia. Se apunta en re_wor_trace.log. Fuera de SongFileManager sub_821AE590
// funciona como siempre.
#include <algorithm>
#include <atomic>
#include <csetjmp>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <set>
#include <sstream>
#include <thread>
#include <vector>

#include "core/crash_handler.hpp"
#include "generated/re_wor_pch.h"

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

namespace {
thread_local std::jmp_buf* t_song_file_escape = nullptr;

void LogMissing(uint32_t key) {
  static std::mutex mx;
  static std::set<uint32_t> seen;
  std::lock_guard lk(mx);
  if (seen.size() >= 64 || !seen.insert(key).second) return;
  TRACE("[Arreglos] SongFileManager: la cancion no tiene la seccion 0x" << std::hex << key << std::dec
                                                                       << "; se ignora esa peticion (antes cerraba el juego)");
}
}  // namespace

extern "C" void __imp__sub_821AE590(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_821AE590) {
  if (!t_song_file_escape) {
    __imp__sub_821AE590(ctx, base);
    return;
  }
  const uint32_t table = ctx.r3.u32;
  const uint32_t key = ctx.r4.u32;
  const uint32_t begin = table ? REX_LOAD_U32(table + 144) : 0;
  const uint32_t end = table ? REX_LOAD_U32(table + 148) : 0;
  if (begin && end > begin) {
    const uint32_t buckets = (end - begin) / 12;
    if (buckets) {
      const uint32_t bucket = begin + (key % buckets) * 12;
      const uint32_t sentinel = bucket + 4;
      uint32_t node = REX_LOAD_U32(bucket + 8);
      for (int guard = 0; node && node != sentinel && guard < 100000; ++guard) {
        if (REX_LOAD_U32(node + 8) == key) {
          ctx.r3.u64 = REX_LOAD_U32(node + 12);
          return;
        }
        node = REX_LOAD_U32(node + 4);
      }
    }
  }
  LogMissing(key);
  std::longjmp(*t_song_file_escape, 1);
}

namespace {
// Ejecuta una CFunc que busca secciones de la cancion; si falta alguna, la peticion se cancela (devuelve 1).
template <void (*Fn)(PPCContext&, uint8_t*)>
void GuardedSongLookup(PPCContext& __restrict ctx, uint8_t* base) {
  const PPCContext saved = ctx;
  std::jmp_buf escape;
  std::jmp_buf* const prev = t_song_file_escape;
  t_song_file_escape = &escape;
  if (setjmp(escape) == 0) {
    Fn(ctx, base);
  } else {
    ctx = saved;        // registros y pila del juego como antes de la peticion
    ctx.r3.u64 = 1;     // el script sigue; simplemente no recibe esa seccion
  }
  t_song_file_escape = prev;
}
}  // namespace

extern "C" void __imp__sub_821AF560(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_821AF560) {   // SongFileManager
  GuardedSongLookup<__imp__sub_821AF560>(ctx, base);
}

// Otra CFunc que llega a la misma tabla (sub_8215F450 -> sub_8215E740 -> sub_82165AD0 -> sub_8215DEF0 ->
// sub_821AE590): con canciones custom de GHWT cerraba el juego al empezar a tocar (visto en z_military con
// wt_livingonaprayer, justo despues de que SongFileManager ignorara la seccion 0xc7ef6a6d).
extern "C" void __imp__sub_8215F450(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_8215F450) {
  GuardedSongLookup<__imp__sub_8215F450>(ctx, base);
}

// Memoria principal del juego. sub_820D0430 devuelve su tamano fijo (372 MB) y el arranque (sub_82392A08) reserva de
// una vez esa cantidad menos 12 MB. heap_song son 9 MB: un pak de cancion mayor (casi todas las de World Tour y las
// propias) se carga entero en lo que quede libre de esta memoria, unos 12,8 MB. Si no cabia, la cancion no se
// registraba y el juego se cerraba al empezarla (Access Violation en __imp__sub_821E3168 + 0x13a). En la consola el
// ejecutable y el sistema salen de los mismos 512 MB; aqui van aparte, asi que hay sitio de sobra para dar mas.
extern "C" REX_FUNC(sub_820D0430) {
  constexpr uint32_t kOriginal = 5952u << 16;
  constexpr uint32_t kExtra = 48u << 20;
  TRACE("[Arreglos] memoria principal del juego: " << ((kOriginal + kExtra) >> 20) << " MB (original "
                                                   << (kOriginal >> 20) << ")");
  ctx.r3.s64 = kOriginal + kExtra;
}

// Duracion de una animacion por su nombre (la pide cada AnimTree al empezar una animacion). Cierre intermitente al
// empezar una cancion o al entrar en la sala, mientras se cargan paks de animaciones: la animacion se encuentra, pero
// el puntero a su cabecera (datos + 4) es basura y la lectura de la duracion cae fuera de la memoria (Access Violation
// en __imp__sub_8245DC90 + 0x300). La causa de fondo no esta confirmada. Aqui se comprueba el puntero: si no vale, se
// responde lo mismo que el juego cuando la animacion no existe y se apunta cual era en re_wor_trace.log.
namespace {
bool ReadGuest32(uint8_t* base, uint32_t addr, uint32_t* out) {
  if (addr < 0x10000u || (addr & 3u)) return false;
#ifdef _WIN32   // sin __try: clang no captura los fallos de una lectura directa dentro de la misma funcion
  uint32_t raw = 0;
  SIZE_T got = 0;
  if (!ReadProcessMemory(GetCurrentProcess(), base + addr, &raw, 4, &got) || got != 4) return false;
  *out = _byteswap_ulong(raw);
#else
  *out = REX_LOAD_U32(addr);
#endif
  return true;
}

void LogBadAnim(uint32_t key, uint32_t obj, uint32_t data, uint32_t header) {
  static std::mutex mx;
  static int count = 0;
  std::lock_guard lk(mx);
  if (++count > 32) return;
  TRACE("[Arreglos] animacion 0x" << std::hex << key << " con la cabecera invalida (objeto 0x" << obj << ", datos 0x"
                                  << data << ", cabecera 0x" << header << std::dec
                                  << "); se usa la duracion por defecto (antes cerraba el juego)");
}
}  // namespace

// pak/perm_anims (animaciones del publico y de la banda) se carga al arrancar y no cambia nunca: la copia en memoria es
// identica entre sesiones y despues de tocar. Aun asi, a veces aparece pisada al cambiar de escenario (visto 2026-12-02
// con la zona del menu de World Tour; el que escribe no esta identificado) y el juego se cierra cuando alguien usa una
// de las animaciones danadas (sub_8245DC90, sub_8243C280). Aqui se guarda una copia y, si cambia, se restaura y se apunta
// donde y con que datos en re_wor_trace.log.
#ifdef _WIN32
class PermAnims {
 public:
  static PermAnims& Get() {
    static PermAnims* p = new PermAnims;   // su hilo vive hasta el cierre del proceso
    return *p;
  }

  // la primera animacion que se pide llega con el pak ya cargado o casi
  void Start(uint8_t* base) {
    if (started_.exchange(true)) return;
    base_ = base;
    std::thread([this] {
      bool found = false;
      for (int i = 0; i < 30 && !found; i++) {
        Sleep(2000);
        found = Find();
      }
      if (!found) {
        TRACE("[Arreglos] perm_anims: no es el original; sin copia de seguridad");
        return;
      }
      for (;;) {
        Sleep(250);
        if (!Check()) return;
      }
    }).detach();
  }

  // true = habia dano y se ha reparado
  bool Repair() {
    std::lock_guard lk(mx_);
    if (copy_.empty()) return false;
    uint8_t* mem = base_ + addr_;
    bool fixed = false;
    for (size_t o = 0; o < copy_.size(); o += kBlock) {
      const size_t n = std::min(kBlock, copy_.size() - o);
      if (!std::memcmp(mem + o, copy_.data() + o, n)) continue;
      if (!fixed || o != last_ + kBlock) {
        std::ostringstream d;
        d << std::hex;
        for (int i = 0; i < 32; i++) d << (mem[o + i] >> 4) << (mem[o + i] & 15);
        TRACE("[Arreglos] perm_anims pisado en 0x" << std::hex << (addr_ + o) << std::dec << ": " << d.str()
                                                   << "; se restaura");
      }
      last_ = o;
      fixed = true;
      std::memcpy(mem + o, copy_.data() + o, n);
    }
    return fixed;
  }

 private:
  static constexpr uint32_t kSize = 9818112;
  static constexpr size_t kBlock = 4096;
  // cabecera de la primera entrada del pak original
  static constexpr uint32_t kHead[6] = {0x745dcd45, 0x8000, 0x8f0, 0x23627fd7, 0xe584f5f7, 0xe584f5f7};

  static bool IsHead(const uint8_t* p) {
    for (int i = 0; i < 6; i++) {
      uint32_t w;
      std::memcpy(&w, p + i * 4, 4);
      if (_byteswap_ulong(w) != kHead[i]) return false;
    }
    return true;
  }

  bool Find() {
    std::vector<uint8_t> buf(1 << 20);
    for (uint32_t a = 0xA0000000u; a < 0xC0000000u - kSize; a += 1u << 20) {
      SIZE_T got = 0;
      if (!ReadProcessMemory(GetCurrentProcess(), base_ + a, buf.data(), buf.size(), &got)) continue;
      for (size_t o = 0; o + 4096 <= got; o += 4096) {
        if (!IsHead(buf.data() + o)) continue;
        std::vector<uint8_t> c(kSize);
        if (!ReadProcessMemory(GetCurrentProcess(), base_ + a + o, c.data(), kSize, &got) || got != kSize) continue;
        // dos lecturas iguales: si aun se esta cargando, en otra vuelta
        Sleep(500);
        if (std::memcmp(base_ + a + o, c.data(), kSize)) return false;
        std::lock_guard lk(mx_);
        addr_ = a + uint32_t(o);
        copy_ = std::move(c);
        TRACE("[Arreglos] perm_anims en 0x" << std::hex << addr_ << std::dec << ": copia de seguridad hecha");
        return true;
      }
    }
    return false;
  }

  bool Check() {
    uint8_t head[24];
    SIZE_T got = 0;
    if (!ReadProcessMemory(GetCurrentProcess(), base_ + addr_, head, sizeof head, &got) || !IsHead(head)) {
      std::lock_guard lk(mx_);
      copy_.clear();   // ya no esta cargado ahi: no tocar
      TRACE("[Arreglos] perm_anims ya no esta en su sitio; se deja de vigilar");
      return false;
    }
    Repair();
    return true;
  }

  std::atomic<bool> started_{false};
  uint8_t* base_ = nullptr;
  uint32_t addr_ = 0;
  size_t last_ = 0;
  std::vector<uint8_t> copy_;
  std::mutex mx_;
};
#endif

extern "C" void sub_82449B60(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void sub_8242AA58(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_8245DC90) {
  const uint64_t lr = ctx.lr, r31 = ctx.r31.u64, r1 = ctx.r1.u64;
  const uint32_t key = ctx.r4.u32;
#ifdef _WIN32
  PermAnims::Get().Start(base);
#endif
  ctx.r1.u32 = ctx.r1.u32 - 128;
  const uint32_t sp = ctx.r1.u32;
  REX_STORE_U32(sp, static_cast<uint32_t>(r1));
  const uint32_t mgr = REX_LOAD_U32(0x829B0000u - 31216u);
  const uint32_t heap = REX_LOAD_U32(REX_LOAD_U32(ctx.r3.u32 + 12) + 76);
  const uint32_t depth = REX_LOAD_U32(mgr + 24) + 1;
  REX_STORE_U32(mgr + 24, depth);
  REX_STORE_U32(mgr + (depth + 7) * 4, heap);

  ctx.r3.u64 = sp + 80;
  ctx.r5.u64 = 0;
  ctx.r6.u64 = 1;
  sub_82449B60(ctx, base);

  uint32_t bits = REX_LOAD_U32(0x82000000u + 2680u);   // duracion cuando no existe
  const uint32_t obj = REX_LOAD_U32(sp + 80);
  if (obj) {
    uint32_t vtable = 0, getter = 0, data = 0, header = 0, value = 0;
    bool ok = ReadGuest32(base, obj, &vtable) && ReadGuest32(base, vtable + 4, &getter) &&
              getter >= 0x82000000u && getter < 0x83000000u;
    if (ok) {
      ctx.r3.u64 = obj;
      ctx.ctr.u64 = getter;
      REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
      data = ctx.r3.u32;
      ok = ReadGuest32(base, data + 4, &header) && ReadGuest32(base, header + 8, &value);
    }
#ifdef _WIN32
    if (!ok && data && PermAnims::Get().Repair())
      ok = ReadGuest32(base, data + 4, &header) && ReadGuest32(base, header + 8, &value);
#endif
    if (ok) bits = value;
    else LogBadAnim(key, obj, data, header);
  }
  REX_STORE_U32(mgr + 24, REX_LOAD_U32(mgr + 24) - 1);
  if (obj) {
    ctx.r3.u64 = obj;
    ctx.r4.u64 = sp + 80;
    sub_8242AA58(ctx, base);
  }
  PPCRegister temp{};
  temp.u32 = bits;
  ctx.fpscr.disableFlushMode();
  ctx.f1.f64 = double(temp.f32);
  ctx.r1.u64 = r1;
  ctx.r31.u64 = r31;
  ctx.lr = lr;
}

// Luces del escenario que parpadeaban: en fotogramas sueltos (hasta 1 de cada 3 segun el momento de la cancion) el
// escenario se quedaba sin sombras y con otra luz.
// Al acabar un fotograma el motor manda ordenar cada lista de objetos a los hilos de trabajos (sub_826470C8: vacia la
// lista, la ordena y la vuelve a enlazar) y apunta el trabajo en lista+48. Todo el que lee una lista espera antes a
// ese trabajo con sub_82646FE0; todos menos sub_82648B08, que reparte por luz los objetos que dan sombra. Si el
// trabajo no habia terminado encontraba la lista vacia, creia que ninguna luz tenia nada que sombrear y apagaba sus
// sombras en ese fotograma. En la consola casi siempre llegaba a tiempo. Aqui se espera tambien ahi.
extern "C" void sub_82553468(PPCContext& __restrict ctx, uint8_t* base);   // lista n de la vista que se dibuja
extern "C" void sub_825534B0(PPCContext& __restrict ctx, uint8_t* base);   // lista n de la vista principal (o 0)
extern "C" void sub_82646FE0(PPCContext& __restrict ctx, uint8_t* base);   // esperar a que la lista este ordenada
extern "C" void __imp__sub_82648B08(PPCContext& __restrict ctx, uint8_t* base);
extern "C" REX_FUNC(sub_82648B08) {
  constexpr uint32_t kRenderer = 0x82A81CF8;
  const uint64_t lr = ctx.lr, r3 = ctx.r3.u64;
  const auto wait = [&](PPCFunc* list, uint32_t n) {
    ctx.r3.u64 = kRenderer;
    ctx.r4.u64 = n;
    list(ctx, base);
    if (ctx.r3.u32) sub_82646FE0(ctx, base);
  };
  wait(sub_82553468, 14);   // sombras de contacto
  wait(sub_82553468, 19);   // mapa de sombras
  wait(sub_825534B0, 13);   // haces de luz
  ctx.r3.u64 = r3;
  ctx.lr = lr;
  __imp__sub_82648B08(ctx, base);
}
