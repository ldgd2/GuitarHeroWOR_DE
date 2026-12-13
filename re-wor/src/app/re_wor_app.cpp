#include "app/re_wor_app.hpp"
#include "core/path_resolver.hpp"
#include "core/crash_handler.hpp"
#include "core/timer_resolution.hpp"
#include "hooks/init/crt_init.hpp"
#include "integrations/discord/discord_rpc.hpp"
#include "mods/mod_preloader.hpp"
#include "mods/mod_vfs.hpp"
#include "mods/vfs_mod_loader.hpp"
#include "memory/memory_heaps.hpp"
#include "input/input_manager.hpp"
#include "input/input_factory.hpp"
#include "de/de_config.hpp"
#include "de/de_hooks.hpp"
#include "de/de_panel.hpp"
#include "de/qb_bridge.hpp"
#include "de/account_manager.hpp"
#include "de/gfx_options.hpp"
#include "de/edfx.hpp"
#include "de/ui3d.hpp"
#include "de/loading_anim.hpp"
#include "de/startup_controls.hpp"
#include "de/battle_input.hpp"
#include "de/render_sandbox.hpp"
#include "de/screenshot.hpp"
#include "de/d3d_tap.hpp"
#include "de/achievement_fx.hpp"
#include <rex/ui/presenter.h>
#ifdef _WIN32
#include <rex/ui/d3d12/d3d12_provider.h>
#endif
#include "nativegfx/hybrid/hybrid_pipeline.hpp"
#include "nativegfx/full/full_pipeline.hpp"
#include "nativegfx/backend/backend_factory.hpp"
#include "nativegfx/backend/d3d12/d3d12_device.hpp"
#include "plugins/ui_skin_replacer/ui_skin_replacer.hpp"
#include "diagnostics/stubs.hpp"
#include "generated/re_wor_init.h"
#include "generated/re_wor_pch.h"

#include <rex/audio/sdl/sdl_audio_system.h>
#include <rex/input/input_system.h>
#include <rex/ui/keybinds.h>
#include <rex/cvar.h>
#include <rex/system/xmemory.h>
#include <rex/filesystem.h>
#include <rex/chrono/clock.h>

#ifdef _WIN32
#include <windows.h>
#include <set>
#include <thread>
#endif

#ifdef REWOR_DEV
#include "diagnostics/stub_tracker.hpp"
#endif

ReWorApp::~ReWorApp() {
  re_wor::integrations::discord::shutdown();
}

void ReWorApp::OnConfigurePaths(rex::PathConfig& paths) {
  TRACE("[ReWorApp::OnConfigurePaths] Resolving application paths dynamically...");

  auto base_dir = re_wor::core::get_base_directory();
  auto assets_dir = re_wor::core::get_assets_directory();
  auto user_dir = re_wor::core::get_user_directory();
  auto cache_dir = re_wor::core::get_cache_directory();

  std::error_code ec;
  std::filesystem::create_directories(user_dir, ec);
  std::filesystem::create_directories(cache_dir, ec);

  paths.game_data_root = assets_dir;
  paths.user_data_root = user_dir;
  paths.cache_root = cache_dir;

  TRACE("[ReWorApp::OnConfigurePaths] Base Directory: " << base_dir.string());
  TRACE("[ReWorApp::OnConfigurePaths] Game Data Root: " << paths.game_data_root.string());
  TRACE("[ReWorApp::OnConfigurePaths] User Data Root: " << paths.user_data_root.string());
  TRACE("[ReWorApp::OnConfigurePaths] Cache Root:     " << paths.cache_root.string());
}

std::optional<rex::PathConfig> ReWorApp::OnFinalizePaths(
    const rex::PathConfig& defaults,
    std::function<void(rex::PathConfig)> resume) {
  (void)resume;
  rex::PathConfig paths = defaults;

  // Garantizar que game_data_root NUNCA esté vacío
  if (paths.game_data_root.empty() || !std::filesystem::is_directory(paths.game_data_root)) {
    paths.game_data_root = re_wor::core::get_assets_directory();
  }

  if (paths.user_data_root.empty()) {
    paths.user_data_root = re_wor::core::get_user_directory();
  }
  if (paths.cache_root.empty()) {
    paths.cache_root = re_wor::core::get_cache_directory();
  }

  TRACE("[ReWorApp::OnFinalizePaths] Final Game Root: " << paths.game_data_root.string());
  return paths;
}

