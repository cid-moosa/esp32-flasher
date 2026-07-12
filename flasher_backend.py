import sys
import subprocess
from typing import List, Tuple, Dict, Generator
import serial.tools.list_ports

def get_serial_ports() -> List[Dict[str, str]]:
    """
    Get a list of available serial ports with their descriptions.
    
    Returns:
        List[Dict[str, str]]: List of dicts, each with 'port' and 'description'.
    """
    ports = serial.tools.list_ports.comports()
    return [{"port": p.device, "description": p.description} for p in ports]

def build_flash_command(
    port: str,
    baud: int,
    files_with_offsets: List[Tuple[str, str]],
    erase_before_flash: bool = False,
    advanced_settings: Dict[str, str] = None
) -> List[str]:
    """
    Build the esptool command list to flash files at specified offsets.
    
    Args:
        port: The COM port (e.g., 'COM3').
        baud: The baud rate (e.g., 460800).
        files_with_offsets: A list of tuples of (file_path, offset_address).
        erase_before_flash: If True, erases all flash before writing.
        advanced_settings: Optional dict of advanced parameters (before, after, flash_mode, flash_freq).
        
    Returns:
        List[str]: The command-line arguments list.
    """
    # Use the current Python executable to run esptool
    if getattr(sys, 'frozen', False):
        cmd = [
            sys.executable,
            "--cli-esptool",
        ]
    else:
        cmd = [
            sys.executable,
            sys.argv[0],
            "--cli-esptool",
        ]
    
    if advanced_settings:
        # Translate old underscore resets to new dash format to prevent warnings
        before = advanced_settings.get("before", "default-reset").replace("_", "-")
        after = advanced_settings.get("after", "hard-reset").replace("_", "-")
        cmd.extend(["--before", before, "--after", after])
        
    cmd.extend([
        "--chip",
        "auto",
        "--port",
        port,
        "--baud",
        str(baud),
        "write-flash"
    ])
    
    if advanced_settings:
        flash_mode = advanced_settings.get("flash_mode", "keep")
        flash_freq = advanced_settings.get("flash_freq", "keep")
        cmd.extend(["--flash-mode", flash_mode, "--flash-freq", flash_freq])
        
    if erase_before_flash:
        cmd.append("--erase-all")
        
    # Sort files by offset in ascending order defensively to prevent esptool overlap errors
    try:
        def parse_offset(offset_str: str) -> int:
            val = offset_str.lower().strip()
            if val.startswith("0x"):
                return int(val, 16)
            return int(val)
        sorted_files = sorted(files_with_offsets, key=lambda x: parse_offset(x[1]))
    except Exception:
        sorted_files = files_with_offsets

    for file_path, offset in sorted_files:
        cmd.append(offset)
        cmd.append(file_path)
        
    return cmd
 
def build_erase_command(port: str, baud: int) -> List[str]:
    """
    Build the esptool command list to erase the flash.
    
    Args:
        port: The COM port (e.g., 'COM3').
        baud: The baud rate (e.g., 460800).
        
    Returns:
        List[str]: The command-line arguments list.
    """
    if getattr(sys, 'frozen', False):
        cmd = [
            sys.executable,
            "--cli-esptool",
        ]
    else:
        cmd = [
            sys.executable,
            sys.argv[0],
            "--cli-esptool",
        ]
        
    cmd.extend([
        "--chip",
        "auto",
        "--port",
        port,
        "--baud",
        str(baud),
        "erase-flash"
    ])
    return cmd

def execute_command_stream(cmd: List[str]) -> Generator[str, None, int]:
    """
    Execute a subprocess command and stream its output line-by-line.
    
    Args:
        cmd: List of command arguments.
        
    Yields:
        str: Live output lines from the subprocess.
        
    Returns:
        int: The process return code.
    """
    # Start the process with stderr redirected to stdout so we capture both
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    )
    
    # Stream output line-by-line
    if process.stdout:
        for line in process.stdout:
            yield line
            
    # Wait for completion and return code
    return_code = process.wait()
    return return_code
