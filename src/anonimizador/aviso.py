"""Aviso pequeño en la esquina de la pantalla mientras el programa tarda en abrirse.

Para que un doble clic nunca parezca que «no hace nada»: una ventanita de Windows abajo a la
derecha, encima de la barra de tareas, con el nombre del programa y una frase. No tiene botones ni
hace falta pulsarla: se cierra sola cuando se abre la ventana del programa (o al terminar el
proceso). Solo Win32 por ctypes (nada de tkinter, que no va en el paquete) y sin red.

Con `retraso`, solo aparece si el arranque tarda más que eso: lo normal es no verla nunca.

Cuando quien espera no es este proceso (se relanza tras una actualización, ver
actualizaciones.relanzar_despues), el aviso lo muestra el PowerShell que relanza, y el programa le
dice que ya tiene la ventana abierta con el evento EVENTO_VENTANA_ABIERTA.
"""

from __future__ import annotations

import sys
import threading
import time

TITULO = "Anonimizador"
EVENTO_VENTANA_ABIERTA = "Local\\Anonimizador-ventana-abierta"
MAXIMO = 150   # pase lo que pase, el aviso no se queda más de esto


def tema_oscuro() -> bool:
    """Windows con las aplicaciones en modo oscuro (Configuración › Personalización › Colores)."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def avisar_ventana_abierta() -> None:
    """Dice al PowerShell que relanza el programa tras una actualización (si hay uno esperando) que
    la ventana ya está abierta, para que quite su aviso. Sin nadie esperando, no hace nada."""
    if sys.platform != "win32":
        return
    import ctypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenEventW.restype = ctypes.c_void_p
    h = k32.OpenEventW(0x0002, False, EVENTO_VENTANA_ABIERTA)  # EVENT_MODIFY_STATE
    if h:
        k32.SetEvent(ctypes.c_void_p(h))
        k32.CloseHandle(ctypes.c_void_p(h))


class Aviso:
    """aviso = Aviso("Abriendo…", retraso=1.5).mostrar(); …; aviso.cerrar(). Nunca bloquea: la
    ventana vive en un hilo propio (daemon) y se va con el proceso."""

    def __init__(self, texto: str, retraso: float = 0.0, maximo: float = MAXIMO) -> None:
        self.texto = texto
        self.retraso, self.maximo = retraso, maximo
        self._cerrar = threading.Event()
        self._cambio = threading.Event()
        self.visto = False          # si llegó a salir en pantalla
        self._hilo: threading.Thread | None = None

    def mostrar(self) -> Aviso:
        if sys.platform == "win32" and self._hilo is None:
            self._hilo = threading.Thread(target=self._vivir, name="aviso", daemon=True)
            self._hilo.start()
        return self

    def cambiar(self, texto: str) -> None:
        self.texto = texto
        self._cambio.set()

    def cerrar(self) -> None:
        self._cerrar.set()

    @property
    def cerrado(self) -> bool:
        return self._cerrar.is_set()

    def _vivir(self) -> None:
        if self._cerrar.wait(self.retraso):
            return   # se abrió antes del retraso: no hace falta enseñar nada
        try:
            _ventana(self)
        except Exception:  # noqa: BLE001 — el aviso nunca puede impedir que se abra el programa
            pass


# ---------------------------------------------------------------- la ventana (Win32)

_clase_registrada = False
_avisos: dict[int, tuple] = {}   # hwnd -> (aviso, pintar)
_proc_ref = None   # el WNDPROC tiene que seguir vivo mientras exista la clase


def _ventana(aviso: Aviso) -> None:
    global _clase_registrada, _proc_ref
    import ctypes
    from ctypes import wintypes

    u32, g32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32")
    k32 = ctypes.WinDLL("kernel32")
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR),
                    ("hIconSm", wintypes.HICON)]

    class PAINTSTRUCT(ctypes.Structure):
        _fields_ = [("hdc", wintypes.HDC), ("fErase", wintypes.BOOL), ("rcPaint", wintypes.RECT),
                    ("fRestore", wintypes.BOOL), ("fIncUpdate", wintypes.BOOL),
                    ("rgbReserved", ctypes.c_byte * 32)]

    u32.DefWindowProcW.restype = LRESULT
    u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u32.CreateWindowExW.restype = wintypes.HWND
    u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    u32.BeginPaint.restype = wintypes.HDC
    u32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
    u32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
    u32.DrawTextW.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int, ctypes.POINTER(wintypes.RECT),
                              wintypes.UINT]
    u32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.HBRUSH]
    u32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, wintypes.LPVOID]
    u32.InvalidateRect.argtypes = [wintypes.HWND, wintypes.LPVOID, wintypes.BOOL]
    u32.DestroyWindow.argtypes = [wintypes.HWND]
    u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    g32.CreateFontW.restype = wintypes.HFONT
    g32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
    g32.SelectObject.restype = wintypes.HGDIOBJ
    g32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    g32.SetTextColor.argtypes = [wintypes.HDC, wintypes.COLORREF]
    g32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
    g32.CreateSolidBrush.restype = wintypes.HBRUSH
    g32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
    g32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    k32.GetModuleHandleW.restype = wintypes.HMODULE
    u32.LoadCursorW.restype = wintypes.HANDLE

    # Nítido con la pantalla escalada (solo este hilo: el resto del programa no tiene ventanas)
    try:
        u32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))   # PER_MONITOR_AWARE_V2
        escala = u32.GetDpiForSystem() / 96
    except (AttributeError, OSError):
        escala = 1.0

    def px(n: float) -> int:
        return round(n * escala)

    oscuro = tema_oscuro()
    rgb = lambda r, g, b: r | (g << 8) | (b << 16)  # noqa: E731
    fondo = g32.CreateSolidBrush(rgb(43, 43, 43) if oscuro else rgb(249, 249, 249))
    color_titulo = rgb(255, 255, 255) if oscuro else rgb(26, 26, 26)
    color_texto = rgb(220, 220, 220) if oscuro else rgb(60, 60, 60)
    letra = lambda alto, peso: g32.CreateFontW(-px(alto), 0, 0, 0, peso, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")  # noqa: E731
    f_titulo, f_texto = letra(14, 600), letra(14, 400)
    ancho, alto, margen = px(380), px(92), px(16)

    def pintar(hwnd) -> None:
        ps = PAINTSTRUCT()
        hdc = u32.BeginPaint(hwnd, ctypes.byref(ps))
        r = wintypes.RECT()
        u32.GetClientRect(hwnd, ctypes.byref(r))
        u32.FillRect(hdc, ctypes.byref(r), fondo)
        g32.SetBkMode(hdc, 1)   # TRANSPARENT
        t = wintypes.RECT(px(16), px(12), r.right - px(16), px(34))
        g32.SelectObject(hdc, f_titulo)
        g32.SetTextColor(hdc, color_titulo)
        u32.DrawTextW(hdc, TITULO, -1, ctypes.byref(t), 0x20 | 0x800 | 0x8000)   # SINGLELINE|NOPREFIX|END_ELLIPSIS
        m = wintypes.RECT(px(16), px(36), r.right - px(16), r.bottom - px(8))
        g32.SelectObject(hdc, f_texto)
        g32.SetTextColor(hdc, color_texto)
        u32.DrawTextW(hdc, aviso.texto, -1, ctypes.byref(m), 0x10 | 0x800 | 0x8000)  # WORDBREAK
        u32.EndPaint(hwnd, ctypes.byref(ps))

    def proc(hwnd, msg, wparam, lparam):
        a, pinta = _avisos.get(hwnd, (None, None))
        if msg == 0x000F and pinta:   # WM_PAINT
            pinta(hwnd)
            return 0
        if msg == 0x0113:   # WM_TIMER: ¿cerrar o cambiar el texto?
            if a is None or a._cerrar.is_set() or time.monotonic() > a._fin:
                u32.DestroyWindow(hwnd)
            elif a._cambio.is_set():
                a._cambio.clear()
                u32.InvalidateRect(hwnd, None, True)
            return 0
        if msg == 0x0021:   # WM_MOUSEACTIVATE: pulsarla no le quita el foco a nadie
            return 3        # MA_NOACTIVATE
        if msg == 0x0002:   # WM_DESTROY
            _avisos.pop(hwnd, None)
            u32.PostQuitMessage(0)
            return 0
        return u32.DefWindowProcW(hwnd, msg, wparam, lparam)

    instancia = k32.GetModuleHandleW(None)
    clase = "AnonimizadorAviso"
    if not _clase_registrada:
        _proc_ref = WNDPROC(proc)
        wc = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=_proc_ref, hInstance=instancia,
                         hCursor=u32.LoadCursorW(None, ctypes.c_void_p(32512)), lpszClassName=clase)
        if not u32.RegisterClassExW(ctypes.byref(wc)):
            return
        _clase_registrada = True

    area = wintypes.RECT()
    u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)   # SPI_GETWORKAREA
    x, y = area.right - ancho - margen, area.bottom - alto - margen
    # Sin barra de título, encima de todo, fuera de la barra de tareas y sin quitar el foco
    hwnd = u32.CreateWindowExW(0x8 | 0x80 | 0x08000000, clase, TITULO, 0x80000000 | 0x00800000,
                               x, y, ancho, alto, None, None, instancia, None)
    if not hwnd:
        return
    aviso._fin = time.monotonic() + aviso.maximo
    _avisos[hwnd] = (aviso, pintar)
    try:   # esquinas redondeadas de Windows 11 (en Windows 10 no hace nada)
        pref = ctypes.c_int(2)
        ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(pref), 4)
    except OSError:
        pass
    u32.SetTimer(hwnd, 1, 150, None)
    if aviso._cerrar.is_set():
        u32.DestroyWindow(hwnd)
    else:
        u32.ShowWindow(hwnd, 4)   # SW_SHOWNOACTIVATE
        aviso.visto = True
    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(ctypes.byref(msg))
        u32.DispatchMessageW(ctypes.byref(msg))
    for objeto in (fondo, f_titulo, f_texto):
        g32.DeleteObject(objeto)