void ReWorApp::OnPreSetup(rex::RuntimeConfig& config) {
  TRACE("[ReWorApp::OnPreSetup] Initializing audio and input systems");
  config.audio_factory = REX_AUDIO_BACKEND(rex::audio::sdl::SDLAudioSystem);

  // Configuracion de la Definitive Edition (controles, mods, dev).
  re_wor::de::Load();
  if (!std::filesystem::exists(re_wor::de::ConfigPath())) {
    re_wor::de::Save();  // crear el archivo con los valores por defecto
  }
  re_wor::de::SetLogFileOpens(re_wor::de::Get().dev.log_file_opens);
  re_wor::de::SetTraceProbes(re_wor::de::Get().perf.trace_probes);
#ifdef _WIN32
  // Por encima de lo normal (no "alta"): el juego no pierde CPU frente a programas en segundo
  // plano, sin quitarsela al audio ni a la entrada del sistema.
  if (re_wor::de::Get().perf.above_normal_priority) {
    SetPriorityClass(GetCurrentProcess(), ABOVE_NORMAL_PRIORITY_CLASS);
    TRACE("[Perf] Prioridad del proceso: por encima de lo normal");
  }
#endif

  // Entrada: SDL3 (XInput + DirectInput + HID) o XInput, guitarra por teclado,
  // teclado como mando (opcional) y NOP.
  config.input_factory = REX_INPUT_BACKEND(re_wor::input::CreateDefinitiveInputSystem);

  // rexglue-sdk 0.10 carga la GPU como plugin (rexgpu-<nombre>.dll) segun la
  // cvar `gpu_plugin`, que por defecto esta VACIA = sin emulacion de GPU.
  // Sin GPU no hay imagen y nunca llegan las interrupciones de VBlank, por lo
  // que el hilo de render del juego se queda esperando para siempre (pantalla
  // negra "colgada" durante la carga). El SDK viejo que usaba el release
  // enlazaba rex::graphics directamente, por eso alli si funcionaba.
  // Se respeta un valor explicito pasado por linea de comandos/TOML.
  if (!config.graphics && config.gpu_plugin.empty()) {
    config.gpu_plugin = "xenos";
    TRACE("[ReWorApp::OnPreSetup] gpu_plugin vacio -> usando 'xenos'");
  }

  // Optimizaciones de traduccion grafica para PC (Direct3D 12 - Hardware RTV & Cache):
  // RTV es el camino mas rapido y compatible para Nvidia, AMD e Intel (evita el costo de ROV).
  const auto& gfx = re_wor::de::Get().graphics;
  if (!gfx.render_target_path.empty()) {
    rex::cvar::SetFlagByName("render_target_path_d3d12", gfx.render_target_path);
  } else {
    rex::cvar::SetFlagByName("render_target_path_d3d12", "rtv");
  }
  const int eff_scale = std::clamp(gfx.resolution_scale, 1, 3);
  rex::cvar::SetFlagByName("draw_resolution_scale_x", std::to_string(eff_scale));
  rex::cvar::SetFlagByName("draw_resolution_scale_y", std::to_string(eff_scale));
  int cache_mb = gfx.texture_cache_mb > 0 ? gfx.texture_cache_mb : 1024;
  rex::cvar::SetFlagByName("texture_cache_memory_limit_soft", std::to_string(cache_mb));
  rex::cvar::SetFlagByName("texture_cache_memory_limit_hard", std::to_string(cache_mb * 2));
  if (gfx.async_pipeline_compile) {
    rex::cvar::SetFlagByName("d3d12_pipeline_creation_threads", "-1");
  }
  // Idioma del juego: lo que el sistema le dice (XGetLanguage / XConfig). 1 en, 3 de, 4 fr, 5 es, 6 it
  {
    const std::string lang = re_wor::de::Get().game.language;
    const char* id = lang == "es" ? "5" : lang == "fr" ? "4" : lang == "de" ? "3" : lang == "it" ? "6" : "1";
    // variables de entorno del proceso: las lee la DLL del SDK (xam_info.cpp, content_manager.cpp)
    const bool ok_lang = SetEnvironmentVariableA("REWOR_LANGUAGE", id) != 0;
    // WoR llama a la partida con el texto traducido (qs 0x7235ca15): sin esto, cada idioma tendria su propia
    // partida vacia. En disco siempre es "Progress" (la de ingles).
    const char* save = lang == "es" ? "Progreso" : lang == "fr" ? "Progression" : lang == "de" ? "Fortschritt"
                     : lang == "it" ? "Progressione" : "";
    const bool ok_save =
        SetEnvironmentVariableA("REWOR_SAVEGAME_ALIAS", *save ? (std::string(save) + "=Progress").c_str() : nullptr) != 0 ||
        !*save;
    TRACE("[Idioma] " << lang << " (XGetLanguage = " << id << ")" << (ok_lang && ok_save ? "" : " - el SDK no acepto el ajuste"));
  }
  // Opciones graficas del panel (pestana Graficos): todas son de arranque en el SDK
  re_wor::de::ApplyDisplayOptions(gfx);
  rex::cvar::SetFlagByName("d3d12_readback_resolve", "false");
  rex::cvar::SetFlagByName("d3d12_submit_on_primary_buffer_end", "true");
  rex::cvar::SetFlagByName("d3d12_bindless", "true");
  rex::cvar::SetFlagByName("d3d12_allow_variable_refresh_rate_and_tearing", "true");
  rex::cvar::SetFlagByName("d3d12_queue_priority", "1");
  rex::cvar::SetFlagByName("ignore_thread_priorities", "true");
  rex::cvar::SetFlagByName("ignore_thread_affinities", "true");
  rex::cvar::SetFlagByName("vulkan_allow_present_mode_mailbox", "true");
  rex::cvar::SetFlagByName("vulkan_allow_present_mode_immediate", "true");
}

