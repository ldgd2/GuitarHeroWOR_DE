#pragma once
// Formatos de Neversoft que hacen falta para registrar canciones al arrancar: CHNK (compresion por bloques), PAK y QB.
// Es la version en C++ de tools/wtde2wor/{wor_pak,qb_io}.py y produce los mismos datos (tools/song_packages_test).
// No depende del motor ni del SDK.
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace re_wor::mods {

using Bytes = std::vector<uint8_t>;

uint32_t QbKey(std::string_view text);           // sin distinguir mayusculas
uint32_t QsKey(std::u16string_view text);        // clave de un texto de los qs (UTF-16)
std::u16string Utf16(std::string_view utf8);

uint32_t Get32(const uint8_t* p);
void Put32(uint8_t* p, uint32_t v);

bool IsChnk(const Bytes& d);
Bytes DeChnk(const Bytes& d);                    // lanza std::runtime_error si esta danado
Bytes Chnk(const Bytes& d);

struct PakEntry {
  uint32_t type = 0, ctx = 0, fullname = 0, name = 0, parent = 0, flags = 0;
  Bytes data;
};
struct Pak {
  std::vector<PakEntry> entries;
  PakEntry last;
  size_t first_data = 0x1000;
  static Pak Read(const Bytes& d);               // sin comprimir
  Bytes Build() const;
};

// Valores de un .qb. Solo se interpretan los tipos que usa la lista de canciones; con otro se lanza una excepcion
// (mejor no registrar la cancion que escribir mal la lista).
struct QbValue;
struct QbMember {
  uint8_t kind = 0;
  uint32_t name = 0;
  std::shared_ptr<QbValue> value;
};
struct QbValue {
  uint32_t scalar = 0;                           // enteros, reales, claves
  std::string text;                              // cadenas (bytes)
  std::array<float, 3> vec{};
  uint8_t elem = 0;                              // arrays: tipo de los elementos
  std::vector<std::shared_ptr<QbValue>> items;   // arrays
  std::vector<QbMember> members;                 // estructuras
  const QbMember* Find(uint32_t name) const;
  std::shared_ptr<QbValue> Clone() const;
};
namespace qb {
constexpr uint8_t kEmpty = 0, kInt = 1, kFloat = 2, kString = 3, kWString = 4, kPair = 5, kVector = 6, kRaw = 7,
                  kStruct = 0x0A, kArray = 0x0C, kKey = 0x0D, kQs = 0x1C;
}
struct QbFile {
  Bytes header;
  uint32_t file_key = 0;
  std::vector<QbMember> items;
  static QbFile Read(const uint8_t* d, size_t size);
  Bytes Build() const;
  QbMember* Find(uint32_t name);
};

}  // namespace re_wor::mods
