"""Set this process (and the Geant4 workers it starts, which inherit it) to below-normal priority on Windows."""
import ctypes, sys
if sys.platform == "win32":
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
