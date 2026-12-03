#pragma once
// Trastes bloqueados y lectura del mando para el modo batalla (ver battle_input.cpp).
#include <cstdint>

namespace rex {
class Runtime;
}

namespace re_wor::de::battle_input {
void SetRuntime(rex::Runtime* runtime);
void OnLogicFrame(uint8_t* base);   // hilo del juego, cada frame logico
}  // namespace re_wor::de::battle_input
