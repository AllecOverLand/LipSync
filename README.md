# LipSync

A Windows desktop prototype for matching a video clip to a spoken script. The PyQt6 interface separates voice generation from video processing so you can listen to the audio before running the more expensive lip-sync step.

## First render

1. Use a short clip and a voice recording you have permission to use. Place the WAV recording in `samples/` and select **Refresh**.
2. Select **Load Video**, then **Preview & Select Chunk** to trim the input.
3. Enter the script, select the voice sample and choose **Generate Voice**. Listen with **Preview Generated Voice**.
4. Choose **Generate Lip-Sync Video**. Compare the original and processed clips using their playback controls.

## Development setup

Use Windows PowerShell from the repository root. Start with Python 3.10, Git and FFmpeg on PATH. The application expects a separate Windows Python environment for Chatterbox.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m venv chatterbox-env
.\chatterbox-env\Scripts\python.exe -m pip install chatterbox-tts==0.1.1
git clone https://github.com/Rudrabha/Wav2Lip.git Wav2Lip
```

Check the [Wav2Lip project](https://github.com/Rudrabha/Wav2Lip) for model terms and compatible dependencies before downloading weights. The [setup helper](setup_wav2lip.py) expects the source checkout to exist. It downloads models and installs upstream packages into the active environment. Review it first because older model links and dependency pins may need adjustment.

```powershell
python setup_wav2lip.py
python lip_sync_app.py
```

## Troubleshooting by stage

| Symptom | Check |
| --- | --- |
| Application cannot find Chatterbox | Confirm `chatterbox-env/Scripts/python.exe` exists. See [voice generation](modules/chatterbox_generator.py). |
| Voice list is empty | Use WAV files directly inside `samples/` and refresh the list. |
| Inference fails immediately | Check `Wav2Lip/inference.py`, `Wav2Lip/checkpoints/wav2lip_gan.pth` and the face detector weights. |
| Processing runs out of GPU memory | Try a shorter clip and smaller batch sizes. Check the inference output in the console. |

The repository contains application code. Bring your own media and model weights. Keep personal recordings and generated files out of version control.

## License

The application code is described as MIT licensed. Third-party projects, models and assets have their own terms.
