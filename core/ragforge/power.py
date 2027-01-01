"""Windows 11 pasa a los núcleos de bajo consumo los procesos sin ventana visible, como el servicio del chat.

En un i5-13420H, releer 48 fragmentos pasaba de 5 a 90 segundos. Un proceso puede pedir que no se le aplique.
"""
import sys


def full_speed() -> bool:
    """Desactiva el modo de eficiencia solo para este proceso. False si no es Windows o no lo admite."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("version", wintypes.ULONG), ("control", wintypes.ULONG), ("state", wintypes.ULONG)]

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    # control=1: lo decide el proceso; state=0: desactivado.
    wanted = PowerThrottling(1, 1, 0)
    return bool(kernel32.SetProcessInformation(kernel32.GetCurrentProcess(), 4,  # 4 = ProcessPowerThrottling
                                               ctypes.byref(wanted), ctypes.sizeof(wanted)))
