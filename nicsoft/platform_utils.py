"""
nicsoft/platform_utils.py — NicLink
Fonctions dépendantes du système d'exploitation (Linux/Windows/Mac).
Centralise les appels OS pour faciliter le portage multiplateforme.
"""

import sys
import subprocess


def stop_modem_manager() -> None:
    """Stoppe ModemManager — no-op sur les systèmes non-Linux."""
    if sys.platform != "linux":
        return
    try:
        # Commande sudo/systemctl fixe, sans entrée utilisateur ni réseau
        result = subprocess.run(["sudo", "systemctl", "stop", "ModemManager"], capture_output=True, timeout=5)  # noqa: S607  # nosec B603 B607
        if result.returncode == 0:
            print("[NicLink] ModemManager arrêté.")
    except (OSError, subprocess.TimeoutExpired):
        pass  # pas de sudo configuré (binaire absent) ou commande trop lente — pas bloquant


def start_modem_manager() -> None:
    """Relance ModemManager — no-op sur les systèmes non-Linux."""
    if sys.platform != "linux":
        return
    try:
        # Commande sudo/systemctl fixe, sans entrée utilisateur ni réseau
        subprocess.run(["sudo", "systemctl", "start", "ModemManager"], capture_output=True, timeout=5)  # noqa: S607  # nosec B603 B607
    except (OSError, subprocess.TimeoutExpired):
        pass  # pas de sudo configuré (binaire absent) ou commande trop lente — pas bloquant


def available_memory_bytes(meminfo_path: str = "/proc/meminfo") -> int | None:
    """Mémoire disponible (pas seulement libre : inclut le cache
    récupérable) en octets, ou None si elle n'a pas pu être déterminée —
    utilisé par le réglage Hash du moteur d'analyse après partie (issue
    #423). Aucune dépendance tierce (pas de psutil) : /proc/meminfo sous
    Linux (chemin personnalisable pour les tests), GlobalMemoryStatusEx via
    ctypes sous Windows."""
    if sys.platform == "linux":
        try:
            with open(meminfo_path, encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemAvailable:"):
                        return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            return None
        return None
    if sys.platform == "win32":
        try:
            import ctypes

            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _MEMORYSTATUSEX()
            status.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
                return None
            return int(status.ullAvailPhys)
        except (OSError, ValueError, AttributeError):
            return None
    return None
