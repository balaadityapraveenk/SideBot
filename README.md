# Offline Side-Panel AI Assistant (`gemma4:e2b`)

A lightweight, zero-dependency Python desktop assistant powered by [Ollama](https://ollama.com/) (`gemma4:e2b`). It docks to the right side of your screen so you can code, debug, and work side-by-side completely offline.

## Features

- **Side-Panel UI (`side_bot.py` / `side_bot.pyw`)**: Docks to the right edge of your screen with an optional **On Top** toggle and windowless launcher (`side_bot.pyw`).
- **Instant Screen Analysis (`Screen`)**: Captures your current screen silently (no terminal flash), detects visible errors, syntax issues, or important details, and guides you step-by-step on what to do next.
- **Voice Input (`Voice`)**: Focuses the input box and triggers Windows Voice Typing (`Win + H`) with zero extra dependencies.
- **Step-by-Step Guidance**: Keeps responses concise and focused on one step at a time without overwhelming you with multiple options.
- **Open Apps & Websites**: Ask the bot to open apps (e.g. Notepad, Calculator, Chrome, Edge, VS Code, Explorer, Settings, Spotify) or URLs directly without leaving a terminal window open.
- **VS Code / Folder Watcher (`Watch` + `Folder`)**: Automatically detects saved code files in your workspace and reviews them for the next step.
- **Clipboard & Image Support**: Quickly review copied code (`Clipboard`) or attach an image (`Attach Image`).
- **Save Chat (`Save`)**: Export your conversation to Markdown (`.md`) or text (`.txt`).
- **System Alarms (`Alarm`)**: Set 24-hour (`HH:MM`) reminders with audio/popup notifications.

## Requirements

- **Python 3.10+** (uses Python standard library only — no `pip install` required)
- **Windows** (uses PowerShell/.NET for screen capture and `ctypes` for `Win + H`)
- **Ollama** running locally with `gemma4:e2b` pulled:
  ```bash
  ollama pull gemma4:e2b
  ```

## Usage

Run the side-panel GUI:
```bash
python side_bot.py
```

Or launch without a terminal window:
```bash
pythonw side_bot.pyw
```

Or run the CLI version:
```bash
python offline_bot.py
```
