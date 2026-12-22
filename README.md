# LipSyncIt

A Python application for generating lip-synced videos using AI. This tool combines voice synthesis with Wav2Lip to create realistic lip-synced videos from text input.

## Features

- Text-to-speech with customizable voices
- Video lip-syncing using Wav2Lip
- Simple and intuitive GUI
- Real-time preview of original and processed videos
- Adjustable parameters for fine-tuning output

## Prerequisites

- Python 3.10 or higher
- FFmpeg (must be in system PATH)
- CUDA-compatible GPU (recommended for faster processing)

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/LipSyncIt.git
   cd LipSyncIt
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   .\venv\Scripts\activate  # On Windows
   source venv/bin/activate  # On Linux/Mac
   ```

3. Install the required packages:
   ```bash
   pip install -r requirements.txt
   ```

4. Set up Wav2Lip:
   ```bash
   python setup_wav2lip.py
   ```
   This will download the necessary model files and set up the environment.

## Usage

1. Run the application:
   ```bash
   python app.py
   ```

2. In the application:
   - Enter your script in the text box
   - Select a voice sample from the dropdown
   - Load a video file
   - Adjust the sliders as needed
   - Click "Generate Lip Sync" to start the process

## Directory Structure

```
LipSyncIt/
├── app.py                 # Main application
├── setup_wav2lip.py       # Wav2Lip setup script
├── requirements.txt       # Python dependencies
├── samples/               # Voice samples (.wav files)
├── temp/                 # Temporary files
├── assets/               # Application assets
│   └── gui/              # GUI assets (icons, etc.)
└── Wav2Lip/              # Wav2Lip repository
```

## Adding Voice Samples

Place your voice sample files (in .wav format) in the `samples/` directory. They will be automatically detected and available in the voice selection dropdown.

## Troubleshooting

- If you encounter issues with video playback, ensure FFmpeg is installed and in your system PATH.
- For CUDA-related errors, make sure you have the correct version of PyTorch installed for your CUDA version.
- If the application crashes during processing, check the console output for error messages.

## License

This project is licensed under the MIT License - see the LICENSE file for details.
