"""
Windowless launcher for SideBotApp (runs via pythonw.exe with no terminal window).
"""

import tkinter as tk
from side_bot import SideBotApp

if __name__ == "__main__":
    root = tk.Tk()
    SideBotApp(root)
    root.mainloop()
