import os
import sys
import subprocess
import platform
from pathlib import Path

def check_ffmpeg() -> bool:
    """Check if FFmpeg is installed and in PATH."""
    try:
        subprocess.run(
            ["ffmpeg", "-version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )
        return True
    except (subprocess.SubprocessError, FileNotFoundError):
        return False

def install_ffmpeg_windows():
    """Provide instructions for installing FFmpeg on Windows."""
    print("FFmpeg is not installed or not in PATH.")
    print("Please install FFmpeg by following these steps:")
    print("1. Download FFmpeg from https://www.gyan.dev/ffmpeg/builds/")
    print("2. Extract the downloaded ZIP file")
    print("3. Add the 'bin' folder to your system PATH")
    print("4. Restart your terminal and run this script again")
    
    # Open the download page in the default browser
    import webbrowser
    webbrowser.open("https://www.gyan.dev/ffmpeg/builds/")

def install_python_packages():
    """Install required Python packages."""
    requirements = [
        "PyQt6>=6.0.0",
        "numpy>=1.17.1",
        "opencv-python>=4.1.0.25",
        "torch>=1.1.0",
        "torchvision>=0.3.0",
        "librosa>=0.7.0",
        "tqdm>=4.45.0",
        "ffmpeg-python>=0.2.0",
        "requests>=2.25.1",
        "sounddevice>=0.4.2",
        "soundfile>=0.10.3",
        "pyqtgraph>=0.12.4",
        "TTS>=0.22.0"
    ]
    
    print("Installing Python packages...")
    subprocess.check_call([sys.executable, "-m", "pip", "install"] + requirements)

def setup_directories():
    """Create necessary directories."""
    directories = ["samples", "temp", "output", "assets/gui"]
    
    for directory in directories:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
    
    print("Created necessary directories.")

def main():
    print("Setting up LipSyncIt...\n")
    
    # Check Python version
    if sys.version_info < (3, 10):
        print("Error: Python 3.10 or higher is required.")
        sys.exit(1)
    
    # Check FFmpeg
    if not check_ffmpeg():
        if platform.system() == "Windows":
            install_ffmpeg_windows()
            sys.exit(1)
        else:
            print("Error: FFmpeg is not installed or not in PATH.")
            print("Please install FFmpeg and ensure it's in your system PATH.")
            sys.exit(1)
    
    # Install Python packages
    try:
        install_python_packages()
    except subprocess.CalledProcessError as e:
        print(f"Error installing Python packages: {e}")
        sys.exit(1)
    
    # Setup directories
    setup_directories()
    
    # Clone Wav2Lip if not exists
    wav2lip_dir = Path("Wav2Lip")
    if not wav2lip_dir.exists():
        print("\nCloning Wav2Lip repository...")
        try:
            subprocess.check_call(["git", "clone", "https://github.com/Rudrabha/Wav2Lip.git"])
        except subprocess.CalledProcessError as e:
            print(f"Error cloning Wav2Lip repository: {e}")
            print("Please clone it manually: https://github.com/Rudrabha/Wav2Lip")
            sys.exit(1)
    
    print("\nSetup completed successfully!")
    print("You can now run the application with: python lip_sync_app.py")

if __name__ == "__main__":
    main()
