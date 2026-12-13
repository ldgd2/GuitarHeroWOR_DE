#pragma once

#include <cstdint>

namespace re_wor::de::accounts {

// Carga re_wor_accounts.toml y aplica la cuenta activa al UserProfile de rexglue-sdk antes de abrir SAVE.
void ApplyActiveProfile();

// Sincroniza las cuentas locales y la entrada de teclado con qb/z_accounts.q.
void Tick(uint8_t* base);

// True mientras el modal de creacion de cuenta esta leyendo texto del teclado fisico.
bool IsTyping();

}  // namespace re_wor::de::accounts
