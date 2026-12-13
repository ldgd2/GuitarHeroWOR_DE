// CAPTURAS DE PANTALLA (tecla C). Ver screenshot.hpp.
#include "de/screenshot.hpp"

#include <cstdio>
#include <ctime>
#include <filesystem>
#include <string>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#include <wincodec.h>
#include <wrl/client.h>
#include <objbase.h>
#endif

#include <rex/runtime.h>
#include <rex/system/interfaces/graphics.h>
#include <rex/ui/keybinds.h>
#include <rex/ui/presenter.h>

#include "core/crash_handler.hpp"
#include "core/path_resolver.hpp"

namespace re_wor::de::screenshot {
namespace {

rex::Runtime* g_runtime = nullptr;
void* g_window = nullptr;

// Escribe un PNG sin perdida con WIC. bgra=true espera pixeles B,G,R,A (BitBlt); si no, R,G,B,A.
bool WritePng(const std::filesystem::path& path, uint32_t w, uint32_t h, size_t stride,
              const uint8_t* px, bool bgra) {
#ifdef _WIN32
  using Microsoft::WRL::ComPtr;
  ComPtr<IWICImagingFactory> wic;
  if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&wic))))
    return false;
  ComPtr<IWICStream> stream;
  if (FAILED(wic->CreateStream(&stream)) ||
      FAILED(stream->InitializeFromFilename(path.wstring().c_str(), GENERIC_WRITE)))
    return false;
  ComPtr<IWICBitmapEncoder> enc;
  ComPtr<IWICBitmapFrameEncode> frame;
  if (FAILED(wic->CreateEncoder(GUID_ContainerFormatPng, nullptr, &enc)) ||
      FAILED(enc->Initialize(stream.Get(), WICBitmapEncoderNoCache)) ||
      FAILED(enc->CreateNewFrame(&frame, nullptr)) || FAILED(frame->Initialize(nullptr)) ||
      FAILED(frame->SetSize(w, h)))
    return false;
  WICPixelFormatGUID pf = bgra ? GUID_WICPixelFormat32bppBGRA : GUID_WICPixelFormat32bppRGBA;
  if (FAILED(frame->SetPixelFormat(&pf))) return false;
  if (FAILED(frame->WritePixels(h, UINT(stride), UINT(stride * h), const_cast<BYTE*>(px)))) return false;
  if (FAILED(frame->Commit()) || FAILED(enc->Commit())) return false;
  return true;
#else
  (void)path; (void)w; (void)h; (void)stride; (void)px; (void)bgra;
  return false;
#endif
}

// Imagen nativa del guest (resolucion interna del juego, sin menus ni overlays).
bool CaptureGuest(std::vector<uint8_t>& px, uint32_t& w, uint32_t& h, size_t& stride) {
  auto* gs = g_runtime ? g_runtime->graphics_system() : nullptr;
  auto* pr = gs ? gs->presenter() : nullptr;
  rex::ui::RawImage img;
  if (!pr || !pr->CaptureGuestOutput(img)) return false;
  if (!img.width || !img.height || img.data.size() < img.stride * img.height) return false;
  // RawImage viene en R8 G8 B8 X8; WIC quiere RGBA con alfa definido.
  px.assign(img.data.begin(), img.data.begin() + img.stride * img.height);
  for (size_t i = 3; i < px.size(); i += 4) px[i] = 255;
  w = img.width;
  h = img.height;
  stride = img.stride;
  return true;
}

// Respaldo: la ventana tal como se ve (BitBlt del area cliente -> BGRA).
bool CaptureWindow(std::vector<uint8_t>& px, uint32_t& w, uint32_t& h, size_t& stride) {
#ifdef _WIN32
  HWND hwnd = static_cast<HWND>(g_window);
  if (!hwnd || !IsWindow(hwnd)) return false;
  RECT rc{};
  GetClientRect(hwnd, &rc);
  const int iw = rc.right - rc.left, ih = rc.bottom - rc.top;
  if (iw <= 0 || ih <= 0) return false;
  POINT origin{0, 0};
  ClientToScreen(hwnd, &origin);

  HDC hdc_screen = GetDC(nullptr);
  HDC hdc_mem = CreateCompatibleDC(hdc_screen);
  HBITMAP bmp = CreateCompatibleBitmap(hdc_screen, iw, ih);
  HGDIOBJ old_bmp = SelectObject(hdc_mem, bmp);
  const BOOL ok = BitBlt(hdc_mem, 0, 0, iw, ih, hdc_screen, origin.x, origin.y, SRCCOPY | CAPTUREBLT);

  px.assign(size_t(iw) * ih * 4, 0);
  if (ok) {
    BITMAPINFOHEADER bih{};
    bih.biSize = sizeof(bih);
    bih.biWidth = iw;
    bih.biHeight = -ih;   // arriba abajo
    bih.biPlanes = 1;
    bih.biBitCount = 32;
    bih.biCompression = BI_RGB;
    BITMAPINFO bi{};
    bi.bmiHeader = bih;
    GetDIBits(hdc_mem, bmp, 0, ih, px.data(), &bi, DIB_RGB_COLORS);
  }
  SelectObject(hdc_mem, old_bmp);
  DeleteObject(bmp);
  DeleteDC(hdc_mem);
  ReleaseDC(nullptr, hdc_screen);
  if (!ok) return false;
  w = uint32_t(iw);
  h = uint32_t(ih);
  stride = size_t(iw) * 4;
  return true;
#else
  (void)px; (void)w; (void)h; (void)stride;
  return false;
#endif
}

void Capture() {
  std::vector<uint8_t> px;
  uint32_t w = 0, h = 0;
  size_t stride = 0;
  bool from_guest = CaptureGuest(px, w, h, stride);
  if (!from_guest) {
    if (!CaptureWindow(px, w, h, stride)) {
      TRACE("[Captura] No se pudo obtener la imagen del juego");
      return;
    }
  }

  std::error_code ec;
  const auto dir = re_wor::core::get_base_directory() / "capturas";
  std::filesystem::create_directories(dir, ec);

  char stamp[32];
  std::time_t now = std::time(nullptr);
  std::tm tm{};
#ifdef _WIN32
  localtime_s(&tm, &now);
#else
  localtime_r(&now, &tm);
#endif
  std::strftime(stamp, sizeof(stamp), "%Y%m%d_%H%M%S", &tm);
  const auto path = dir / (std::string("captura_") + stamp + ".png");

  if (!WritePng(path, w, h, stride, px.data(), !from_guest)) {
    TRACE("[Captura] No se pudo escribir " << path.string());
    return;
  }
  TRACE("[Captura] " << path.string() << " (" << w << "x" << h << (from_guest ? ", guest" : ", ventana") << ")");
}

}  // namespace

void Install(rex::Runtime* runtime, void* native_window) {
  g_runtime = runtime;
  g_window = native_window;
  rex::ui::RegisterBind("bind_screenshot", "C", "Captura de pantalla del juego (PNG en capturas/)",
                        []() { Capture(); });
}

}  // namespace re_wor::de::screenshot
