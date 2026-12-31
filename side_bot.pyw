"""
Windowless launcher for SideBotApp (runs via pythonw.exe with no terminal window).
"""

import ctypes
import tkinter as tk
from side_bot import SideBotApp

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

if __name__ == "__main__":
    root = tk.Tk()
    SideBotApp(root)
    root.mainloop()
