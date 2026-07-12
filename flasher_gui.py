import os
import re
import sys
import queue
import threading
import tkinter as tk
from tkinter import filedialog
from typing import List, Tuple, Dict, Optional
import customtkinter as ctk
import serial

import flasher_backend

ESP32_BANNER = r"""
============================================================
  ______  _____ _____ ____ ___    _____ _      
 |  ____|/ ____|  __ \___ \__ \  |  ___| |     
 | |__  | (___ | |__) |__) | ) | | |_  | |     
 |  __|  \___ \|  ___/|__ < / /  |  _| | |     
 | |____ ____) | |    ___) / /_  | |   | |____ 
 |______|_____/|_|   |____/____| |_|   |______|
                                               
============================================================
       ESP32 standalone firmware flashing utility
============================================================
"""

def get_resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        base_path = sys._MEIPASS
    except AttributeError:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


# Set modern theme
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class FlashRow(ctk.CTkFrame):
    """A row in the GUI representing a single binary file, its description role, and offset address."""
    def __init__(self, master, index: int, label_text: str, on_remove, default_offset: str = "0x10000", is_enabled: bool = False, **kwargs):
        super().__init__(master, **kwargs)
        self.on_remove = on_remove
        self.index = index
        self.label_text = label_text
        
        self.grid_columnconfigure(0, weight=0)  # Checkbox
        self.grid_columnconfigure(1, weight=0)  # Role Label
        self.grid_columnconfigure(2, weight=1)  # File path entry
        self.grid_columnconfigure(3, weight=0)  # Browse button
        self.grid_columnconfigure(4, weight=0)  # Offset entry
        self.grid_columnconfigure(5, weight=0)  # Remove button
        
        # Checkbox to enable/disable this row
        self.enabled_var = tk.BooleanVar(value=is_enabled)
        self.chk_enabled = ctk.CTkCheckBox(
            self, 
            text="", 
            variable=self.enabled_var, 
            width=24,
            command=self._toggle_state
        )
        self.chk_enabled.grid(row=0, column=0, padx=(8, 2), pady=4, sticky="w")
        
        # Role Label
        self.lbl_role = ctk.CTkLabel(
            self, 
            text=label_text, 
            width=85, 
            font=ctk.CTkFont(size=11, weight="bold"),
            anchor="w",
            text_color="#8F8F94"
        )
        self.lbl_role.grid(row=0, column=1, padx=2, pady=4, sticky="w")
        
        # File Path Entry
        self.entry_path = ctk.CTkEntry(
            self, 
            placeholder_text="Select binary file...", 
            height=26
        )
        self.entry_path.grid(row=0, column=2, padx=2, pady=4, sticky="ew")
        
        # Browse Button
        self.btn_browse = ctk.CTkButton(
            self, 
            text="Browse", 
            width=58, 
            height=26, 
            command=self._browse_file
        )
        self.btn_browse.grid(row=0, column=3, padx=2, pady=4)
        
        # Offset Address Entry
        self.entry_offset = ctk.CTkEntry(
            self, 
            placeholder_text="0x10000", 
            width=65, 
            height=26
        )
        self.entry_offset.insert(0, default_offset)
        self.entry_offset.grid(row=0, column=4, padx=2, pady=4)
        
        # Remove Button
        self.btn_remove = ctk.CTkButton(
            self, 
            text="X", 
            width=24, 
            height=26, 
            fg_color="#A83232", 
            hover_color="#822020",
            command=self._remove
        )
        self.btn_remove.grid(row=0, column=5, padx=(2, 8), pady=4)
        
        # Initialize widget states
        self._toggle_state()
        
    def _toggle_state(self):
        enabled = self.enabled_var.get()
        state = "normal" if enabled else "disabled"
        self.entry_path.configure(state=state)
        self.btn_browse.configure(state=state)
        self.entry_offset.configure(state=state)
        
        # Smooth color transition
        target_color = "#2E3B4E" if enabled else "#1B1B1C"
        self._animate_bg(target_color)
        
    def _animate_bg(self, target_color: str, steps: int = 8, current_step: int = 0):
        if not self.winfo_exists():
            return
        if current_step >= steps:
            self.configure(fg_color=target_color)
            return
            
        start_hex = self.cget("fg_color")
        if start_hex == "transparent" or not start_hex:
            start_hex = "#202020"
            
        try:
            r1, g1, b1 = int(start_hex[1:3], 16), int(start_hex[3:5], 16), int(start_hex[5:7], 16)
            r2, g2, b2 = int(target_color[1:3], 16), int(target_color[3:5], 16), int(target_color[5:7], 16)
            
            r = int(r1 + (r2 - r1) * (current_step + 1) / steps)
            g = int(g1 + (g2 - g1) * (current_step + 1) / steps)
            b = int(b1 + (b2 - b1) * (current_step + 1) / steps)
            
            next_color = f"#{r:02x}{g:02x}{b:02x}"
            self.configure(fg_color=next_color)
            self.after(20, lambda: self._animate_bg(target_color, steps, current_step + 1))
        except Exception:
            self.configure(fg_color=target_color)
        
    def _browse_file(self):
        file_path = filedialog.askopenfilename(
            filetypes=[("Binary Files", "*.bin"), ("All Files", "*.*")]
        )
        if file_path:
            self.entry_path.configure(state="normal")
            self.entry_path.delete(0, tk.END)
            self.entry_path.insert(0, os.path.normpath(file_path))
            self.enabled_var.set(True)
            self._toggle_state()
            
    def _remove(self):
        self.on_remove(self)

    def get_data(self) -> Optional[Tuple[str, str]]:
        """Returns (file_path, offset) if row is enabled and path is set, else None."""
        if not self.enabled_var.get():
            return None
        path = self.entry_path.get().strip()
        offset = self.entry_offset.get().strip()
        if not path:
            return None
        if not offset:
            offset = "0x0"
        return path, offset


