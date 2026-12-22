import os
import numpy as np
import soundfile as sf
import sounddevice as sd
from pathlib import Path
from typing import Optional, Tuple, Union, Dict, Any
import torch
import torchaudio
import json
import subprocess
import re

class AudioProcessor:
    def __init__(self, sample_rate: int = 22050, device: str = 'cuda' if torch.cuda.is_available() else 'cpu'):
        """
        Initialize the audio processor.
        
        Args:
            sample_rate: Sample rate for audio processing
            device: Device to use for processing ('cuda' or 'cpu')
        """
        self.sample_rate = sample_rate
        self.device = device
        self.voices_dir = Path("samples")
        self.voices_dir.mkdir(exist_ok=True)
    
    def list_voice_samples(self) -> list:
        """List all available voice samples."""
        return sorted([f.stem for f in self.voices_dir.glob("*.wav")])
    
    def load_voice_sample(self, voice_name: str) -> Optional[Tuple[np.ndarray, int]]:
        """
        Load a voice sample by name.
        
        Args:
            voice_name: Name of the voice sample (without extension)
            
        Returns:
            Tuple of (audio_data, sample_rate) or None if not found
        """
        voice_path = self.voices_dir / f"{voice_name}.wav"
        if not voice_path.exists():
            return None
            
        try:
            audio, sr = sf.read(str(voice_path), dtype='float32')
            if audio.ndim > 1:  # Convert to mono if needed
                audio = np.mean(audio, axis=1)
            return audio, sr
        except Exception as e:
            print(f"Error loading voice sample: {str(e)}")
            return None
    
    def play_audio(self, audio: np.ndarray, sample_rate: int = None) -> bool:
        """
        Play audio data.
        
        Args:
            audio: Audio data as numpy array
            sample_rate: Sample rate of the audio (defaults to self.sample_rate)
            
        Returns:
            bool: True if playback was successful, False otherwise
        """
        if sample_rate is None:
            sample_rate = self.sample_rate
            
        try:
            # Normalize audio to prevent clipping
            audio = audio / np.max(np.abs(audio)) * 0.9
            
            # Play the audio
            sd.play(audio, sample_rate)
            sd.wait()
            return True
        except Exception as e:
            print(f"Error playing audio: {str(e)}")
            return False
    
    def save_audio(self, audio: np.ndarray, file_path: Union[str, Path], sample_rate: int = None) -> bool:
        """
        Save audio data to a file.
        
        Args:
            audio: Audio data as numpy array
            file_path: Path to save the audio file
            sample_rate: Sample rate of the audio (defaults to self.sample_rate)
            
        Returns:
            bool: True if save was successful, False otherwise
        """
        if sample_rate is None:
            sample_rate = self.sample_rate
            
        try:
            sf.write(str(file_path), audio, sample_rate)
            return True
        except Exception as e:
            print(f"Error saving audio: {str(e)}")
            return False
    
    def resample_audio(self, audio: np.ndarray, orig_sr: int, target_sr: int) -> np.ndarray:
        """
        Resample audio to target sample rate.
        
        Args:
            audio: Input audio data
            orig_sr: Original sample rate
            target_sr: Target sample rate
            
        Returns:
            Resampled audio data
        """
        if orig_sr == target_sr:
            return audio
            
        # Convert to PyTorch tensor
        audio_tensor = torch.FloatTensor(audio).unsqueeze(0)
        
        # Resample
        resampler = torchaudio.transforms.Resample(orig_sr, target_sr)
        resampled = resampler(audio_tensor)
        
        return resampled.squeeze(0).numpy()
    
    def normalize_audio(self, audio: np.ndarray, target_level: float = -20.0) -> np.ndarray:
        """
        Normalize audio to a target level in dB.
        
        Args:
            audio: Input audio data
            target_level: Target level in dB
            
        Returns:
            Normalized audio data
        """
        # Calculate current RMS and target RMS
        rms = np.sqrt(np.mean(audio ** 2))
        if rms < 1e-6:
            return audio
            
        target_rms = 10 ** (target_level / 20.0)
        gain = target_rms / rms
        
        # Apply gain with limiting to prevent clipping
        normalized = np.clip(audio * gain, -0.999, 0.999)
        return normalized
        
    def get_audio_duration(self, audio_path: Union[str, Path]) -> Optional[float]:
        """
        Get the duration of an audio file in seconds.
        
        Args:
            audio_path: Path to the audio file
            
        Returns:
            Duration in seconds, or None if the file cannot be read
        """
        try:
            # First try with soundfile (faster for supported formats)
            try:
                import soundfile as sf
                with sf.SoundFile(str(audio_path)) as f:
                    return len(f) / float(f.samplerate)
            except (ImportError, RuntimeError):
                pass
            
            # Fall back to FFprobe if soundfile fails
            cmd = [
                'ffprobe',
                '-v', 'error',
                '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(audio_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                # Parse the duration from FFprobe output
                match = re.search(r'([0-9]+\.?[0-9]*)', result.stdout)
                if match:
                    return float(match.group(1))
            return None
            
        except Exception as e:
            print(f"Error getting audio duration: {str(e)}")
            return None
            
    def trim_audio(self, input_path: Union[str, Path], output_path: Union[str, Path], 
                 start_time: float, duration: float) -> bool:
        """
        Trim an audio file using FFmpeg.
        
        Args:
            input_path: Path to input audio file
            output_path: Path to save trimmed audio
            start_time: Start time in seconds
            duration: Duration to keep in seconds
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Create output directory if it doesn't exist
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir, exist_ok=True)
            
            # Build FFmpeg command
            cmd = [
                'ffmpeg',
                '-y',  # Overwrite output file if it exists
                '-ss', str(start_time),  # Start time
                '-i', str(input_path),  # Input file
                '-t', str(duration),  # Duration
                '-c:a', 'pcm_s16le',  # Keep same audio format
                str(output_path)
            ]
            
            # Run FFmpeg
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode == 0
            
        except Exception as e:
            print(f"Error trimming audio: {e}")
            return False