void ReWorApp::OnPostSetup() {
  TRACE("[ReWorApp::OnPostSetup] XEX loaded, runtime ready");
  re_wor::de::accounts::ApplyActiveProfile();

  // RELOJ DEL GUEST (causa de la "camara lenta"):
  // El exe enlaza su PROPIA copia de rexcore (clock.cpp) y la DLL del runtime
  // otra. El runtime fija la frecuencia del guest a 50 MHz solo en la copia de
  // la DLL (KeQueryPerformanceFrequency devuelve 50 MHz), pero el codigo
  // recompilado lee `mftb` (REX_QUERY_TIMEBASE) de la copia del exe, que se
  // quedaba en la frecuencia del host (10 MHz). Resultado: el temporizador del
  // motor (Tmr) iba 5 veces mas lento que el audio/VBlank. Se sincroniza aqui
  // la copia del exe con el valor del runtime.
  {
    const uint64_t guest_hz = 50000000ull;
    rex::chrono::Clock::set_guest_tick_frequency(guest_hz);
    auto ratio = rex::chrono::Clock::guest_tick_ratio();
    TRACE("[ReWorApp::OnPostSetup] Reloj del guest (exe) = " << guest_hz << " Hz, ratio host->guest "
          << ratio.first << "/" << ratio.second);
  }

  // Diagnostico: buscar cabeceras FSB descifradas en la memoria del guest.
  // REWOR_SCAN_FSB=<carpeta>  -> cada 10 s vuelca 8 KB de cada "FSB4" encontrado.
  if (const char* scan_dir = std::getenv("REWOR_SCAN_FSB")) {
    uint8_t* membase = runtime() ? runtime()->virtual_membase() : nullptr;
    std::string dir = scan_dir;
    if (membase) {
      std::thread([membase, dir]() {
        std::set<std::string> seen;
        for (int pass = 0; pass < 30; ++pass) {
          std::this_thread::sleep_for(std::chrono::seconds(10));
          int found = 0;
          uint8_t* p = membase;
          uint8_t* end = membase + 0x100000000ull;
          MEMORY_BASIC_INFORMATION mbi;
          while (p < end && VirtualQuery(p, &mbi, sizeof(mbi))) {
            uint8_t* rb = static_cast<uint8_t*>(mbi.BaseAddress);
            uint8_t* re = rb + mbi.RegionSize;
            if (mbi.State == MEM_COMMIT && (mbi.Protect & (PAGE_READWRITE | PAGE_READONLY)) &&
                !(mbi.Protect & PAGE_GUARD)) {
              for (uint8_t* q = rb; q + 8192 <= re; q += 16) {
                if (q[0] == 'F' && q[1] == 'S' && q[2] == 'B' && q[3] == '4') {
                  std::string nm(reinterpret_cast<const char*>(q + 50), 30);
                  nm = nm.c_str();
                  if (!seen.insert(nm).second) continue;
                  uint32_t guest = static_cast<uint32_t>(q - membase);
                  char name[512];
                  std::snprintf(name, sizeof(name), "%s\\fsb_p%02d_%08X.bin", dir.c_str(), pass, guest);
                  if (FILE* f = std::fopen(name, "wb")) {
                    std::fwrite(q, 1, 8192, f);
                    std::fclose(f);
                  }
                  ++found;
                }
              }
            }
            p = re;
          }
          TRACE("[ScanFSB] pasada " << pass << ": " << found << " cabeceras FSB4");
        }
      }).detach();
    }
  }

  // Diagnostico: volcar la imagen del XEX cargada (0x82000000..) a disco.
  if (const char* dump = std::getenv("REWOR_DUMP_IMAGE")) {
    uint8_t* membase = runtime() ? runtime()->virtual_membase() : nullptr;
    if (membase) {
      std::string path = dump;
      int delay = 0;
      if (const char* d = std::getenv("REWOR_DUMP_DELAY")) delay = std::atoi(d);
      std::thread([membase, path, delay]() {
        std::this_thread::sleep_for(std::chrono::seconds(delay));
        if (FILE* f = std::fopen(path.c_str(), "wb")) {
          std::fwrite(membase + 0x82000000u, 1, 0x00C00000u, f);
          std::fclose(f);
        }
      }).detach();
    }
  }

  uint8_t* base = runtime()->virtual_membase();
  // captura de frames: imagen que muestra el emulador, para comparar con el render propio (tools/xfcplay)
  re_wor::de::framecap::SetGuestOutputCapture(
      [](void* ctx, uint32_t& w, uint32_t& h, size_t& stride, std::vector<uint8_t>& px) {
        auto* gs = static_cast<rex::Runtime*>(ctx)->graphics_system();
        auto* pr = gs ? gs->presenter() : nullptr;
        rex::ui::RawImage img;
        if (!pr || !pr->CaptureGuestOutput(img)) return false;
        w = img.width; h = img.height; stride = img.stride; px = std::move(img.data);
        return true;
      },
      runtime());
  // En el espacio de memoria del runtime, la memoria física de 512 MB de la GPU Xenos (0x00000000..0x1FFFFFFF)
  // reside en base + 0x100000000ull (ver rex/system/xmemory.h, TranslatePhysical / d3dtap::Phys).
  const uint8_t* phys_mem_base = base ? (base + 0x100000000ull) : nullptr;
  re_wor::nativegfx::HybridPipeline::Instance().SetGuestMemoryBase(phys_mem_base);
  re_wor::nativegfx::FullPipeline::Instance().SetGuestMemoryBase(phys_mem_base);

#ifdef _WIN32
  if (base) {
    VirtualAlloc(base, 0x10000, MEM_COMMIT, PAGE_READWRITE);
    std::memset(base, 0, 0x10000);
    TRACE("[ReWorApp::OnPostSetup] Pagina cero del guest mapeada como zona segura RW (0x0 - 0x10000)");
  }
#endif

  // Rellenar entradas nulas en la tabla de despacho
  re_wor::hooks::init::fill_dispatch_table(base);

  // Inicializar VFS Multi-Root
  re_wor::mods::initialize_mod_vfs(runtime());

  // Inicializar cargador VFS 5-tier y expansión de memoria a 4GB
  re_wor::mods::ModLoaderConfig mod_cfg;
  auto mods_dir = re_wor::core::get_mods_directory();
  auto assets_dir = re_wor::core::get_assets_directory();
  mod_cfg.baked_data_path = mods_dir / "baked" / "data";
  mod_cfg.raw_data_path = mods_dir / "raw" / "data";
  mod_cfg.song_mods_path = mods_dir / "song";
  mod_cfg.characters_mods_path = mods_dir / "characters";
  mod_cfg.venues_mods_path = mods_dir / "venues";
  mod_cfg.base_mods_path = mods_dir;
  mod_cfg.pak_mods_path = assets_dir / "data" / "pak" / "mods";
  mod_cfg.pak_mods_characters_path = assets_dir / "data" / "pak" / "mods" / "characters";
  mod_cfg.pak_mods_song_path = assets_dir / "data" / "pak" / "mods" / "song";
  mod_cfg.pak_mods_venues_path = assets_dir / "data" / "pak" / "mods" / "venues";
  mod_cfg.assets_data_path = assets_dir / "data";
  mod_cfg.assets_path = assets_dir;

  re_wor::mods::InitializeVFSModLoader(runtime(), mod_cfg);
  re_wor::mods::PreloadAllMods(mods_dir);

  // Inicializar orquestador de Entrada unificada (Guitarras, Baterías, Bajo, Micrófono, Gamepad)
  re_wor::input::InputManager::Instance().Initialize(runtime());

  // Discord Rich Presence
  re_wor::integrations::discord::initialize();
  re_wor::integrations::discord::update();

  // Pantalla completa (tecla configurable en [hotkeys], por defecto F11)
  rex::ui::RegisterBind("fullscreen_toggle", re_wor::de::HotkeyOr(re_wor::de::Get().hotkeys.fullscreen, "F11"),
                        "Toggle fullscreen", [this]() {
    window()->SetFullscreen(!window()->IsFullscreen());
  });

  // Saltar la intro (videos del arranque) con F ([hotkeys].skip_intro)
  rex::ui::RegisterBind("bind_skip_intro", re_wor::de::HotkeyOr(re_wor::de::Get().hotkeys.skip_intro, "F"),
                        "Saltar intro", []() { re_wor::de::RequestSkipIntro(); });

  // Inicializar estado de DebugBuild y rendimiento desde configuracion
  re_wor::de::qb_bridge::SetDebugBuild(re_wor::de::Get().dev.debug_build);
  re_wor::de::qb_bridge::StartServer(re_wor::de::Get().dev.bridge_port);   // puerto local para el editor
  // memoria del juego para los scripts propios (qb/*.qb.xen); se reserva una vez y no se libera
  re_wor::de::qb_bridge::SetGuestAllocator([rt = runtime()](uint32_t size) -> uint32_t {
    return rt && rt->memory() ? rt->memory()->SystemHeapAlloc(size, 0x20) : 0;
  });
  // 'vsync' del SDK es el reloj de VBlank del juego (no el del monitor): apagado gira a 1000 Hz y da
  // tirones, asi que se deja siempre encendido. La frecuencia del juego es [graphics] refresh_hz
  // (video_mode_refresh_rate, en ApplyDisplayOptions) y el VSync del monitor es [graphics] vsync.
  rex::cvar::SetFlagByName("vsync", "true");

#ifdef REWOR_DEV
  re_wor::diagnostics::StubTracker::instance().start_reporter(5);
#endif

  re_wor::de::sandbox::Install();

  // Inicializar plugin de sustitucion de skins / texturas en tiempo real
  std::string active_theme;
  {
    std::lock_guard cfg_lock(re_wor::de::Mutex());
    active_theme = re_wor::de::Get().game.ui_theme;
  }
  if (!active_theme.empty()) {
    auto theme_dir = re_wor::core::get_mods_directory() / "ui" / active_theme;
    re_wor::plugins::UiSkinReplacer::Instance().Initialize(theme_dir);
  }

  TRACE("[ReWorApp::OnPostSetup] Setup completed successfully");
}

