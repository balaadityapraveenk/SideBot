"""
Offline Personal Assistant Bot using Ollama (gemma4:e2b).
Zero external dependencies — uses Python standard library only.
"""

import base64
import datetime
import json
import os
import re
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
import webbrowser

try:
    import winsound
except ImportError:
    winsound = None

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "gemma4:e2b"

BASE_FLOW = """
Keep responses simple, concise, and focused on guiding the user one step at a time (do NOT list multiple options, and do NOT include tips):
- If you are unsure, cannot see clearly, or don't know something, do NOT guess or make things up—say you don't know and ask the user for clarification.
- If the user asks a direct question or wants a quick answer, answer directly and concisely.
- If the user shares a screen, photo, or code, or asks what to do next:
   1. Briefly state what you observe in 1-2 sentences.
   2. Present ONLY **Step 1** clearly.
   3. Tell the user to type 'next' when ready, or ask any question.
- During step-by-step guidance:
   - If the user says 'next' or 'done', move to the next step until finished.
   - When the final step is complete, congratulate them and say "TASK_COMPLETE".
   - If the user asks a question, answer it concisely and remind them of the current step.
"""

AUTO_RULE = (
    "\nIf the user asks to open an application or website (e.g. open notepad, open chrome, "
    "open calculator, open vscode, open spotify, open youtube.com), reply ONLY with one or more lines, "
    "each starting with: OPEN: <app name or URL>. "
    "If the user asks to do one or more Windows computer/system or git tasks (e.g. git status, "
    "git add, git commit, git push, git pull, check IP, list files, create a folder), "
    "reply ONLY with one or more lines, each starting with: "
    "CMD: <single windows cmd or git command> in the exact order to run. Otherwise reply normally."
)

MODES = {
    "1": (
        "Coding",
        "You are an expert offline coding assistant. Help with debugging, architecture, "
        "and writing clean code. When suggesting options, compare trade-offs (e.g., speed, "
        "simplicity, scalability)." + BASE_FLOW + AUTO_RULE,
    ),
    "2": (
        "Study",
        "You are an expert offline study tutor. Help break down concepts, solve problems, "
        "and create study plans. When suggesting options, offer different learning approaches "
        "(e.g., intuition-first, practice problems, summary/flashcards)." + BASE_FLOW + AUTO_RULE,
    ),
    "3": (
        "Planning",
        "You are an expert offline productivity and planning assistant. Help organize tasks, "
        "schedules, and projects. When suggesting options, offer realistic plans (e.g., "
        "quick-win focus, deep-work schedule, balanced)." + BASE_FLOW + AUTO_RULE,
    ),
    "4": (
        "General",
        "You are a helpful, concise offline personal assistant." + BASE_FLOW + AUTO_RULE,
    ),
}


def clean_markdown(text: str) -> str:
    """Remove raw markdown markers like ** and format bullets cleanly."""
    text = text.replace("**", "")
    text = re.sub(r"^\s*\*\s+", "• ", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*#{1,6}\s*", "", text, flags=re.MULTILINE)
    return text


def encode_image(image_path: str) -> str:
    """Read an image file and return its base64-encoded string."""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def capture_screen(save_path=None, x=None, y=None):
    """Capture the Windows screen currently being worked on using PowerShell/.NET."""
    if save_path is None:
        save_path = os.path.join(tempfile.gettempdir(), "side_bot_screen.png")
    point_expr = (
        f"(New-Object System.Drawing.Point({int(x)}, {int(y)}))"
        if x is not None and y is not None
        else "[System.Windows.Forms.Cursor]::Position"
    )
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
        f"$b = [System.Windows.Forms.Screen]::FromPoint({point_expr}).Bounds; "
        "$bmp = New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
        "$g = [System.Drawing.Graphics]::FromImage($bmp); "
        "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
        f"$bmp.Save('{save_path}'); $g.Dispose(); $bmp.Dispose()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return save_path


def chat_with_ollama(messages: list[dict]) -> str:
    """Send chat messages to the local Ollama server and return the assistant reply."""
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["message"]["content"]
    except urllib.error.URLError as e:
        raise RuntimeError(
            f"Could not connect to Ollama at {OLLAMA_URL}. "
            f"Make sure Ollama is running (`ollama serve`). Details: {e}"
        ) from e


APP_ALIASES = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "files": "explorer.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "terminal": "wt.exe",
    "powershell": "powershell.exe",
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "spotify": "spotify:",
    "whatsapp": "whatsapp:",
}


def _looks_like_url(text: str) -> bool:
    """Return True if text looks like a web URL or domain (even without http/https)."""
    if not text or any(ch.isspace() for ch in text):
        return False
    lower = text.lower()
    if lower.startswith(("http://", "https://", "www.")):
        return True
    if lower.startswith("localhost") and (lower == "localhost" or lower[9:10] in (":", "/")):
        return True
    # Avoid treating local Windows paths or executables/files as URLs
    if ":" in text and not lower.startswith(("http://", "https://")):
        host_part = text.split(":", 1)[0]
        if len(host_part) == 1 and host_part.isalpha():
            return False
    if "\\" in text:
        return False
    host = text.split("/", 1)[0].split(":", 1)[0]
    if "." not in host:
        return False
    tld = host.rsplit(".", 1)[-1].lower()
    local_exts = {
        "exe", "bat", "cmd", "ps1", "lnk", "msi", "py", "pyw", "txt", "md",
        "json", "yaml", "yml", "csv", "pdf", "docx", "xlsx", "png", "jpg",
        "jpeg", "gif", "zip", "rar", "7z", "dll", "sys", "ini", "log",
    }
    if tld in local_exts:
        return False
    return tld.isalpha() and 2 <= len(tld) <= 15