class LogWindow(ctk.CTkToplevel):
    """A separate live console window displaying live flash subprocess outputs."""
    def __init__(self, master, on_close_callback, **kwargs):
        super().__init__(master, **kwargs)
        self.on_close_callback = on_close_callback
        self.last_line_was_progress = False
        
        self.title("ESP32 Flasher - Live Execution Logs")
        self.geometry("620x480")
        self.minsize(500, 350)
        
        icon_path = get_resource_path("logo.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass
                
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        
        log_header = ctk.CTkFrame(self, fg_color="transparent")
        log_header.grid(row=0, column=0, padx=15, pady=(12, 4), sticky="ew")
        log_header.grid_columnconfigure(0, weight=1)
        
        log_title = ctk.CTkLabel(log_header, text="Flash live subprocess logs", font=ctk.CTkFont(size=13, weight="bold"))
        log_title.grid(row=0, column=0, sticky="w")
        
        btn_clear = ctk.CTkButton(
            log_header, 
            text="Clear", 
            width=50, 
            height=22, 
            font=ctk.CTkFont(size=10),
            command=self._clear_log
        )
        btn_clear.grid(row=0, column=1, sticky="e")
        
        self.log_text = ctk.CTkTextbox(
            self,
            wrap="word",
            fg_color="#18181A",
            text_color="#EDEDEF",
            font=("Consolas", 11),
            state="normal"
        )
        self.log_text.insert(tk.END, ESP32_BANNER + "\n")
        self.log_text.configure(state="disabled")
        self.log_text.grid(row=1, column=0, padx=15, pady=(4, 15), sticky="nsew")
        
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.lift()
        self.focus_force()
        
    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")
        if hasattr(self.master, "log_history"):
            self.master.log_history.clear()
            
    def _on_close(self):
        self.on_close_callback()
        self.destroy()

    def append_text(self, text: str, is_progress: bool):
        self.log_text.configure(state="normal")
        cleaned_text = text.replace("\r", "\n").strip("\n")
        
        if getattr(self, "spinner_active", False):
            try:
                last_line_idx = self.log_text.index("end-1c linestart")
                line_content = self.log_text.get(last_line_idx, "end-1c")
                if any(f"[ {f} ]" in line_content for f in self.spinner_frames):
                    self.log_text.delete(last_line_idx, "end")
            except Exception:
                pass
                
        content = self.log_text.get("end-2c", "end-1c")
        if content == "█":
            self.log_text.delete("end-2c", "end-1c")
            
        if is_progress and self.last_line_was_progress:
            self.log_text.delete("end-2l linestart", "end-1c")
            self.log_text.insert(tk.END, cleaned_text + "\n")
        else:
            self.log_text.insert(tk.END, cleaned_text + "\n")
            
        self.last_line_was_progress = is_progress
        self.log_text.see(tk.END)
        self.log_text.configure(state="disabled")

    def start_spinner(self, status_text: str):
        self.spinner_active = True
        self.spinner_text = status_text
        self.spinner_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.spinner_index = 0
        self._animate_spinner()
        
    def stop_spinner(self):
        self.spinner_active = False
        try:
            self.log_text.configure(state="normal")
            last_line_idx = self.log_text.index("end-1c linestart")
            line_content = self.log_text.get(last_line_idx, "end-1c")
            if any(f"[ {f} ]" in line_content for f in self.spinner_frames):
                self.log_text.delete(last_line_idx, "end")
            self.log_text.configure(state="disabled")
        except Exception:
            pass

    def _animate_spinner(self):
        if not getattr(self, "spinner_active", False):
            return
            
        frame = self.spinner_frames[self.spinner_index]
        self.spinner_index = (self.spinner_index + 1) % len(self.spinner_frames)
        
        try:
            self.log_text.configure(state="normal")
            
            last_line_idx = self.log_text.index("end-1c linestart")
            line_content = self.log_text.get(last_line_idx, "end-1c")
            
            spinner_line = f"[ {frame} ] {self.spinner_text}..."
            
            is_spinner_line = False
            for f in self.spinner_frames:
                if f"[ {f} ]" in line_content:
                    is_spinner_line = True
                    break
                    
            if is_spinner_line:
                self.log_text.delete(last_line_idx, "end-1c")
                self.log_text.insert(last_line_idx, spinner_line)
            else:
                content = self.log_text.get("1.0", tk.END)
                if not content.endswith("\n\n") and not content.endswith("\n"):
                    self.log_text.insert(tk.END, "\n")
                self.log_text.insert(tk.END, spinner_line)
                
            self.log_text.see(tk.END)
            self.log_text.configure(state="disabled")
        except Exception:
            pass
            
        self.after(100, self._animate_spinner)


class SerialMonitorWindow(ctk.CTkToplevel):
    """A separate window providing full serial terminal monitor functionality."""
    def __init__(self, master, port: str, baud: int, on_close_callback, **kwargs):
        super().__init__(master, **kwargs)
        self.port = port
        self.baud = baud
        self.on_close_callback = on_close_callback
        
        self.title(f"ESP32 Serial Monitor - {port} ({baud})")
        self.geometry("640x480")
        self.minsize(500, 350)
        
        icon_path = get_resource_path("logo.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass
                
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)
        
        # Top controls
        top_frame = ctk.CTkFrame(self)
        top_frame.grid(row=0, column=0, padx=10, pady=8, sticky="ew")
        top_frame.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(top_frame, text=f"Port: {port}", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, padx=8, pady=4)
        
        self.baud_combo = ctk.CTkComboBox(top_frame, values=["9600", "115200", "230400", "921600"], width=100)
        self.baud_combo.set(str(baud))
        self.baud_combo.grid(row=0, column=1, padx=8, pady=4, sticky="w")
        self.baud_combo.configure(command=self._change_baud)
        
        self.btn_clear = ctk.CTkButton(top_frame, text="Clear Logs", width=80, command=self._clear_logs)
        self.btn_clear.grid(row=0, column=2, padx=8, pady=4)
        
        # Output Terminal Textbox
        self.txt_output = ctk.CTkTextbox(
            self, 
            wrap="char", 
            font=("Consolas", 10), 
            fg_color="#18181A", 
            text_color="#2ECC71"
        )
        self.txt_output.grid(row=1, column=0, padx=10, pady=4, sticky="nsew")
        self.txt_output.configure(state="disabled")
        
        # Bottom controls for sending commands
        bottom_frame = ctk.CTkFrame(self)
        bottom_frame.grid(row=2, column=0, padx=10, pady=(4, 10), sticky="ew")
        bottom_frame.grid_columnconfigure(0, weight=1)
        
        self.entry_cmd = ctk.CTkEntry(bottom_frame, placeholder_text="Type command here and press Enter to send...", height=30)
        self.entry_cmd.grid(row=0, column=0, padx=(8, 4), pady=6, sticky="ew")
        self.entry_cmd.bind("<Return>", lambda e: self._send_data())
        
        self.btn_send = ctk.CTkButton(bottom_frame, text="Send", width=65, command=self._send_data)
        self.btn_send.grid(row=0, column=1, padx=(4, 8), pady=6)
        
        self.serial_conn = None
        self.is_running = True
        self.queue = queue.Queue()
        
        # Start connection and reader thread
        self._start_connection()
        
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(50, self._check_queue)
        
    def _start_connection(self):
        try:
            self.serial_conn = serial.Serial(self.port, self.baud, timeout=0.1)
            self._append_to_terminal("[SYSTEM] Connected to serial port.\n")
            
            # Start background reader thread
            self.read_thread = threading.Thread(target=self._read_serial, daemon=True)
            self.read_thread.start()
        except Exception as e:
            self._append_to_terminal(f"[ERROR] Failed to open port: {e}\n")
            
    def _read_serial(self):
        while self.is_running and self.serial_conn and self.serial_conn.is_open:
            try:
                if self.serial_conn.in_waiting > 0:
                    data = self.serial_conn.read(self.serial_conn.in_waiting)
                    decoded = data.decode("utf-8", errors="ignore")
                    self.queue.put(decoded)
            except Exception as e:
                self.queue.put(f"\n[ERROR] Read failed: {e}\n")
                break
            threading.Event().wait(0.02)
            
    def _check_queue(self):
        try:
            while True:
                data = self.queue.get_nowait()
                self._append_to_terminal(data)
                self.queue.task_done()
        except queue.Empty:
            pass
        if self.is_running:
            self.after(50, self._check_queue)
            
    def _append_to_terminal(self, text: str):
        self.txt_output.configure(state="normal")
        self.txt_output.insert(tk.END, text)
        self.txt_output.see(tk.END)
        self.txt_output.configure(state="disabled")
        
    def _send_data(self):
        if not self.serial_conn or not self.serial_conn.is_open:
            self._append_to_terminal("[ERROR] Serial port is not open.\n")
            return
        cmd = self.entry_cmd.get()
        try:
            self.serial_conn.write((cmd + "\r\n").encode("utf-8"))
            self._append_to_terminal(f"-> {cmd}\n")
            self.entry_cmd.delete(0, tk.END)
        except Exception as e:
            self._append_to_terminal(f"\n[ERROR] Send failed: {e}\n")
            
    def _change_baud(self, new_baud: str):
        self.baud = int(new_baud)
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.baudrate = self.baud
            self._append_to_terminal(f"[SYSTEM] Baud rate changed to {self.baud}.\n")
            
    def _clear_logs(self):
        self.txt_output.configure(state="normal")
        self.txt_output.delete("1.0", tk.END)
        self.txt_output.configure(state="disabled")
        
    def _on_close(self):
        self.is_running = False
        if self.serial_conn and self.serial_conn.is_open:
            try:
                self.serial_conn.close()
            except Exception:
                pass
        self.on_close_callback()
        self.destroy()


class ESP32FlasherApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # Fixed compact widget geometry (all elements fit perfectly with no clipping)
        self.title("ESP32 Flasher Utility")
        self.geometry("480x520")
        self.minsize(480, 520)
        self.maxsize(480, 520)
        
        icon_path = get_resource_path("logo.ico")
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass
        
        # Main grid configurations
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        self.log_queue: queue.Queue = queue.Queue()
        self.log_history: List[Tuple[str, bool]] = []
        self.log_window: Optional[LogWindow] = None
        self.serial_monitor_window: Optional[SerialMonitorWindow] = None
        
        self.is_flashing = False
        self.flash_thread: Optional[threading.Thread] = None
        self.cancel_requested = False
        self.last_line_was_progress = False
        
        self.erase_var = tk.BooleanVar(value=False)
        self.advanced_settings = {
            "flash_mode": "keep",
            "flash_freq": "keep",
            "before": "default-reset",
            "after": "hard-reset",
            "auto_open_log": True,
            "keep_log_open": True,
            "auto_erase": False,
            "auto_serial_on_success": True,
            "serial_open_delay": "2"
        }
        
        self.last_ports_list = []
        
        self._create_layout()
        self.after(100, self._check_log_queue)
        self._refresh_ports()
        self._start_cursor_blink()
        self._start_port_auto_refresh()
        
    def _create_layout(self):
        # --- 1. Main Flasher Panel Container ---
        self.main_container = ctk.CTkFrame(self)
        self.main_container.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        self.main_container.grid_columnconfigure(0, weight=1)
        
        self.main_container.grid_rowconfigure(0, weight=0) # Title
        self.main_container.grid_rowconfigure(1, weight=0) # Connection settings (side-by-side)
        self.main_container.grid_rowconfigure(2, weight=0) # Files scroll area
        self.main_container.grid_rowconfigure(3, weight=0) # Inline HW info
        self.main_container.grid_rowconfigure(4, weight=1) # Actions (always visible at bottom)
        
        # App Title Header
        title_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        title_frame.grid(row=0, column=0, padx=15, pady=(8, 2), sticky="ew")
        
        # Try loading logo image
        logo_image = None
        logo_path = get_resource_path("logo.png")
        if os.path.exists(logo_path):
            try:
                from PIL import Image
                pil_image = Image.open(logo_path)
                logo_image = ctk.CTkImage(light_image=pil_image, dark_image=pil_image, size=(28, 28))
            except Exception:
                pass
                
        if logo_image:
            logo_label = ctk.CTkLabel(title_frame, image=logo_image, text="")
            logo_label.grid(row=0, column=0, padx=(0, 8), sticky="w")
            
            title_label = ctk.CTkLabel(
                title_frame, 
                text="ESP32 FLASHER", 
                font=ctk.CTkFont(size=18, weight="bold")
            )
            title_label.grid(row=0, column=1, sticky="w")
        else:
            title_label = ctk.CTkLabel(
                title_frame, 
                text="ESP32 FLASHER", 
                font=ctk.CTkFont(size=18, weight="bold")
            )
            title_label.grid(row=0, column=0, sticky="w")
        
        # Device Connection Group (Side-by-Side to save vertical height)
        conn_frame = ctk.CTkFrame(self.main_container)
        conn_frame.grid(row=1, column=0, padx=15, pady=4, sticky="ew")
        conn_frame.grid_columnconfigure(0, weight=3) # Port dropdown
        conn_frame.grid_columnconfigure(1, weight=1) # Baud rate dropdown
        
        # Labels Row
        lbl_port = ctk.CTkLabel(conn_frame, text="Serial Port", font=ctk.CTkFont(size=10, weight="bold"))
        lbl_port.grid(row=0, column=0, padx=(10, 4), pady=(4, 0), sticky="w")
        
        lbl_baud = ctk.CTkLabel(conn_frame, text="Speed (Baud)", font=ctk.CTkFont(size=10, weight="bold"))
        lbl_baud.grid(row=0, column=1, padx=(4, 10), pady=(4, 0), sticky="w")
        
        # Controls Row
        ctrl_frame = ctk.CTkFrame(conn_frame, fg_color="transparent")
        ctrl_frame.grid(row=1, column=0, padx=(10, 2), pady=(0, 6), sticky="ew")
        ctrl_frame.grid_columnconfigure(0, weight=1)
        
        self.port_combobox = ctk.CTkComboBox(ctrl_frame, values=["Scanning..."], height=26, font=ctk.CTkFont(size=11))
        self.port_combobox.grid(row=0, column=0, padx=(0, 2), sticky="ew")
        
        self.btn_refresh = ctk.CTkButton(
            ctrl_frame, 
            text="Refresh", 
            width=50, 
            height=26, 
            font=ctk.CTkFont(size=10),
            command=self._refresh_ports
        )
        self.btn_refresh.grid(row=0, column=1, padx=1)
        
        self.btn_log = ctk.CTkButton(
            ctrl_frame,
            text="📋",
            width=28,
            height=26,
            fg_color="#4F5D75",
            hover_color="#3D485C",
            command=self._open_log_window
        )
        self.btn_log.grid(row=0, column=2, padx=1)
        
        self.btn_serial = ctk.CTkButton(
            ctrl_frame,
            text="🖥",
            width=28,
            height=26,
            fg_color="#4F5D75",
            hover_color="#3D485C",
            command=self._open_serial_monitor
        )
        self.btn_serial.grid(row=0, column=3, padx=1)
        
        self.btn_settings = ctk.CTkButton(
            ctrl_frame,
            text="⚙",
            width=28,
            height=26,
            fg_color="#4F5D75",
            hover_color="#3D485C",
            command=self._switch_to_settings
        )
        self.btn_settings.grid(row=0, column=4, padx=1)
        
        self.baud_combobox = ctk.CTkComboBox(
            conn_frame, 
            values=["115200", "230400", "460800", "921600"], 
            height=26,
            width=90,
            font=ctk.CTkFont(size=11)
        )
        self.baud_combobox.set("115200")
        self.baud_combobox.grid(row=1, column=1, padx=(2, 10), pady=(0, 6), sticky="ew")
        
        # Binary Files Group
        files_group = ctk.CTkFrame(self.main_container)
        files_group.grid(row=2, column=0, padx=15, pady=4, sticky="ew")
        files_group.grid_columnconfigure(0, weight=1)
        
        files_header = ctk.CTkFrame(files_group, fg_color="transparent")
        files_header.grid(row=0, column=0, padx=8, pady=(4, 2), sticky="ew")
        files_header.grid_columnconfigure(0, weight=1)
        
        files_title = ctk.CTkLabel(files_header, text="Bin Files & Offsets", font=ctk.CTkFont(size=11, weight="bold"))
        files_title.grid(row=0, column=0, sticky="w")
        
        btn_add_row = ctk.CTkButton(
            files_header, 
            text="+ Add File", 
            width=68, 
            height=22, 
            fg_color="#2EA44F",
            hover_color="#22863A",
            font=ctk.CTkFont(size=10, weight="bold"),
            command=self._add_file_row
        )
        btn_add_row.grid(row=0, column=1, sticky="e")
        
        # Scrollable Frame with reduced height to guarantee flashing buttons fit
        self.files_scroll_frame = ctk.CTkScrollableFrame(files_group, height=95, fg_color="transparent")
        self.files_scroll_frame.grid(row=1, column=0, padx=3, pady=(0, 4), sticky="ew")
        self.files_scroll_frame.grid_columnconfigure(0, weight=1)
        
        self.file_rows: List[FlashRow] = []
        self._add_default_rows()
        
        # Inline Hardware Info Label (Saves space compared to separate frame)
        self.lbl_hw_info = ctk.CTkLabel(
            self.main_container, 
            text="Chip: --  |  Flash: --  |  MAC: --", 
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#8F8F94"
        )
        self.lbl_hw_info.grid(row=3, column=0, padx=20, pady=2, sticky="w")
        
        # Actions Group (Always visible at bottom)
        actions_frame = ctk.CTkFrame(self.main_container)
        actions_frame.grid(row=4, column=0, padx=15, pady=(4, 10), sticky="nsew")
        actions_frame.grid_columnconfigure((0, 1), weight=1)
        actions_frame.grid_rowconfigure(0, weight=0)
        actions_frame.grid_rowconfigure(1, weight=0)
        actions_frame.grid_rowconfigure(2, weight=1)
        
        # Flash Button
        self.btn_flash = ctk.CTkButton(
            actions_frame, 
            text="FLASH FIRMWARE", 
            height=36, 
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._start_flashing
        )
        self.btn_flash.grid(row=0, column=0, columnspan=2, padx=10, pady=4, sticky="ew")
        
        # Erase and Cancel Buttons
        self.btn_erase_only = ctk.CTkButton(
            actions_frame, 
            text="ERASE CHIP", 
            height=30, 
            fg_color="#D17D1B",
            hover_color="#A8610D",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._start_erase_only
        )
        self.btn_erase_only.grid(row=1, column=0, padx=(10, 3), pady=4, sticky="ew")
        
        self.btn_cancel = ctk.CTkButton(
            actions_frame, 
            text="CANCEL", 
            height=30, 
            fg_color="#A83232", 
            hover_color="#822020",
            state="disabled",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._cancel_operation
        )
        self.btn_cancel.grid(row=1, column=1, padx=(3, 10), pady=4, sticky="ew")
        
        # Progress Bar & Status (bottom aligned)
        self.status_bar_frame = ctk.CTkFrame(actions_frame, fg_color="transparent")
        self.status_bar_frame.grid(row=2, column=0, columnspan=2, padx=10, pady=(2, 4), sticky="ew")
        self.status_bar_frame.grid_columnconfigure(0, weight=1)
        
        self.progress_bar = ctk.CTkProgressBar(self.status_bar_frame, orientation="horizontal", height=8)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=0, column=0, padx=1, pady=1, sticky="ew")
        
        self.lbl_status = ctk.CTkLabel(
            self.status_bar_frame, 
            text="Status: Idle", 
            font=ctk.CTkFont(size=11, weight="bold")
        )
        self.lbl_status.grid(row=1, column=0, padx=1, pady=0, sticky="w")
        
        # --- 2. Embedded Settings Panel Container (Fills the entire window when swapped) ---
        self.settings_frame = ctk.CTkFrame(self)
        self.settings_frame.grid_columnconfigure(0, weight=1)
        self.settings_frame.grid_columnconfigure(1, weight=1)
        
        # Settings Header Frame (Title + Back Arrow Button)
        set_header = ctk.CTkFrame(self.settings_frame, fg_color="transparent")
        set_header.grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="ew")
        set_header.grid_columnconfigure(1, weight=1)
        
        btn_back = ctk.CTkButton(
            set_header, 
            text="← Back", 
            width=65, 
            height=26, 
            fg_color="#4F5D75", 
            hover_color="#3D485C",
            command=self._switch_back_cancel
        )
        btn_back.grid(row=0, column=0, sticky="w")
        
        lbl_set_title = ctk.CTkLabel(set_header, text="Preferences & Advanced options", font=ctk.CTkFont(size=14, weight="bold"))
        lbl_set_title.grid(row=0, column=1, padx=15, sticky="w")
        
        # Flash Mode Dropdown
        ctk.CTkLabel(self.settings_frame, text="Flash Mode:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=1, column=0, padx=20, pady=4, sticky="w")
        self.mode_combo = ctk.CTkComboBox(self.settings_frame, values=["keep", "qio", "qout", "dio", "dout"], height=26)
        self.mode_combo.grid(row=1, column=1, padx=20, pady=4, sticky="ew")
        
        # Flash Frequency Dropdown
        ctk.CTkLabel(self.settings_frame, text="Flash Frequency:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=2, column=0, padx=20, pady=4, sticky="w")
        self.freq_combo = ctk.CTkComboBox(self.settings_frame, values=["keep", "40m", "26m", "20m", "80m"], height=26)
        self.freq_combo.grid(row=2, column=1, padx=20, pady=4, sticky="ew")
        
        # Reset Before Dropdown
        ctk.CTkLabel(self.settings_frame, text="Reset Before Write:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=3, column=0, padx=20, pady=4, sticky="w")
        self.before_combo = ctk.CTkComboBox(self.settings_frame, values=["default-reset", "no-reset", "no-reset-stub"], height=26)
        self.before_combo.grid(row=3, column=1, padx=20, pady=4, sticky="ew")
        
        # Reset After Dropdown
        ctk.CTkLabel(self.settings_frame, text="Reset After Write:", font=ctk.CTkFont(size=12, weight="bold")).grid(row=4, column=0, padx=20, pady=4, sticky="w")
        self.after_combo = ctk.CTkComboBox(self.settings_frame, values=["hard-reset", "no-reset"], height=26)
        self.after_combo.grid(row=4, column=1, padx=20, pady=4, sticky="ew")
        
        # Explicit variables for checkboxes/switches to avoid CtK issues
        self.auto_erase_var = tk.BooleanVar(value=False)
        self.auto_open_var = tk.BooleanVar(value=True)
        self.keep_open_var = tk.BooleanVar(value=True)
        
        # Auto erase flash checkbox
        self.chk_auto_erase = ctk.CTkCheckBox(
            self.settings_frame,
            text="Auto-erase flash chip before writing",
            variable=self.auto_erase_var,
            font=ctk.CTkFont(size=11)
        )
        self.chk_auto_erase.grid(row=5, column=0, columnspan=2, padx=20, pady=6, sticky="w")
        
        # Auto open logs switch
        self.switch_auto = ctk.CTkSwitch(
            self.settings_frame,
            text="Auto-open console logs on flash start",
            variable=self.auto_open_var,
            font=ctk.CTkFont(size=11)
        )
        self.switch_auto.grid(row=6, column=0, columnspan=2, padx=20, pady=6, sticky="w")
        
        # Keep logs open switch
        self.switch_keep = ctk.CTkSwitch(
            self.settings_frame,
            text="Keep logs window open after completion",
            variable=self.keep_open_var,
            font=ctk.CTkFont(size=11)
        )
        self.switch_keep.grid(row=7, column=0, columnspan=2, padx=20, pady=6, sticky="w")
        
        # Auto open serial monitor switch
        self.auto_serial_var = tk.BooleanVar(value=True)
        self.switch_serial = ctk.CTkSwitch(
            self.settings_frame,
            text="Auto-open serial monitor on success",
            variable=self.auto_serial_var,
            font=ctk.CTkFont(size=11)
        )
        self.switch_serial.grid(row=8, column=0, columnspan=2, padx=20, pady=5, sticky="w")
        
        # Delay label & entry
        delay_frame = ctk.CTkFrame(self.settings_frame, fg_color="transparent")
        delay_frame.grid(row=9, column=0, columnspan=2, padx=20, pady=5, sticky="w")
        
        ctk.CTkLabel(delay_frame, text="Open delay after success (seconds):", font=ctk.CTkFont(size=11)).grid(row=0, column=0, sticky="w")
        self.entry_delay = ctk.CTkEntry(delay_frame, width=50, height=22, font=ctk.CTkFont(size=11))
        self.entry_delay.grid(row=0, column=1, padx=10, sticky="w")
        
        # Apply configurations to widgets
        self._load_settings_into_widgets()
        
        # Save and Apply Preferences button (shifted to row 10)
        self.btn_save_settings = ctk.CTkButton(
            self.settings_frame, 
            text="SAVE & APPLY SETTINGS", 
            height=38,
            fg_color="#2EA44F",
            hover_color="#22863A",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._save_and_switch_back
        )
        self.btn_save_settings.grid(row=10, column=0, columnspan=2, padx=20, pady=(15, 10), sticky="ew")

    def _load_settings_into_widgets(self):
        self.mode_combo.set(self.advanced_settings["flash_mode"])
        self.freq_combo.set(self.advanced_settings["flash_freq"])
        self.before_combo.set(self.advanced_settings["before"])
        self.after_combo.set(self.advanced_settings["after"])
        
        self.auto_erase_var.set(self.advanced_settings["auto_erase"])
        self.auto_open_var.set(self.advanced_settings["auto_open_log"])
        self.keep_open_var.set(self.advanced_settings["keep_log_open"])
        
        self.auto_serial_var.set(self.advanced_settings["auto_serial_on_success"])
        self.entry_delay.delete(0, tk.END)
        self.entry_delay.insert(0, str(self.advanced_settings["serial_open_delay"]))

    def _switch_to_settings(self):
        self.main_container.grid_remove()
        self.settings_frame.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        self._load_settings_into_widgets()

    def _switch_back_cancel(self):
        # Cancel settings changes by resetting widgets to saved values and switching view back
        self._load_settings_into_widgets()
        self.settings_frame.grid_remove()
        self.main_container.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")

    def _save_and_switch_back(self):
        self.advanced_settings["flash_mode"] = self.mode_combo.get()
        self.advanced_settings["flash_freq"] = self.freq_combo.get()
        self.advanced_settings["before"] = self.before_combo.get()
        self.advanced_settings["after"] = self.after_combo.get()
        
        self.advanced_settings["auto_erase"] = self.auto_erase_var.get()
        self.erase_var.set(self.auto_erase_var.get()) # Sync values
        
        self.advanced_settings["auto_open_log"] = self.auto_open_var.get()
        self.advanced_settings["keep_log_open"] = self.keep_open_var.get()
        
        self.advanced_settings["auto_serial_on_success"] = self.auto_serial_var.get()
        
        delay_val = self.entry_delay.get().strip()
        if not delay_val:
            delay_val = "2"
        self.advanced_settings["serial_open_delay"] = delay_val
        
        self.settings_frame.grid_remove()
        self.main_container.grid(row=0, column=0, padx=12, pady=12, sticky="nsew")
        self._write_to_log(f"[INFO] Settings saved and applied.", is_progress=False)

    def _open_serial_monitor(self):
        selected_port_str = self.port_combobox.get()
        if "No Ports Found" in selected_port_str or not selected_port_str or "Scanning" in selected_port_str:
            self._write_to_log("[ERROR] Please select a valid serial COM port to monitor.", is_progress=False)
            return
            
        port = selected_port_str.split(" ")[0]
        # Use default speed from speed combobox for monitoring
        baud = int(self.baud_combobox.get())
        
        # Auto-close the log window when the serial monitor opens
        if self.log_window:
            try:
                self.log_window.destroy()
            except Exception:
                pass
            self.log_window = None
        
        if not self.serial_monitor_window:
            self.serial_monitor_window = SerialMonitorWindow(
                self, 
                port=port, 
                baud=baud, 
                on_close_callback=self._on_serial_monitor_closed
            )
            
            # Position monitor window 10px right of main window
            self.update_idletasks()
            x = self.winfo_x()
            y = self.winfo_y()
            width = self.winfo_width()
            
            mon_x = x + width + 10
            mon_y = y
            self.serial_monitor_window.geometry(f"640x480+{mon_x}+{mon_y}")
        else:
            self.serial_monitor_window.lift()
            self.serial_monitor_window.focus_force()
            
    def _on_serial_monitor_closed(self):
        self.serial_monitor_window = None

    def _open_log_window(self):
        if not self.log_window:
            self.log_window = LogWindow(self, on_close_callback=self._on_log_window_closed)
            
            # Position log window 10px right of main window
            self.update_idletasks()
            x = self.winfo_x()
            y = self.winfo_y()
            width = self.winfo_width()
            
            log_x = x + width + 10
            log_y = y
            self.log_window.geometry(f"620x480+{log_x}+{log_y}")
            
            for text, is_progress in self.log_history:
                self.log_window.append_text(text, is_progress)
        else:
            self.log_window.lift()
            self.log_window.focus_force()

    def _on_log_window_closed(self):
        self.log_window = None

    def _close_log_window_if_not_active(self):
        if not self.is_flashing and self.log_window:
            self.log_window.destroy()
            self.log_window = None

    def _refresh_ports(self):
        ports_data = flasher_backend.get_serial_ports()
        if not ports_data:
            self.port_combobox.configure(values=["No Ports Found"])
            self.port_combobox.set("No Ports Found")
        else:
            port_strings = [f"{p['port']} ({p['description']})" for p in ports_data]
            self.port_combobox.configure(values=port_strings)
            self.port_combobox.set(port_strings[0])
            
    def _start_port_auto_refresh(self):
        def poll_ports():
            while True:
                threading.Event().wait(1.5)
                if self.is_flashing:
                    continue
                try:
                    ports = flasher_backend.get_serial_ports()
                    ports_str_list = [f"{p['port']} ({p['description']})" for p in ports]
                    if ports_str_list != self.last_ports_list:
                        self.last_ports_list = ports_str_list
                        self.after(10, lambda p=ports_str_list: self._update_ports_dropdown(p))
                except Exception:
                    pass
                    
        t = threading.Thread(target=poll_ports, daemon=True)
        t.start()
        
    def _update_ports_dropdown(self, port_strings: List[str]):
        if not port_strings:
            self.port_combobox.configure(values=["No Ports Found"])
            self.port_combobox.set("No Ports Found")
        else:
            self.port_combobox.configure(values=port_strings)
            current = self.port_combobox.get()
            if current not in port_strings:
                self.port_combobox.set(port_strings[0])
            
    def _add_file_row(self, label_text: str = "Custom Bin", offset: str = "0x10000", is_enabled: bool = False):
        row = FlashRow(
            self.files_scroll_frame, 
            index=len(self.file_rows), 
            label_text=label_text,
            on_remove=self._remove_file_row,
            default_offset=offset,
            is_enabled=is_enabled
        )
        row.grid(row=len(self.file_rows), column=0, padx=3, pady=2, sticky="ew")
        self.file_rows.append(row)
        
    def _remove_file_row(self, row: FlashRow):
        row.grid_forget()
        row.destroy()
        self.file_rows.remove(row)
        for idx, r in enumerate(self.file_rows):
            r.index = idx
            r.grid(row=idx, column=0, padx=3, pady=2, sticky="ew")
            
    def _add_default_rows(self):
        self._add_file_row(label_text="Bootloader", offset="0x1000", is_enabled=False)
        self._add_file_row(label_text="Partitions", offset="0x8000", is_enabled=False)
        self._add_file_row(label_text="Boot App / OTA", offset="0xe000", is_enabled=False)
        self._add_file_row(label_text="App Firmware", offset="0x10000", is_enabled=True)
        
    def _clear_log(self):
        self.log_history.clear()
        if self.log_window:
            self.log_window._clear_log()
            
    def _write_to_log(self, text: str, is_progress: bool = False):
        self.log_queue.put((text, is_progress))
        
    def _check_log_queue(self):
        try:
            while True:
                item = self.log_queue.get_nowait()
                if isinstance(item, tuple) and len(item) == 2 and item[0] == "__HW_INFO__":
                    chip, mac, flash = item[1]
                    parts = []
                    if chip:
                        parts.append(f"Chip: {chip}")
                    else:
                        parts.append("Chip: --")
                    if flash:
                        parts.append(f"Flash Size: {flash}")
                    else:
                        parts.append("Flash Size: --")
                    if mac:
                        parts.append(f"MAC: {mac}")
                    else:
                        parts.append("MAC: --")
                    
                    self.lbl_hw_info.configure(text="  |  ".join(parts))
                else:
                    text, is_progress = item
                    
                    # Update logs buffer
                    if is_progress and self.last_line_was_progress and self.log_history:
                        self.log_history[-1] = (text, is_progress)
                    else:
                        self.log_history.append((text, is_progress))
                        
                    self.last_line_was_progress = is_progress
                    
                    if self.log_window:
                        self.log_window.append_text(text, is_progress)
                        
                    # Extract percentage progress
                    pct_match = re.search(r"\((\d+)\s*%\)", text)
                    if pct_match:
                        pct = int(pct_match.group(1))
                        self._animate_progress(pct / 100.0)
                        self.lbl_status.configure(text=f"Status: Flashing ({pct}%)")
                        
                self.log_queue.task_done()
        except queue.Empty:
            pass
        self.after(50, self._check_log_queue)
        
    def _animate_progress(self, target_val: float):
        if not self.is_flashing:
            self.progress_bar.set(target_val)
            return
            
        current_val = self.progress_bar.get()
        if abs(current_val - target_val) < 0.005:
            self.progress_bar.set(target_val)
            return
            
        step = 0.015
        if current_val < target_val:
            next_val = min(current_val + step, target_val)
        else:
            next_val = max(current_val - step, target_val)
            
        self.progress_bar.set(next_val)
        self.after(10, lambda: self._animate_progress(target_val))

    def _animate_pulse(self):
        if not self.is_flashing:
            self.progress_bar.configure(progress_color="#1F538D")
            return
            
        colors = [
            "#1F538D", "#225D9D", "#2667AD", "#2971BD",
            "#2D7BCD", "#3085DD", "#2D7BCD", "#2971BD",
            "#2667AD", "#225D9D"
        ]
        
        idx = getattr(self, "_pulse_idx", 0)
        next_idx = (idx + 1) % len(colors)
        self._pulse_idx = next_idx
        
        self.progress_bar.configure(progress_color=colors[idx])
        self.after(100, self._animate_pulse)

    def _animate_status_dots(self):
        if not self.is_flashing:
            return
            
        dots = getattr(self, "_status_dots", "")
        if dots == "...":
            dots = ""
        elif dots == "..":
            dots = "..."
        elif dots == ".":
            dots = ".."
        else:
            dots = "."
        self._status_dots = dots
        
        current_text = self.lbl_status.cget("text")
        pct_match = re.search(r"\(\d+%\)", current_text)
        if pct_match:
            pct_str = pct_match.group(0)
            base = current_text.replace(pct_str, "").strip()
            base = re.sub(r"\.*$", "", base)
            new_text = f"{base}{dots} {pct_str}"
        else:
            base = re.sub(r"\.*$", "", current_text)
            new_text = f"{base}{dots}"
            
        self.lbl_status.configure(text=new_text)
        self.after(400, self._animate_status_dots)

    def _animate_terminal_cursor(self):
        if not getattr(self, "_cursor_blink_active", False) or self.is_flashing or not self.log_window:
            return
            
        cursor_visible = getattr(self, "_cursor_visible", False)
        self._cursor_visible = not cursor_visible
        
        self.log_window.log_text.configure(state="normal")
        content = self.log_window.log_text.get("end-2c", "end-1c")
        if content == "█":
            self.log_window.log_text.delete("end-2c", "end-1c")
            
        if self._cursor_visible:
            self.log_window.log_text.insert(tk.END, "█")
            
        self.log_window.log_text.configure(state="disabled")
        self.after(600, self._animate_terminal_cursor)

    def _start_cursor_blink(self):
        if not getattr(self, "_cursor_blink_active", False):
            self._cursor_blink_active = True
            self._animate_terminal_cursor()

    def _stop_cursor_blink(self):
        self._cursor_blink_active = False
        if self.log_window:
            self.log_window.log_text.configure(state="normal")
            content = self.log_window.log_text.get("end-2c", "end-1c")
            if content == "█":
                self.log_window.log_text.delete("end-2c", "end-1c")
            self.log_window.log_text.configure(state="disabled")

    def _update_hw_info(self, chip: str = None, mac: str = None, flash: str = None):
        self.log_queue.put(("__HW_INFO__", (chip, mac, flash)))

    def _set_ui_state(self, is_running: bool):
        self.is_flashing = is_running
        state = "disabled" if is_running else "normal"
        
        self.port_combobox.configure(state=state)
        self.baud_combobox.configure(state=state)
        self.btn_refresh.configure(state=state)
        self.btn_settings.configure(state=state)
        self.btn_flash.configure(state=state)
        self.btn_erase_only.configure(state=state)
        
        for r in self.file_rows:
            r.chk_enabled.configure(state=state)
            if not is_running:
                r._toggle_state()
            else:
                r.entry_path.configure(state="disabled")
                r.btn_browse.configure(state="disabled")
                r.entry_offset.configure(state="disabled")
                
        self.btn_cancel.configure(state="normal" if is_running else "disabled")
        
        if is_running:
            self._stop_cursor_blink()
            self._update_hw_info(chip=None, mac=None, flash=None) # Reset status
            
            # Close serial monitor if open to release COM port for esptool
            if self.serial_monitor_window:
                try:
                    self.serial_monitor_window.destroy()
                except Exception:
                    pass
                self.serial_monitor_window = None
            
            # Auto-open log window if configured
            if self.advanced_settings["auto_open_log"]:
                self._open_log_window()
                
            self.after(100, self._animate_pulse)
            self.after(100, self._animate_status_dots)
        else:
            self._start_cursor_blink()
            
            # Auto-close log window if configured
            if not self.advanced_settings["keep_log_open"]:
                self.after(2000, self._close_log_window_if_not_active)
        
    def _cancel_operation(self):
        if self.is_flashing:
            self._write_to_log("\n[!] User cancelled flashing operation. Terminating subprocess...", is_progress=False)
            self.cancel_requested = True
            
    def _start_flashing(self):
        selected_port_str = self.port_combobox.get()
        if "No Ports Found" in selected_port_str or not selected_port_str or "Scanning" in selected_port_str:
            self._write_to_log("[ERROR] Please select a valid serial COM port.", is_progress=False)
            return
        
        port = selected_port_str.split(" ")[0]
        baud = int(self.baud_combobox.get())
        
        files_with_offsets: List[Tuple[str, str]] = []
        for r in self.file_rows:
            data = r.get_data()
            if data:
                files_with_offsets.append(data)
                
        if not files_with_offsets:
            self._write_to_log("[ERROR] No files selected. Enable a row and select a bin file.", is_progress=False)
            return
            
        for file_path, _ in files_with_offsets:
            if not os.path.exists(file_path):
                self._write_to_log(f"[ERROR] File does not exist: {file_path}", is_progress=False)
                return
                
        self._clear_log()
        self._set_ui_state(True)
        self.progress_bar.set(0)
        self.lbl_status.configure(text="Status: Preparing flash...")
        self.cancel_requested = False
        
        self.flash_thread = threading.Thread(
            target=self._run_flashing_task,
            args=(port, baud, files_with_offsets, self.erase_var.get())
        )
        self.flash_thread.daemon = True
        self.flash_thread.start()
        
    def _run_flashing_task(self, port: str, baud: int, files_with_offsets: List[Tuple[str, str]], erase_first: bool):
        try:
            self.after(10, lambda: self.log_window.start_spinner("Flashing firmware") if self.log_window else None)
            cmd = flasher_backend.build_flash_command(port, baud, files_with_offsets, erase_first, self.advanced_settings)
            self._write_to_log(f"Running command: {' '.join(cmd)}\n", is_progress=False)
            
            process = flasher_backend.subprocess.Popen(
                cmd,
                stdout=flasher_backend.subprocess.PIPE,
                stderr=flasher_backend.subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=flasher_backend.subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )
            
            while True:
                if self.cancel_requested:
                    process.terminate()
                    process.wait()
                    break
                    
                line = process.stdout.readline() if process.stdout else ""
                if not line and process.poll() is not None:
                    break
                if line:
                    is_prog = "writing at" in line.lower() or "erasing" in line.lower() or "hash of data verified" in line.lower()
                    self._write_to_log(line, is_progress=is_prog)
                    
                    if "detecting chip type..." in line.lower():
                        chip_match = re.search(r"Detecting chip type\.\.\.\s*([A-Za-z0-9\-]+)", line, re.IGNORECASE)
                        if chip_match:
                            self._update_hw_info(chip=chip_match.group(1))
                    elif "chip is" in line.lower():
                        chip_match = re.search(r"Chip is\s*([A-Za-z0-9\-\(\)\s]+)", line, re.IGNORECASE)
                        if chip_match:
                            self._update_hw_info(chip=chip_match.group(1).strip())
                    elif "mac:" in line.lower():
                        mac_match = re.search(r"mac:\s*([0-9a-fA-F:]{17})", line, re.IGNORECASE)
                        if mac_match:
                            self._update_hw_info(mac=mac_match.group(1))
                    elif "detected flash size:" in line.lower():
                        flash_match = re.search(r"detected flash size:\s*([A-Za-z0-9]+)", line, re.IGNORECASE)
                        if flash_match:
                            self._update_hw_info(flash=flash_match.group(1))
                    
            return_code = process.poll()
            
            if self.cancel_requested:
                self._write_to_log("\n[CANCELLED] Flashing aborted by user.", is_progress=False)
                self.lbl_status.configure(text="Status: Cancelled")
                self.progress_bar.set(0)
            elif return_code == 0:
                self._write_to_log("\n[SUCCESS] Flashing completed successfully!", is_progress=False)
                self.lbl_status.configure(text="Status: Success")
                self.progress_bar.set(1.0)
                
                # Auto-open serial monitor if configured
                if self.advanced_settings.get("auto_serial_on_success", True):
                    try:
                        delay = float(self.advanced_settings.get("serial_open_delay", 2.0))
                    except ValueError:
                        delay = 2.0
                    self._write_to_log(f"[INFO] Auto-launching Serial Monitor in {delay} seconds...", is_progress=False)
                    self.after(int(delay * 1000), self._open_serial_monitor)
            else:
                self._write_to_log(f"\n[ERROR] esptool exited with error code {return_code}.", is_progress=False)
                self.lbl_status.configure(text="Status: Failed")
                
        except Exception as e:
            self._write_to_log(f"\n[EXCEPTION] Error encountered during flash task: {str(e)}", is_progress=False)
            self.lbl_status.configure(text="Status: Exception Error")
        finally:
            self.after(10, lambda: self.log_window.stop_spinner() if self.log_window else None)
            self._set_ui_state(False)

    def _start_erase_only(self):
        selected_port_str = self.port_combobox.get()
        if "No Ports Found" in selected_port_str or not selected_port_str or "Scanning" in selected_port_str:
            self._write_to_log("[ERROR] Please select a valid serial COM port.", is_progress=False)
            return
        
        port = selected_port_str.split(" ")[0]
        baud = int(self.baud_combobox.get())
        
        self._clear_log()
        self._set_ui_state(True)
        self.progress_bar.set(0)
        self.lbl_status.configure(text="Status: Erasing chip flash...")
        self.cancel_requested = False
        
        self.flash_thread = threading.Thread(
            target=self._run_erase_task,
            args=(port, baud)
        )
        self.flash_thread.daemon = True
        self.flash_thread.start()
        
    def _run_erase_task(self, port: str, baud: int):
        try:
            self.after(10, lambda: self.log_window.start_spinner("Erasing flash chip") if self.log_window else None)
            cmd = flasher_backend.build_erase_command(port, baud)
            self._write_to_log(f"Running command: {' '.join(cmd)}\n", is_progress=False)
            
            process = flasher_backend.subprocess.Popen(
                cmd,
                stdout=flasher_backend.subprocess.PIPE,
                stderr=flasher_backend.subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=flasher_backend.subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )
            
            while True:
                if self.cancel_requested:
                    process.terminate()
                    process.wait()
                    break
                    
                line = process.stdout.readline() if process.stdout else ""
                if not line and process.poll() is not None:
                    break
                if line:
                    is_prog = "erasing" in line.lower()
                    self._write_to_log(line, is_progress=is_prog)
                    
                    if "detecting chip type..." in line.lower():
                        chip_match = re.search(r"Detecting chip type\.\.\.\s*([A-Za-z0-9\-]+)", line, re.IGNORECASE)
                        if chip_match:
                            self._update_hw_info(chip=chip_match.group(1))
                    elif "chip is" in line.lower():
                        chip_match = re.search(r"Chip is\s*([A-Za-z0-9\-\(\)\s]+)", line, re.IGNORECASE)
                        if chip_match:
                            self._update_hw_info(chip=chip_match.group(1).strip())
                    elif "mac:" in line.lower():
                        mac_match = re.search(r"mac:\s*([0-9a-fA-F:]{17})", line, re.IGNORECASE)
                        if mac_match:
                            self._update_hw_info(mac=mac_match.group(1))
                    elif "detected flash size:" in line.lower():
                        flash_match = re.search(r"detected flash size:\s*([A-Za-z0-9]+)", line, re.IGNORECASE)
                        if flash_match:
                            self._update_hw_info(flash=flash_match.group(1))
                    
            return_code = process.poll()
            
            if self.cancel_requested:
                self._write_to_log("\n[CANCELLED] Erase aborted by user.", is_progress=False)
                self.lbl_status.configure(text="Status: Cancelled")
            elif return_code == 0:
                self._write_to_log("\n[SUCCESS] Flash chip erased successfully!", is_progress=False)
                self.lbl_status.configure(text="Status: Success (Erased)")
                self.progress_bar.set(1.0)
            else:
                self._write_to_log(f"\n[ERROR] esptool exited with error code {return_code}.", is_progress=False)
                self.lbl_status.configure(text="Status: Failed")
                
        except Exception as e:
            self._write_to_log(f"\n[EXCEPTION] Error encountered during erase task: {str(e)}", is_progress=False)
            self.lbl_status.configure(text="Status: Exception Error")
        finally:
            self.after(10, lambda: self.log_window.stop_spinner() if self.log_window else None)
            self._set_ui_state(False)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--cli-esptool":
        import esptool
        sys.exit(esptool.main(sys.argv[2:]))
    else:
        app = ESP32FlasherApp()
        app.mainloop()
