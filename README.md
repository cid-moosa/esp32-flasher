# ESP32 Flasher Utility

> A sleek, standalone, professional GUI flasher and serial monitor for ESP32 microcontrollers.

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)
[![Python: 3.12+](https://img.shields.io/badge/python-3.12+-green.svg)](https://www.python.org/)
[![Platform: Windows](https://img.shields.io/badge/platform-Windows-lightgrey.svg)](https://www.microsoft.com/windows)

---

## Download Standalone Executable

You can download and run the pre-compiled standalone executable directly from the official release assets:
🚀 **[Download ESP32_Flasher.exe v1.0.2](https://github.com/cid-moosa/esp32-flasher/releases/download/v1.0.2/ESP32_Flasher.exe)** (No python setup required, plug-and-play).

---

## Features

- ⚡ **Auto-Refresh COM Ports**: Dynamically detects when new serial devices are connected or disconnected.
- ⚙️ **Modular Settings view**: Easily swap between main options and advanced flash configuration views in a single compact interface.
- 🖥️ **Integrated Serial Monitor**: View live serial print statements and transmit control commands with a dedicated green-on-black terminal window.
- 📦 **No overlapping offsets**: Automatically and defensively sorts your input addresses before flashing to guarantee memory boundary safety.
- 🚀 **Plug & Play success trigger**: Configure the Serial Monitor to auto-launch after successful flashing following a customizable delay.

---

## Quickstart

Follow these simple steps to set up and run the ESP32 Flasher Utility locally:

### 1. Clone the repository
```bash
git clone https://github.com/cid-moosa/esp32-flasher.git
cd esp32-flasher
```

### 2. Set up virtual environment and dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Run the GUI application
```powershell
python flasher_gui.py
```

### 4. Build standalone executable
If you want to package the application as a single executable:
```powershell
python build_exe.py
```

---

## Tech Stack

- **GUI Framework**: CustomTkinter (Modern Dark/Light themed Tkinter wrapper)
- **Engine**: esptool.py (Official Espressif ROM bootloader utility)
- **Communication**: PySerial (Python Serial Port Extension)
- **Packager**: PyInstaller (Standalone Bundle Compiler)

---

## License

This project is licensed under the MIT License - see the LICENSE file for details.

---

Created with ❤️ by [cid-moosa](https://github.com/cid-moosa)