def open_app(target):
    """Open a Windows application, URI scheme, or URL without leaving a terminal window open."""
    cleaned = target.strip().strip('"').strip("'")
    lower = cleaned.lower()
    if _looks_like_url(cleaned):
        if lower.startswith(("http://", "https://")):
            url = cleaned
        elif lower.startswith(("localhost", "127.0.0.1")):
            url = f"http://{cleaned}"
        else:
            url = f"https://{cleaned}"
        webbrowser.open(url)
        return url

    mapped = APP_ALIASES.get(lower, cleaned)
    try:
        os.startfile(mapped)
    except OSError:
        subprocess.Popen(
            f'start "" "{mapped}"',
            shell=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return cleaned


def smart_reply(messages, cwd=None):
    """Get a reply from Ollama; handle 'OPEN:' app launches and 'CMD:' terminal commands."""
    reply = chat_with_ollama(messages).strip()
    lines = [line.strip() for line in reply.splitlines() if line.strip()]

    open_lines = [line for line in lines if line.upper().startswith("OPEN:")]
    if open_lines:
        results = []
        for line in open_lines:
            target = line[5:].strip().strip("`")
            try:
                opened = open_app(target)
                results.append(f"- {opened}")
            except Exception as exc:
                results.append(f"- Failed to open '{target}': {exc}")
        return "Opened:\n" + "\n".join(results)

    cmd_lines = [line for line in lines if line.upper().startswith("CMD:")]
    if cmd_lines:
        cmds = [line[4:].strip().strip("`") for line in cmd_lines]
        joined = " && ".join(cmds)
        subprocess.Popen(f'start cmd /k "{joined}"', shell=True, cwd=cwd)
        return f"Opened terminal in {cwd or os.getcwd()}:\n" + "\n".join(f"- {c}" for c in cmds)
    return reply


def set_alarm(time_str, label="Alarm", on_ring=None):
    """Set a system alarm for HH:MM (24-hour format)."""
    now = datetime.datetime.now()
    hour, minute = map(int, time_str.split(":"))
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += datetime.timedelta(days=1)

    delay = (target - now).total_seconds()

    def ring():
        if winsound:
            for _ in range(3):
                winsound.Beep(1000, 400)
        if on_ring:
            on_ring(label)
        else:
            print(f"\n[ALARM] {label} ({time_str})!\nYou: ", end="", flush=True)

    timer = threading.Timer(delay, ring)
    timer.daemon = True
    timer.start()
    return target.strftime("%H:%M")


def run_task(action):
    """Run a command, open an app, or open a URL."""
    if action.startswith(("http://", "https://")):
        webbrowser.open(action)
    else:
        subprocess.Popen(action, shell=True)


def schedule_task(seconds, action, on_done=None):
    """Run a task after a delay in seconds."""
    def execute():
        run_task(action)
        if on_done:
            on_done(action)
        else:
            print(f"\n[TASK DONE] {action}\nYou: ", end="", flush=True)

    timer = threading.Timer(seconds, execute)
    timer.daemon = True
    timer.start()


def select_mode() -> str:
    """Prompt the user to choose a focus mode and return its system prompt."""
    print("Select mode:")
    for key, (label, _) in MODES.items():
        print(f"  {key}. {label}")
    while True:
        choice = input("Mode (1-4, default 4): ").strip() or "4"
        if choice in MODES:
            label, prompt = MODES[choice]
            print(f"\n--- {label} Mode ---\n")
            return prompt
        print("Invalid choice. Enter 1, 2, 3, or 4.")


def main() -> None:
    print(f"=== Offline Personal Bot ({MODEL_NAME}) ===")
    print("Commands: 'reset' to start over, 'quit' to exit.\n")

    system_prompt = select_mode()
    messages = [{"role": "system", "content": system_prompt}]
    state = "ANALYZE"

    while True:
        if state == "ANALYZE":
            image_path = input("Image path (press Enter to skip): ").strip().strip('"')
            user_text = input("[You] What would you like help with? ").strip()

            if user_text.lower() in {"quit", "exit"}:
                break
            if not user_text and not image_path:
                print("Please provide an image path or a message.\n")
                continue

            msg: dict = {
                "role": "user",
                "content": user_text or "Analyze this image and give me 2-3 options.",
            }
            if image_path:
                if not os.path.isfile(image_path):
                    print(f"File not found: {image_path}\n")
                    continue
                msg["images"] = [encode_image(image_path)]

            messages.append(msg)
            print("\nThinking...\n")
            reply = chat_with_ollama(messages)
            messages.append({"role": "assistant", "content": reply})
            print("-" * 50)
            print("[Bot]")
            print(clean_markdown(reply))
            print("-" * 50 + "\n")
            state = "SELECT"

        elif state in {"SELECT", "GUIDE"}:
            prompt_label = (
                "[You] Choose an option (e.g. 1, 2, 3): "
                if state == "SELECT"
                else "[You] ('next' for next step, or ask a question): "
            )
            user_input = input(prompt_label).strip()

            if user_input.lower() in {"quit", "exit"}:
                break
            if user_input.lower() == "reset":
                system_prompt = select_mode()
                messages = [{"role": "system", "content": system_prompt}]
                state = "ANALYZE"
                continue
            if not user_input:
                continue

            messages.append({"role": "user", "content": user_input})
            print("\nThinking...\n")
            reply = chat_with_ollama(messages)
            messages.append({"role": "assistant", "content": reply})
            print("-" * 50)
            print("[Bot]")
            print(clean_markdown(reply))
            print("-" * 50 + "\n")

            if "TASK_COMPLETE" in reply:
                print("--- Task completed! Starting a new session. ---\n")
                messages = [{"role": "system", "content": system_prompt}]
                state = "ANALYZE"
            else:
                state = "GUIDE"


if __name__ == "__main__":
    main()
