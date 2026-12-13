#include "de/account_manager.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <cctype>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <vector>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif

#include <rex/system/kernel_state.h>
#include <rex/system/xam/user_profile.h>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"
#include "de/qb_bridge.hpp"

namespace re_wor::de::accounts {
namespace {

constexpr uint64_t kDefaultXuid = 0xB13EBABEBABEBABEULL;
constexpr size_t kMaxNameLen = 15;
constexpr int kMaxSlots = 8;
constexpr size_t kRoom = 63;

struct Account {
  std::string name;
  uint64_t xuid = kDefaultXuid;
};

std::mutex g_mx;
bool g_loaded = false;
std::vector<Account> g_accounts;
size_t g_active = 0;
std::string g_draft;
std::atomic<bool> g_signin_requested{false};
std::atomic<bool> g_typing{false};

void OnGameRequestedSigninUI() {
  TRACE("[Accounts] XamShowSigninUI interceptado -> abriendo selector de cuentas PC");
  g_signin_requested.store(true, std::memory_order_relaxed);
}

uint64_t MakeAccountXuid(const std::string& name) {
  if (name == "User") return kDefaultXuid;
  uint64_t h = 14695981039346656037ULL;
  for (unsigned char c : name) {
    h ^= static_cast<uint64_t>(std::tolower(c));
    h *= 1099511628211ULL;
  }
  // 58410A1F rechaza XUIDs con los bits 0x00C0000000000000 activos.
  const uint64_t low = (h & 0x003FFFFFFFFFFFFFULL) | 1ULL;
  return 0xB100000000000000ULL | low;
}

std::string SanitizeName(const std::string& raw) {
  std::string out;
  for (unsigned char ch : raw) {
    if (ch >= 0x20 && ch < 0x7F && ch != '"' && ch != '\\') {
      out.push_back(static_cast<char>(ch));
      if (out.size() >= kMaxNameLen) break;
    }
  }
  while (!out.empty() && out.front() == ' ') out.erase(out.begin());
  while (!out.empty() && out.back() == ' ') out.pop_back();
  return out;
}

std::filesystem::path AccountsFilePath() {
  return re_wor::core::get_executable_directory() / "re_wor_accounts.toml";
}

void SaveLocked() {
  std::ofstream f(AccountsFilePath(), std::ios::trunc);
  if (!f.is_open()) return;
  f << "active = " << g_active << "\n\n";
  for (const auto& a : g_accounts) {
    f << "[[accounts]]\n";
    f << "name = \"" << a.name << "\"\n";
    f << "xuid = \"0x" << std::hex << std::uppercase << a.xuid << std::dec << "\"\n\n";
  }
}

void LoadLocked() {
  if (g_loaded) return;
  g_loaded = true;
  g_accounts.clear();
  g_active = 0;

  std::ifstream f(AccountsFilePath());
  if (f.is_open()) {
    std::string line;
    Account cur;
    bool in_acc = false;
    while (std::getline(f, line)) {
      auto trim = [](std::string s) {
        size_t a = s.find_first_not_of(" \t\r\n");
        if (a == std::string::npos) return std::string();
        size_t b = s.find_last_not_of(" \t\r\n");
        return s.substr(a, b - a + 1);
      };
      line = trim(line);
      if (line.empty() || line[0] == '#') continue;
      if (line == "[[accounts]]") {
        if (in_acc && !cur.name.empty()) g_accounts.push_back(cur);
        cur = Account{};
        in_acc = true;
        continue;
      }
      auto eq = line.find('=');
      if (eq == std::string::npos) continue;
      std::string k = trim(line.substr(0, eq));
      std::string v = trim(line.substr(eq + 1));
      if (v.size() >= 2 && v.front() == '"' && v.back() == '"') v = v.substr(1, v.size() - 2);
      if (!in_acc && k == "active") {
        try {
          g_active = static_cast<size_t>(std::stoul(v));
        } catch (...) {
        }
      } else if (in_acc && k == "name") {
        cur.name = SanitizeName(v);
      } else if (in_acc && k == "xuid") {
        try {
          cur.xuid = std::stoull(v, nullptr, 16) & ~0x00C0000000000000ULL;
        } catch (...) {
        }
      }
    }
    if (in_acc && !cur.name.empty()) g_accounts.push_back(cur);
  }

  if (g_accounts.empty()) {
    g_accounts.push_back({"User", kDefaultXuid});
    g_active = 0;
    SaveLocked();
  }
  if (g_active >= g_accounts.size()) g_active = 0;
}

void ApplyLocked() {
  auto* ks = REX_KERNEL_STATE();
  if (!ks || !ks->user_profile() || g_accounts.empty()) return;
  const auto& acc = g_accounts[g_active];
  ks->user_profile()->set_account(acc.xuid, acc.name);
  TRACE("[Accounts] Perfil activo: '" << acc.name << "' (xuid=0x" << std::hex << acc.xuid << std::dec << ")");
}

void PollPhysicalKeyboard(std::string& draft) {
#ifdef _WIN32
  static std::array<bool, 256> prev{};
  auto pressed = [&](int vk) {
    const bool down = (GetAsyncKeyState(vk) & 0x8000) != 0;
    const bool edge = down && !prev[vk];
    prev[vk] = down;
    return edge;
  };

  if (!GetForegroundWindow()) return;

  const bool shift = (GetAsyncKeyState(VK_SHIFT) & 0x8000) != 0;
  const bool caps = (GetKeyState(VK_CAPITAL) & 0x0001) != 0;
  const bool upper = shift ^ caps;

  if (pressed(VK_BACK) && !draft.empty()) {
    draft.pop_back();
    return;
  }
  if (draft.size() >= kMaxNameLen) return;

  for (int vk = 'A'; vk <= 'Z'; ++vk) {
    if (pressed(vk) && draft.size() < kMaxNameLen) {
      draft.push_back(static_cast<char>(upper ? vk : (vk - 'A' + 'a')));
    }
  }
  for (int vk = '0'; vk <= '9'; ++vk) {
    if (pressed(vk) && draft.size() < kMaxNameLen) {
      draft.push_back(static_cast<char>(vk));
    }
  }
  if (pressed(VK_SPACE) && !draft.empty() && draft.size() < kMaxNameLen) {
    draft.push_back(' ');
  }
  if (pressed(VK_OEM_MINUS) && draft.size() < kMaxNameLen) {
    draft.push_back(shift ? '_' : '-');
  }
#else
  (void)draft;
#endif
}

}  // namespace

void ApplyActiveProfile() {
  rex::kernel::xam::RegisterShowSigninUICallback(&OnGameRequestedSigninUI);
  std::lock_guard lock(g_mx);
  LoadLocked();
  ApplyLocked();
}

void Tick(uint8_t* base) {
  static bool ready = false;
  if (!base) return;

  std::lock_guard lock(g_mx);
  LoadLocked();

  if (g_signin_requested.exchange(false, std::memory_order_relaxed)) {
    qb_bridge::WriteIntGlobal("re_acc_signin_req", base, 1);
  }

  int typing = 0;
  const bool is_typing = qb_bridge::ReadIntGlobal("re_acc_typing", base, &typing) && typing == 1;
  g_typing.store(is_typing, std::memory_order_relaxed);
  if (is_typing) {
    std::string before = g_draft;
    PollPhysicalKeyboard(g_draft);
    if (g_draft != before) {
      qb_bridge::WriteTextGlobal("re_acc_draft", base, g_draft, kRoom);
    }
  }

  int req = 0;
  if (!qb_bridge::ReadIntGlobal("re_acc_req", base, &req)) return;
  if (ready && req == 0) return;

  bool account_switched = false;
  if (req == 1 || req == 2) {
    const size_t n = g_accounts.size();
    if (n > 1) {
      g_active = (g_active + n + (req == 2 ? 1 : -1)) % n;
      SaveLocked();
      ApplyLocked();
      account_switched = true;
    }
  } else if (req == 3) {
    int sel = 0;
    if (qb_bridge::ReadIntGlobal("re_acc_sel", base, &sel) && sel >= 0 && static_cast<size_t>(sel) < g_accounts.size()) {
      if (g_active != static_cast<size_t>(sel)) {
        g_active = static_cast<size_t>(sel);
        SaveLocked();
        ApplyLocked();
        account_switched = true;
      }
    }
  } else if (req == 4) {
    const std::string clean = SanitizeName(g_draft);
    if (!clean.empty()) {
      auto it = std::find_if(g_accounts.begin(), g_accounts.end(), [&](const Account& a) {
        return _stricmp(a.name.c_str(), clean.c_str()) == 0;
      });
      if (it != g_accounts.end()) {
        g_active = static_cast<size_t>(it - g_accounts.begin());
      } else {
        g_accounts.push_back({clean, MakeAccountXuid(clean)});
        g_active = g_accounts.size() - 1;
      }
      g_draft.clear();
      SaveLocked();
      ApplyLocked();
      account_switched = true;
    }
  } else if (req == 5) {
    if (!g_draft.empty()) g_draft.pop_back();
  } else if (req == 6) {
    int ch = 0;
    if (qb_bridge::ReadIntGlobal("re_acc_char", base, &ch) && ch >= 0x20 && ch < 0x7F && g_draft.size() < kMaxNameLen) {
      g_draft.push_back(static_cast<char>(ch));
    }
  } else if (req == 7) {
    g_draft.clear();
  } else if (req == 8) {
    if (auto* ks = REX_KERNEL_STATE()) {
      ks->BroadcastNotification(0x0000000A, 1);
    }
  }

  qb_bridge::WriteIntGlobal("re_acc_count", base, static_cast<int>(g_accounts.size()));
  qb_bridge::WriteIntGlobal("re_acc_active", base, static_cast<int>(g_active));
  qb_bridge::WriteTextGlobal("re_acc_name", base, g_accounts[g_active].name, kRoom);
  qb_bridge::WriteTextGlobal("re_acc_draft", base, g_draft, kRoom);
  for (int i = 0; i < kMaxSlots; ++i) {
    const std::string val = (static_cast<size_t>(i) < g_accounts.size()) ? g_accounts[i].name : "";
    qb_bridge::WriteTextGlobal("re_acc_slot" + std::to_string(i), base, val, kRoom);
  }
  if (account_switched) {
    qb_bridge::WriteIntGlobal("re_acc_changed", base, 1);
  }
  qb_bridge::WriteIntGlobal("re_acc_req", base, 0);
  ready = true;
}

bool IsTyping() {
  return g_typing.load(std::memory_order_relaxed);
}

}  // namespace re_wor::de::accounts
