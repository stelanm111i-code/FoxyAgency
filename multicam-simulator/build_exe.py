import os
import sys
import subprocess

def build():
    print("=== foxyagency Executable Build Script ===")
    
    # Check if pyinstaller is installed
    try:
        import PyInstaller
        print("PyInstaller detected.")
    except ImportError:
        print("Error: PyInstaller is not installed. Installing it now...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)

    # Clean previous builds
    print("Cleaning previous builds...")
    for folder in ["build", "dist"]:
        if os.path.exists(folder):
            import shutil
            shutil.rmtree(folder)
            print(f"Removed old '{folder}' folder.")

    # PyInstaller command arguments
    # --noconsole: hides cmd window
    # --add-data: bundles folders (templates;templates and static;static)
    # --name: output executable name
    # --onefile: packages everything into one single .exe file
    
    command = [
        "pyinstaller",
        "--noconsole",
        "--onefile",
        "--name=foxyagency",
        "--add-data=templates;templates",
        "--add-data=static;static",
        "main.py"
    ]
    
    print(f"Running command: {' '.join(command)}")
    try:
        subprocess.run(command, check=True)
        print("\n=== BUILD SUCCESSFUL! ===")
        print("The compiled standalone application is available at: dist/foxyagency.exe")
        print("You can copy this file anywhere, but remember to copy the 'drivers' folder next to it if you need to install virtual cameras on other PCs.")
    except subprocess.CalledProcessError as e:
        print(f"\nBuild failed with exit code {e.returncode}")
        sys.exit(e.returncode)

if __name__ == "__main__":
    build()
