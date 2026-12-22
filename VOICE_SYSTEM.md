# Voice generation experiments

The current desktop entry point uses [Chatterbox](modules/chatterbox_generator.py) directly. See the [setup guide](README.md) for the required environment. The notes below describe the alternative [voice generator](modules/voice_generator.py).

## Overview

The LipSyncIt application now features a resilient voice generation system that can work in multiple modes:

1. **Primary Mode**: Uses TTS (Text-to-Speech) package with XTTS v2 model for high-quality voice cloning
2. **Fallback Mode**: When TTS is not available, the system attempts alternative methods:
   - First tries to run voice generation in the chatterbox-env environment if TTS is installed there
   - If that fails, falls back to using the reference voice sample directly

## Installation Options

### Option 1: Installing TTS in the Virtual Environment (Recommended)

To get full voice cloning functionality, install the TTS package in your virtual environment:

```bash
# Activate the chatterbox-env (Windows)
chatterbox-env\Scripts\activate

# Install TTS
pip install TTS>=0.22.0

# Or run the updated install_dependencies.py script
python install_dependencies.py
```

### Option 2: Using Without TTS Installation

If you choose not to install TTS or encounter installation issues, the application will still work with the following limitations:

- Voice generation will use the reference voice sample directly
- You will not be able to customize the voice with different text

## How the Fallback System Works

1. **Environment Check**: On startup, the application checks if TTS is available in the current Python environment
2. **TTS-based Generation**: If TTS is available, uses it for voice generation
3. **External Environment Attempt**: If TTS is not available in the main environment, tries to use TTS in the chatterbox-env
4. **Simple Sample Copy**: If all else fails, simply copies the reference voice sample for use in lip-sync

## Troubleshooting

If you're experiencing issues with voice generation:

1. Check the console output for warnings and errors
2. Verify that the chatterbox-env is properly set up
3. Make sure you have a valid reference voice sample

## Future Improvements

- Add more detailed error messages and user feedback
- Implement a UI indicator showing which voice generation method is active
- Add options to download and install TTS through the application interface
