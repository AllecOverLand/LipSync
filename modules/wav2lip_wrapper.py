import os
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple
import cv2
import numpy as np

class Wav2LipWrapper:
    def __init__(self, wav2lip_path: str):
        """
        Initialize the Wav2Lip wrapper.
        
        Args:
            wav2lip_path: Path to the Wav2Lip repository
        """
        self.wav2lip_path = Path(wav2lip_path)
        self.checkpoint_path = self.wav2lip_path / 'checkpoints' / 'wav2lip_gan.pth'
        self.face_detector = 'sfd'
        self.pads = [0, 10, 0, 0]  # pad: [top, bottom, left, right]
        self.img_size = 96
        self.mel_step_size = 16
        self.fps = 25
        
        # Add Wav2Lip to Python path
        sys.path.insert(0, str(self.wav2lip_path))
        
    def check_models_exist(self) -> bool:
        """Check if required model files exist."""
        return self.checkpoint_path.exists()
    
    def generate_lip_sync(
        self,
        video_path: str,
        audio_path: str,
        output_path: str,
        face_det_batch_size: int = 4,
        wav2lip_batch_size: int = 16,
        resize_factor: int = 1,
        crop: Optional[Tuple[int, int, int, int]] = None,
        rotate: bool = False,
        box: Tuple[int, int, int, int] = None,
        nosmooth: bool = False,
    ) -> bool:
        print(f"Starting Wav2Lip generation with video: {video_path}, audio: {audio_path}")
        print(f"Output path: {output_path}")
        print(f"Parameters: face_det_batch_size={face_det_batch_size}, wav2lip_batch_size={wav2lip_batch_size}")
        
        try:
            # Build the command
            cmd = [
                sys.executable, str(self.wav2lip_path / 'inference.py'),
                '--checkpoint_path', str(self.checkpoint_path),
                '--face', video_path,
                '--audio', audio_path,
                '--outfile', output_path,
                '--face_det_batch_size', str(face_det_batch_size),
                '--wav2lip_batch_size', str(wav2lip_batch_size),
                '--resize_factor', str(resize_factor),
                '--img_size', str(self.img_size),
                '--fps', str(self.fps),
                '--pads', ','.join(map(str, self.pads)),
            ]
            
            if crop:
                cmd.extend(['--crop', str(crop[0]), str(crop[1]), str(crop[2]), str(crop[3])])
            if rotate:
                cmd.append('--rotate')
            if box:
                cmd.extend(['--box', str(box[0]), str(box[1]), str(box[2]), str(box[3])])
            if nosmooth:
                cmd.append('--nosmooth')
                
            print(f"Executing command: {' '.join(cmd)}")
            
            # Run the command and capture output
            result = subprocess.run(cmd, capture_output=True, text=True)
            print(f"Wav2Lip stdout:\n{result.stdout}")
            print(f"Wav2Lip stderr:\n{result.stderr}")
            
            if result.returncode != 0:
                print(f"Wav2Lip failed with exit code {result.returncode}")
                return False
                
            return os.path.exists(output_path)
            
        except Exception as e:
            print(f"Error in Wav2LipWrapper: {str(e)}")
            return False
    
    @staticmethod
    def extract_audio(video_path: str, audio_path: str) -> bool:
        """Extract audio from video file."""
        try:
            cmd = [
                'ffmpeg',
                '-y',
                '-i', str(video_path),
                '-vn',
                '-acodec', 'pcm_s16le',
                '-ar', '16000',
                '-ac', '1',
                str(audio_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode == 0
            
        except Exception as e:
            print(f"Error extracting audio: {str(e)}")
            return False
    
    @staticmethod
    def combine_audio_video(video_path: str, audio_path: str, output_path: str) -> bool:
        """Combine video and audio files."""
        try:
            cmd = [
                'ffmpeg',
                '-y',
                '-i', str(video_path),
                '-i', str(audio_path),
                '-c:v', 'copy',
                '-c:a', 'aac',
                '-strict', 'experimental',
                str(output_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode == 0
            
        except Exception as e:
            print(f"Error combining audio and video: {str(e)}")
            return False
