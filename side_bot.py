"""
Side-Panel Offline Assistant (tkinter + Ollama gemma4:e2b).
Docks to the right side of your screen so you can code side-by-side.
Zero external dependencies — uses Python standard library only.
"""

import ctypes
import os
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, simpledialog, ttk

from offline_bot import MODES, capture_screen, encode_image, set_alarm, smart_reply

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


class SideBotApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Offline Side Bot (gemma4:e2b)")

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        dpi_scale = self.root.winfo_fpixels("1i") / 96.0
        panel_w = int(460 * dpi_scale)
        panel_h = screen_h - int(60 * dpi_scale)
        self.root.geometry(f"{panel_w}x{panel_h}+{screen_w - panel_w - 8}+10")
        self.root.attributes("-topmost", True)

        self.mode_var = tk.StringVar(value="1")
        self.topmost_var = tk.BooleanVar(value=True)
        self.watch_var = tk.BooleanVar(value=True)
        self.watch_dir = os.getcwd()
        self.attached_image: str | None = None
        self.messages: list[dict] = []
        self._file_mtimes: dict[str, float] = {}
        self._is_busy = False

        self._apply_theme()
        self._build_ui()
        self._reset_session()
        self._snapshot_workspace()
        self.root.after(2000, self._poll_workspace)

    def _apply_theme(self) -> None:
        """Apply a modern dark theme using ttk 'clam' style."""
        self.root.configure(bg="#1e1e2e")
        style = ttk.Style(self.root)
        style.theme_use("clam")

        bg = "#1e1e2e"
        surface = "#2b2b3d"
        surface_hover = "#3b3b52"
        fg = "#cdd6f4"
        accent = "#89b4fa"
        accent_hover = "#74c7ec"

        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=fg, font=("Segoe UI", 9))
        style.configure(
            "TCheckbutton",
            background=bg,
            foreground=fg,
            font=("Segoe UI", 9),
        )
        style.map(
            "TCheckbutton",
            background=[("active", bg)],
            foreground=[("active", accent)],
        )
        style.configure(
            "TButton",
            background=surface,
            foreground=fg,
            borderwidth=0,
            focusthickness=0,
            padding=(8, 5),
            font=("Segoe UI", 9),
        )
        style.map(
            "TButton",
            background=[("active", surface_hover), ("pressed", surface_hover)],
            foreground=[("active", "#ffffff")],
        )
        style.configure(
            "Accent.TButton",
            background=accent,
            foreground="#11111b",
            borderwidth=0,
            padding=(12, 5),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", accent_hover), ("disabled", surface)],
            foreground=[("disabled", "#6c7086")],
        )
        style.configure(
            "TCombobox",
            fieldbackground=surface,
            background=surface,
            foreground=fg,
            arrowcolor=fg,
            borderwidth=0,
            padding=4,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", surface)],
            foreground=[("readonly", fg)],
            selectbackground=[("readonly", surface)],
            selectforeground=[("readonly", fg)],
        )

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=6)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Mode:").pack(side=tk.LEFT)
        mode_menu = ttk.Combobox(
            top,
            textvariable=self.mode_var,
            values=[f"{k}. {v[0]}" for k, v in MODES.items()],
            state="readonly",
            width=12,
        )
        mode_menu.current(0)
        mode_menu.pack(side=tk.LEFT, padx=4)
        mode_menu.bind("<<ComboboxSelected>>", lambda _e: self._reset_session())

        ttk.Checkbutton(
            top,
            text="On Top",
            variable=self.topmost_var,
            command=lambda: self.root.attributes("-topmost", self.topmost_var.get()),
        ).pack(side=tk.LEFT, padx=2)

        ttk.Checkbutton(
            top,
            text="Watch",
            variable=self.watch_var,
        ).pack(side=tk.LEFT, padx=2)

        ttk.Button(top, text="Folder", width=6, command=self._choose_watch_dir).pack(
            side=tk.LEFT, padx=2
        )

        ttk.Button(top, text="Reset", width=6, command=self._reset_session).pack(
            side=tk.RIGHT
        )
        ttk.Button(top, text="Alarm", width=6, command=self.add_alarm_dialog).pack(
            side=tk.RIGHT, padx=(4, 0)
        )

        # Chat display with clear visual distinction between Query (You) and Response (Bot)
        self.chat_box = scrolledtext.ScrolledText(
            self.root,
            wrap=tk.WORD,
            state=tk.DISABLED,
            font=("Segoe UI", 10),
            bg="#181825",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            relief=tk.FLAT,
            borderwidth=0,
            padx=10,
            pady=10,
        )
        self.chat_box.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        # User query styles (dark blue-tinted card)
        self.chat_box.tag_config(
            "user_header",
            foreground="#89b4fa",
            background="#24273a",
            font=("Segoe UI", 9, "bold"),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
            spacing1=6,
        )
        self.chat_box.tag_config(
            "user_body",
            foreground="#cdd6f4",
            background="#24273a",
            font=("Segoe UI", 10),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
            spacing3=6,
        )

        # Bot response styles (dark slate card)
        self.chat_box.tag_config(
            "bot_header",
            foreground="#a6e3a1",
            background="#252536",
            font=("Segoe UI", 9, "bold"),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
            spacing1=6,
        )
        self.chat_box.tag_config(
            "bot",
            foreground="#cdd6f4",
            background="#252536",
            font=("Segoe UI", 10),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
        )
        self.chat_box.tag_config(
            "bot_bold",
            foreground="#ffffff",
            background="#252536",
            font=("Segoe UI", 10, "bold"),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
        )
        self.chat_box.tag_config(
            "bot_heading",
            foreground="#89dceb",
            background="#252536",
            font=("Segoe UI", 11, "bold"),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
            spacing1=4,
        )
        self.chat_box.tag_config(
            "bot_code",
            foreground="#f38ba8",
            background="#1e1e2e",
            font=("Consolas", 9),
            lmargin1=10,
            lmargin2=10,
            rmargin=10,
        )
        self.chat_box.tag_config(
            "status",
            foreground="#7f849c",
            font=("Segoe UI", 9, "italic"),
            spacing1=4,
            spacing3=4,
        )

        # Quick action buttons
        quick = ttk.Frame(self.root, padding=(6, 2))
        quick.pack(fill=tk.X)
        ttk.Button(quick, text="Screen", width=8, command=self.ask_screen).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(quick, text="Voice", width=8, command=self._start_voice_typing).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(quick, text="Save", width=8, command=self._save_chat).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(quick, text="Load", width=8, command=self._load_chat).pack(
            side=tk.LEFT, padx=2
        )
        ttk.Button(quick, text="Read Chat", width=9, command=self._read_chat_only).pack(
            side=tk.LEFT, padx=2
        )
        for label, text in [
            ("Next", "next"),
            ("Clipboard", "__CLIPBOARD__"),
        ]:
            ttk.Button(
                quick,
                text=label,
                width=8,
                command=lambda t=text: self._quick_send(t),
            ).pack(side=tk.LEFT, padx=2)

        # Input area
        bottom = ttk.Frame(self.root, padding=6)
        bottom.pack(fill=tk.X)

        ttk.Label(
            bottom,
            text="Type below (Enter to send, Shift+Enter for new line):",
            foreground="#555555",
        ).pack(anchor=tk.W, pady=(0, 2))

        self.input_text = tk.Text(
            bottom,
            height=4,
            wrap=tk.WORD,
            font=("Segoe UI", 10),
            bg="#252536",
            fg="#cdd6f4",
            insertbackground="#cdd6f4",
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground="#313244",
            highlightcolor="#89b4fa",
            padx=8,
            pady=6,
        )
        self.input_text.pack(fill=tk.X, pady=(0, 6))
        self.input_text.bind("<Return>", self._on_enter_key)
        self.input_text.bind("<Control-Return>", lambda _e: self._on_send())

        btn_row = ttk.Frame(bottom)
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="Attach Image", command=self._attach_image).pack(
            side=tk.LEFT
        )
        self.img_label = ttk.Label(btn_row, text="", foreground="#a6adc8")
        self.img_label.pack(side=tk.LEFT, padx=6)

        self.send_btn = ttk.Button(
            btn_row, text="Send", style="Accent.TButton", command=self._on_send
        )
        self.send_btn.pack(side=tk.RIGHT)

    def _reset_session(self) -> None:
        key = self.mode_var.get().split(".")[0]
        label, prompt = MODES.get(key, MODES["1"])
        self.messages = [{"role": "system", "content": prompt}]
        self.attached_image = None
        self.img_label.config(text="")
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.delete("1.0", tk.END)
        self.chat_box.config(state=tk.DISABLED)
        self._append("status", f"--- {label} Mode ready. Type below, click Clipboard, or save a file in VS Code. ---\n\n")

    def _append(self, tag: str, text: str) -> None:
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.insert(tk.END, text, tag)
        self.chat_box.see(tk.END)
        self.chat_box.config(state=tk.DISABLED)

    def _attach_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Image",
            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All", "*.*")],
        )
        if path:
            self.attached_image = path
            self.img_label.config(text=path.split("/")[-1].split("\\")[-1])

    def _quick_send(self, text: str) -> None:
        if text == "__CLIPBOARD__":
            try:
                clip = self.root.clipboard_get()
            except tk.TclError:
                self._append("status", "Clipboard is empty.\n\n")
                return
            self._send_message(f"Review this code briefly and guide me through the next step:\n```\n{clip}\n```")
        else:
            self._send_message(text)

    def _on_enter_key(self, event: tk.Event) -> str | None:
        if event.state & 0x1:  # Shift+Enter inserts a newline
            return None
        self._on_send()
        return "break"

    def _on_send(self) -> None:
        text = self.input_text.get("1.0", tk.END).strip()
        if not text and not self.attached_image:
            return
        self.input_text.delete("1.0", tk.END)
        if not self.attached_image and "screen" in text.lower():
            self.ask_screen(text)
            return
        self._send_message(text or "Analyze this image simply and guide me through the next step.")

    def _send_message(self, text: str) -> None:
        self._append("user_header", "YOU\n")
        self._append("user_body", f"{text}\n")
        self._append("status", "\n")

        msg: dict = {"role": "user", "content": text}
        if self.attached_image:
            msg["images"] = [encode_image(self.attached_image)]
            self.attached_image = None
            self.img_label.config(text="")

        self._is_busy = True
        self.messages.append(msg)
        self.send_btn.config(state=tk.DISABLED)
        self._append("status", "Thinking...\n")

        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self) -> None:
        try:
            reply = smart_reply(self.messages, cwd=self.watch_dir)
            self.messages.append({"role": "assistant", "content": reply})
        except Exception as exc:
            reply = f"Error: {exc}"
        self.root.after(0, self._on_reply, reply)

    def add_alarm_dialog(self) -> None:
        time_str = simpledialog.askstring("Set Alarm", "Enter time (HH:MM, 24-hour):", parent=self.root)
        if not time_str:
            return
        label = simpledialog.askstring("Alarm Label", "Message:", initialvalue="Alarm", parent=self.root) or "Alarm"
        self.create_alarm(time_str.strip(), label)

    def create_alarm(self, time_str: str, label: str) -> None:
        try:
            target = set_alarm(
                time_str,
                label=label,
                on_ring=lambda msg: self.root.after(0, self.ring_alarm, msg),
            )
            self._append("status", f"Alarm set for {target}: {label}\n\n")
        except ValueError:
            self._append("status", "Invalid time. Use HH:MM (e.g. 14:30).\n\n")

    def ring_alarm(self, label: str) -> None:
        self._append("status", f"ALARM: {label}\n\n")
        messagebox.showinfo("Alarm", label, parent=self.root)

    def _save_chat(self) -> None:
        """Save the current chat conversation to a Markdown or text file."""
        convo = [m for m in self.messages if m.get("role") != "system"]
        if not convo:
            self._append("status", "Nothing to save yet.\n\n")
            return
        path = filedialog.asksaveasfilename(
            title="Save Chat",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt"), ("All", "*.*")],
        )
        if not path:
            return
        lines = []
        for m in convo:
            role = "YOU" if m.get("role") == "user" else "BOT"
            lines.append(f"## {role}\n\n{m.get('content', '')}\n")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            self._append("status", f"Chat saved to {path}\n\n")
        except OSError as exc:
            self._append("status", f"Save failed: {exc}\n\n")

    @staticmethod
    def _parse_saved_chat(text: str) -> list[dict]:
        """Parse a saved Markdown/text chat into a list of message dicts."""
        parsed: list[dict] = []
        current_role: str | None = None
        buffer: list[str] = []

        def flush() -> None:
            if current_role is not None:
                content = "\n".join(buffer).strip()
                if content:
                    parsed.append({"role": current_role, "content": content})

        for line in text.splitlines():
            stripped = line.strip()
            if stripped == "## YOU":
                flush()
                current_role = "user"
                buffer = []
            elif stripped == "## BOT":
                flush()
                current_role = "assistant"
                buffer = []
            else:
                buffer.append(line)
        flush()
        return parsed

    def _display_loaded_chat(self, loaded: list[dict], status_msg: str) -> None:
        """Clear the chat box and render loaded messages with a status banner."""
        self.chat_box.config(state=tk.NORMAL)
        self.chat_box.delete("1.0", tk.END)
        self.chat_box.config(state=tk.DISABLED)
        self._append("status", status_msg)
        for msg in loaded:
            if msg.get("role") == "user":
                self._append("user_header", "YOU\n")
                self._append("user_body", f"{msg.get('content', '')}\n")
            else:
                self._append("bot_header", "BOT\n")
                self._append_formatted(f"{msg.get('content', '')}\n")
        self._append("status", "\n")

    def _load_chat(self) -> None:
        """Load a saved chat file and continue the conversation from it."""
        path = filedialog.askopenfilename(
            title="Continue from Saved Chat",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt"), ("All", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
        except OSError as exc:
            self._append("status", f"Load failed: {exc}\n\n")
            return

        loaded = self._parse_saved_chat(raw)
        if not loaded:
            self._append("status", "No chat messages found in that file.\n\n")
            return

        system_msgs = [m for m in self.messages if m.get("role") == "system"]
        self.messages = system_msgs + loaded
        self._display_loaded_chat(
            loaded,
            f"--- Continued from {os.path.basename(path)} ({len(loaded)} messages) ---\n\n",
        )

    def _read_chat_only(self) -> None:
        """Load a saved chat file and answer questions using ONLY that chat."""
        path = filedialog.askopenfilename(
            title="Read Saved Chat (Chat-Only Mode)",
            filetypes=[("Markdown", "*.md"), ("Text", "*.txt"), ("All", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
        except OSError as exc:
            self._append("status", f"Read failed: {exc}\n\n")
            return

        loaded = self._parse_saved_chat(raw)
        if not loaded:
            self._append("status", "No chat messages found in that file.\n\n")
            return

        chat_only_system = {
            "role": "system",
            "content": (
                "You are reading a saved chat transcript. Answer the user's questions "
                "using ONLY the information present in this saved chat. "
                "If something is not mentioned in this chat, clearly state that it is not in the saved chat."
            ),
        }
        self.messages = [chat_only_system] + loaded
        self._display_loaded_chat(
            loaded,
            f"--- Reading {os.path.basename(path)} (Chat-Only Mode: {len(loaded)} messages) ---\n\n",
        )

    def _start_voice_typing(self) -> None:
        """Focus the input box and trigger Windows Voice Typing (Win + H)."""
        self.input_text.focus_set()
        try:
            user32 = ctypes.windll.user32
            VK_LWIN = 0x5B
            VK_H = 0x48
            KEYEVENTF_KEYUP = 0x0002
            user32.keybd_event(VK_LWIN, 0, 0, 0)
            user32.keybd_event(VK_H, 0, 0, 0)
            user32.keybd_event(VK_H, 0, KEYEVENTF_KEYUP, 0)
            user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
        except Exception as exc:
            self._append("status", f"Voice typing failed: {exc}\n\n")

    def _capture_and_attach_screen(self) -> None:
        try:
            img_path = capture_screen()
            self.attached_image = img_path
            self.img_label.config(text="Screen captured")
            self.input_text.focus_set()
        except Exception as exc:
            self._append("status", f"Screen capture failed: {exc}\n\n")

    def ask_screen(self, prompt: str | None = None) -> None:
        prompt = prompt or (
            "Look at my screen carefully. Detect any visible errors, syntax issues, or important details, "
            "and guide me through what to write or do next."
        )
        self._append("user_header", "YOU (Screen)\n")
        self._append("user_body", f"{prompt}\n")
        self._append("status", "Capturing screen & thinking...\n")
        self._is_busy = True
        self.send_btn.config(state=tk.DISABLED)

        def worker() -> None:
            try:
                img_path = capture_screen()
                self.messages.append({"role": "user", "content": prompt, "images": [encode_image(img_path)]})
                reply = smart_reply(self.messages, cwd=self.watch_dir)
                self.messages.append({"role": "assistant", "content": reply})
            except Exception as exc:
                reply = f"Error: {exc}"
            self.root.after(0, self._on_reply, reply)

        threading.Thread(target=worker, daemon=True).start()

    def _on_reply(self, reply: str) -> None:
        self._is_busy = False
        self.send_btn.config(state=tk.NORMAL)
        self._append("bot_header", "BOT\n")
        self._append_formatted(reply + "\n")
        self._append("status", "\n")

    def _append_formatted(self, text: str) -> None:
        """Render Markdown cleanly and strip any stray ** markers."""
        self.chat_box.config(state=tk.NORMAL)
        pattern = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`)")
        for line in text.splitlines(keepends=True):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                clean = stripped.lstrip("#").strip().replace("**", "") + "\n"
                self.chat_box.insert(tk.END, clean, "bot_heading")
                continue

            # Convert markdown bullet "* " to "• "
            line = re.sub(r"^(\s*)\*\s+", r"\1• ", line)

            pos = 0
            for match in pattern.finditer(line):
                if match.start() > pos:
                    plain = line[pos:match.start()].replace("**", "")
                    self.chat_box.insert(tk.END, plain, "bot")
                token = match.group(0)
                if token.startswith("**"):
                    self.chat_box.insert(tk.END, token[2:-2], "bot_bold")
                else:
                    self.chat_box.insert(tk.END, token[1:-1], "bot_code")
                pos = match.end()
            if pos < len(line):
                plain = line[pos:].replace("**", "")
                self.chat_box.insert(tk.END, plain, "bot")
        self.chat_box.see(tk.END)
        self.chat_box.config(state=tk.DISABLED)

    def _choose_watch_dir(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.watch_dir, title="Select Folder to Watch")
        if chosen:
            self.watch_dir = chosen
            self._file_mtimes.clear()
            self._snapshot_workspace()
            self._append("status", f"Watching folder: {self.watch_dir}\n\n")

    def _iter_code_files(self):
        skip_dirs = {"venv", ".venv", "__pycache__", ".git", ".vscode", "node_modules"}
        exts = {".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".java", ".cpp", ".c", ".json", ".md"}
        for root_dir, dirs, files in os.walk(self.watch_dir):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for name in files:
                if os.path.splitext(name)[1].lower() in exts:
                    yield os.path.join(root_dir, name)

    def _snapshot_workspace(self) -> None:
        for path in self._iter_code_files():
            try:
                self._file_mtimes[path] = os.path.getmtime(path)
            except OSError:
                pass

    def _poll_workspace(self) -> None:
        if self.watch_var.get() and not self._is_busy:
            changed_path = None
            for path in self._iter_code_files():
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    continue
                if path not in self._file_mtimes or mtime > self._file_mtimes[path]:
                    self._file_mtimes[path] = mtime
                    changed_path = path
                    break

            if changed_path:
                self._analyze_file(changed_path)

        self.root.after(2000, self._poll_workspace)

    def _analyze_file(self, path: str) -> None:
        rel_name = os.path.relpath(path, self.watch_dir)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[:120]
            snippet = "".join(lines)
        except OSError:
            return

        prompt = (
            f"I just saved `{rel_name}` in VS Code. "
            f"Briefly review it and guide me through the single most important next step:\n```\n{snippet}\n```"
        )
        self._append("status", f"Detected save: {rel_name}\n")
        self._send_message(prompt)


if __name__ == "__main__":
    root = tk.Tk()
    SideBotApp(root)
    root.mainloop()