std::unique_ptr<rex::ui::AchievementNotificationDialog>
ReWorApp::CreateAchievementNotificationDialog() {
  if (!imgui_drawer() || !immediate_drawer() || !runtime()) {
    return nullptr;
  }
  return std::make_unique<re_wor::de::achievementfx::XboxToastDialog>(
      imgui_drawer(), immediate_drawer(), runtime());
}

void ReWorApp::OnCreateDialogs(rex::ui::ImGuiDrawer* imgui) {
  re_wor::de::CreateFpsCounter(imgui);   // [graphics] show_fps (Options > Graphics > Show FPS)
  // Panel de la Definitive Edition (controles, mods, musica/skins, dev). Tecla en [hotkeys].panel.
  const auto& hk = re_wor::de::Get().hotkeys;
  rex::ui::RegisterBind("bind_de_panel", re_wor::de::HotkeyOr(hk.panel, "F8"), "Panel Definitive Edition",
                        [this, imgui]() { re_wor::de::DePanelDialog::Toggle(imgui, runtime()); });

  // C: captura de pantalla del juego -> PNG en <juego>/capturas/ (tecla configurable: bind_screenshot)
  re_wor::de::screenshot::Install(runtime(), window() ? window()->GetNativeWindowHandle() : nullptr);

  // F9/F10: prueba de la animacion de logros Xbox One (no desbloquea nada real)
  rex::ui::RegisterBind("bind_ach_test", "F9", "Probar logro (normal)",
                        [this]() { re_wor::de::achievementfx::TriggerTest(runtime(), false); });
  rex::ui::RegisterBind("bind_ach_test_rare", "F10", "Probar logro (rare)",
                        [this]() { re_wor::de::achievementfx::TriggerTest(runtime(), true); });

  // Capa de efectos del editor de canciones (EDFX): siempre presente, solo dibuja durante las canciones que
  // traen un .edfx. Se borra sola con el drawer.
  new re_wor::de::edfx::EdfxOverlay(imgui);
  // Interfaces 3D de DE Studio (ui3d/<nombre>/scene.ui3d): solo dibuja las que un script ha abierto.
  re_wor::de::ui3d::SetRuntime(runtime());
  re_wor::de::battle_input::SetRuntime(runtime());
  new re_wor::de::ui3d::Ui3dOverlay(imgui);
  new re_wor::de::loading_anim::LoadingAnimOverlay(imgui);
  // Desactivar atajos de menus de pruebas/debug del SDK (F7, F9, F10, F12, Backtick)
  for (const char* name : {"bind_debug_overlay", "bind_settings", "bind_console", "bind_achievements"}) {
    rex::ui::UnregisterBind(name);
  }
#ifdef _WIN32
  HWND hwnd = static_cast<HWND>(window()->GetNativeWindowHandle());
  if (hwnd) {
    HICON icon = LoadIconA(GetModuleHandleA(NULL), "IDI_ICON1");
    if (icon) {
      SendMessageA(hwnd, WM_SETICON, ICON_BIG, (LPARAM)icon);
      SendMessageA(hwnd, WM_SETICON, ICON_SMALL, (LPARAM)icon);
    }

    // Inicializar renderizado nativo (Fase 3: Hibrido / Fase 4: Completo en D3D11 / D3D12 / Vulkan)
    const auto& gfx = re_wor::de::Get().graphics;
    const char* native_env = std::getenv("REWOR_NATIVE_GFX");
    // El render nativo aun no presenta en la ventana: dibuja cada frame por segunda vez y nadie lo ve (menos FPS y la GPU
    // mas caliente). Solo para desarrollarlo, con REWOR_NATIVE_GFX=1; lo que diga pipeline_mode no lo enciende.
    bool native_active = native_env && (std::strcmp(native_env, "1") == 0 || std::strcmp(native_env, "true") == 0);
    if (native_active) {
      if (runtime() && runtime()->graphics_system() && runtime()->graphics_system()->provider()) {
        auto* d3d12_prov = static_cast<rex::ui::d3d12::D3D12Provider*>(runtime()->graphics_system()->provider());
        if (d3d12_prov && d3d12_prov->GetDevice()) {
          re_wor::nativegfx::D3D12DeviceContext::SetExternalDeviceAndQueue(
              d3d12_prov->GetDevice(), d3d12_prov->GetDirectQueue());
        }
      }
      auto backend = re_wor::nativegfx::BackendFactory::ParseBackendType(gfx.backend);
      uint32_t width = 1920, height = 1080;
      const std::string& res = gfx.resolution;
      if (res == "720p") { width = 1280; height = 720; }
      else if (res == "768p" || res == "1366x768") { width = 1366; height = 768; }
      else if (res == "900p" || res == "1600x900") { width = 1600; height = 900; }
      else if (res == "1080p" || res == "1920x1080") { width = 1920; height = 1080; }
      else if (res == "1200p" || res == "1920x1200") { width = 1920; height = 1200; }
      else if (res == "2560x1080") { width = 2560; height = 1080; }
      else if (res == "1440p" || res == "2560x1440") { width = 2560; height = 1440; }
      else if (res == "2560x1600") { width = 2560; height = 1600; }
      else if (res == "3440x1440") { width = 3440; height = 1440; }
      else if (res == "4k" || res == "3840x2160") { width = 3840; height = 2160; }
      else {
        auto x_pos = res.find('x');
        bool parsed = false;
        if (x_pos != std::string::npos && x_pos > 0 && x_pos + 1 < res.size()) {
          try {
            uint32_t rw = std::stoul(res.substr(0, x_pos));
            uint32_t rh = std::stoul(res.substr(x_pos + 1));
            if (rw >= 640 && rh >= 480) { width = rw; height = rh; parsed = true; }
          } catch (...) {}
        }
        if (!parsed) {
          uint32_t phys_w = window()->GetActualPhysicalWidth();
          uint32_t phys_h = window()->GetActualPhysicalHeight();
          if (phys_w > 0 && phys_h > 0) {
            width = phys_w;
            height = phys_h;
          }
        }
      }

      if (gfx.pipeline_mode == "hybrid") {
        re_wor::nativegfx::HybridPipeline::Instance().Initialize(nullptr, backend, width, height);
        TRACE("[NativeGFX] Pipeline hibrido (Fase 3) inicializado con backend " << gfx.backend << " (" << width << "x" << height << ")");
      } else {
        re_wor::nativegfx::FullPipeline::Instance().Initialize(nullptr, backend, width, height);
        if (auto* ren = re_wor::nativegfx::FullPipeline::Instance().GetRenderer()) {
          ren->SetVSync(gfx.vsync);
          uint32_t aniso = 1;
          switch (gfx.aniso) {
            case 1: aniso = 2; break;
            case 2: aniso = 4; break;
            case 3: aniso = 8; break;
            case 4: aniso = 16; break;
            default:
              aniso = (gfx.aniso >= 16) ? 16 : (gfx.aniso >= 8) ? 8 : (gfx.aniso >= 4) ? 4 : (gfx.aniso >= 2) ? 2 : 1;
              break;
          }
          ren->SetAnisotropy(aniso);
        }
        TRACE("[NativeGFX] Pipeline nativo completo (Fase 4) inicializado con backend " << gfx.backend << " (" << width << "x" << height << ")");
      }
    }
  }
#endif
  // Modo de pantalla elegido en Options > Graphics (0 ventana, 1 sin bordes, 2 exclusiva).
  // Antes se forzaba ventana aqui y la opcion no servia de nada.
  window()->SetFullscreen(re_wor::de::Get().graphics.window_mode > 0);
  TRACE("[Graficos] ventana: modo " << re_wor::de::Get().graphics.window_mode << ", resolucion '"
        << re_wor::de::Get().graphics.resolution << "'");
}

