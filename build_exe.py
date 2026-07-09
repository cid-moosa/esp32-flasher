import os
import sys
import subprocess
import shutil

def build_executable():
    print("Starting build process for ESP32 Flasher...")
    
    # 1. Verify virtual environment python and packages
    try:
        import customtkinter
        import PyInstaller
    except ImportError as e:
        print(f"Error: Missing required packages: {e}")
        print("Please ensure the virtual environment is activated and dependencies are installed.")
        sys.exit(1)
        
    # Get customtkinter installation folder path to bundle its assets
    ctk_path = os.path.dirname(customtkinter.__file__)
    print(f"Found CustomTkinter at: {ctk_path}")
    
    # Get esptool targets folder path to bundle its stub json files
    import esptool
    esptool_path = os.path.dirname(esptool.__file__)
    esptool_targets_path = os.path.join(esptool_path, "targets")
    print(f"Found esptool targets at: {esptool_targets_path}")
    
    # Define build parameters
    script_name = "flasher_gui.py"
    app_name = "ESP32_Flasher"
    
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconsole",
        "--onefile",
        f"--name={app_name}",
        f"--add-data={ctk_path}{os.pathsep}customtkinter",
        f"--add-data={esptool_targets_path}{os.pathsep}esptool/targets",
        f"--add-data=logo.png{os.pathsep}.",
        f"--add-data=logo.ico{os.pathsep}.",
        "--icon=logo.ico",
        script_name
    ]
    
    print(f"Executing: {' '.join(cmd)}")
    
    # Clean previous build artifacts if they exist
    for folder in ["build", "dist"]:
        if os.path.exists(folder):
            print(f"Cleaning existing '{folder}' directory...")
            shutil.rmtree(folder)
            
    spec_file = f"{app_name}.spec"
    if os.path.exists(spec_file):
        print(f"Removing existing '{spec_file}'...")
        os.remove(spec_file)

    # Run PyInstaller
    result = subprocess.run(cmd)
    
    if result.returncode == 0:
        exe_src = os.path.join("dist", f"{app_name}.exe")
        exe_dest = f"{app_name}.exe"
        print(f"Relocating executable: {exe_src} -> {exe_dest}")
        
        # Remove old exe at root if it exists
        if os.path.exists(exe_dest):
            os.remove(exe_dest)
            
        shutil.move(exe_src, exe_dest)
        
        # Clean up build directories and spec files
        print("Cleaning up temporary PyInstaller folders...")
        for folder in ["build", "dist"]:
            if os.path.exists(folder):
                shutil.rmtree(folder)
                
        spec_file = f"{app_name}.spec"
        if os.path.exists(spec_file):
            os.remove(spec_file)
            
        print("\n" + "="*50)
        print("BUILD SUCCESSFUL!")
        print(f"Standalone executable ready at: {os.path.abspath(exe_dest)}")
        print("="*50)
    else:
        print(f"\nBuild failed with exit code {result.returncode}")
        sys.exit(result.returncode)

if __name__ == "__main__":
    build_executable()
