import os
import sys
import subprocess
import urllib.request
import zipfile
from pathlib import Path

def download_file(url, filename):
    """Download a file from a URL with progress bar"""
    print(f"Downloading {filename}...")
    def progress(block_num, block_size, total_size):
        downloaded = block_num * block_size
        percent = min(int(downloaded * 100 / total_size), 100)
        sys.stdout.write(f"\rProgress: {percent}%")
        sys.stdout.flush()
    
    urllib.request.urlretrieve(url, filename, progress)
    print("\nDownload complete!")

def setup_wav2lip():
    # Create necessary directories
    base_dir = Path(__file__).parent
    checkpoint_dir = base_dir / "Wav2Lip" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    
    # Download pre-trained models
    models = {
        "wav2lip.pth": "https://iiitaphyd-my.sharepoint.com/personal/radrabha_m_research_iiit_ac_in/_layouts/15/download.aspx?share=EdjI7bZlgApMqsVoEUUXpLsBxqXbn5z8VTmoxp55YNDcIA",
        "wav2lip_gan.pth": "https://iiitaphyd-my.sharepoint.com/personal/radrabha_m_research_iiit_ac_in/_layouts/15/download.aspx?share=EZ9z6XCiIRhCpGLl_FQhqXIBGtqRckLZvlHqBOxJQmfoYw",
        "lipsync_expert.pth": "https://iiitaphyd-my.sharepoint.com/personal/radrabha_m_research_iiit_ac_in/_layouts/15/download.aspx?share=EVKufMHxABZH13PL6B7VcmcB-98N8MCkGH9XHkcerFdGlA"
    }
    
    # Download face detection model
    face_model_dir = base_dir / "Wav2Lip" / "face_detection" / "detection" / "sfd"
    face_model_dir.mkdir(parents=True, exist_ok=True)
    face_model_path = face_model_dir / "s3fd.pth"
    if not face_model_path.exists():
        print("Downloading face detection model...")
        download_file(
            "https://www.adrianbulat.com/downloads/python-fan/s3fd-619a316812.pth",
            str(face_model_path)
        )
    
    # Download Wav2Lip models
    for model_name, url in models.items():
        model_path = checkpoint_dir / model_name
        if not model_path.exists():
            print(f"Downloading {model_name}...")
            download_file(url, str(model_path))
    
    # Install requirements
    print("\nInstalling Python dependencies...")
    requirements = base_dir / "Wav2Lip" / "requirements.txt"
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(requirements)])
    
    # Install face_detection package
    face_detection_dir = base_dir / "Wav2Lip" / "face_detection"
    if (face_detection_dir / "setup.py").exists():
        print("\nInstalling face_detection package...")
        subprocess.check_call([sys.executable, "setup.py", "build_ext", "--inplace"], cwd=str(face_detection_dir))
    
    print("\nWav2Lip setup complete!")

if __name__ == "__main__":
    setup_wav2lip()