void ReWorApp::LaunchModule() {
  if (re_wor::de::StartupControlsDialog::NeedsSetup() && imgui_drawer()) {
    TRACE("[StartupControls] Jugador 1 sin teclado ni mando configurado -> esperando configuracion antes de lanzar el juego");
    re_wor::de::StartupControlsDialog::Open(imgui_drawer(), runtime(), [this]() {
      TRACE("[StartupControls] Controles guardados -> lanzando el juego ahora");
      rex::ReXApp::LaunchModule();
    });
    return;
  }
  rex::ReXApp::LaunchModule();
}

void ReWorApp::OnGuestThreadExit(rex::system::XThread* thread) {
  uint32_t thread_id = thread ? thread->thread_id() : 0;
  TRACE("[ReWorApp::OnGuestThreadExit] Guest thread 0x" << std::hex << thread_id << " exited");
  re_wor::core::flush_trace();
}

void ReWorApp::OnShutdown() {
  TRACE("[ReWorApp::OnShutdown] Application shutting down");
  re_wor::nativegfx::FullPipeline::Instance().Shutdown();
  re_wor::nativegfx::HybridPipeline::Instance().Shutdown();
  re_wor::core::flush_trace();
  re_wor::core::disable_high_resolution_timer();
}

std::unique_ptr<rex::ui::WindowedApp> ReWorApp::Create(
    rex::ui::WindowedAppContext& ctx) {
  re_wor::core::install_crash_handlers();
  // Antes que cualquier hilo del juego: sin esto todo el audio va lento.
  re_wor::core::enable_high_resolution_timer();

  TRACE("[ReWorApp::Create] Constructing ReWorApp");
  auto app = std::unique_ptr<ReWorApp>(new ReWorApp(
      ctx, "Guitar Hero Warriors of Rock",
      {REX_CODE_BASE, REX_CODE_SIZE, REX_IMAGE_BASE,
       REX_IMAGE_SIZE, PPCFuncMappings}));
  TRACE("[ReWorApp::Create] Done");
  return app;
}

