import os
import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Tuple, List, Union, Dict, Any
import subprocess
import tempfile
import re

class VideoProcessor:
    def __init__(self):
        """Initialize the video processor."""
        self.temp_dir = Path("temp")
        self.temp_dir.mkdir(exist_ok=True)
    
    def get_video_info(self, video_path: Union[str, Path]) -> Optional[dict]:
        """
        Get information about a video file.
        
        Args:
            video_path: Path to the video file
            
        Returns:
            Dictionary with video information or None if error
        """
        try:
            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                return None
                
            info = {
                'width': int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                'height': int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                'fps': cap.get(cv2.CAP_PROP_FPS),
                'frame_count': int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
                'duration': int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) / cap.get(cv2.CAP_PROP_FPS)
            }
            cap.release()
            return info
            
        except Exception as e:
            print(f"Error getting video info: {str(e)}")
            return None
    
    def extract_frames(
        self,
        video_path: Union[str, Path],
        output_dir: Union[str, Path],
        fps: Optional[float] = None,
        size: Optional[Tuple[int, int]] = None,
        start_time: float = 0,
        duration: Optional[float] = None
    ) -> bool:
        """
        Extract frames from a video file.
        
        Args:
            video_path: Path to the input video
            output_dir: Directory to save extracted frames
            fps: Target FPS (None for original)
            size: Target size as (width, height) (None for original)
            start_time: Start time in seconds
            duration: Duration in seconds to extract (None for full video)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Build FFmpeg command
            cmd = [
                'ffmpeg',
                '-y',
                '-ss', str(start_time),
                '-i', str(video_path)
            ]
            
            if duration is not None:
                cmd.extend(['-t', str(duration)])
                
            if fps is not None:
                cmd.extend(['-r', str(fps)])
                
            if size is not None:
                cmd.extend(['-vf', f'scale={size[0]}:{size[1]}'])
                
            cmd.extend([
                '-q:v', '2',
                '-f', 'image2',
                str(output_dir / 'frame_%06d.jpg')
            ])
            
            # Run FFmpeg
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode == 0
            
        except Exception as e:
            print(f"Error extracting frames: {str(e)}")
            return False
    
    def create_video_from_frames(
        self,
        frame_dir: Union[str, Path],
        output_path: Union[str, Path],
        fps: float = 25.0,
        audio_path: Optional[Union[str, Path]] = None
    ) -> bool:
        """
        Create a video from a sequence of frames.
        
        Args:
            frame_dir: Directory containing frame images
            output_path: Path to save the output video
            fps: Frames per second
            audio_path: Optional audio file to include
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            frame_dir = Path(frame_dir)
            output_path = Path(output_path)
            
            # Find all frame files
            frame_files = sorted(frame_dir.glob('*.jpg'))
            if not frame_files:
                print("No frame files found")
                return False
            
            # Read first frame to get dimensions
            first_frame = cv2.imread(str(frame_files[0]))
            if first_frame is None:
                print("Error reading first frame")
                return False
                
            height, width = first_frame.shape[:2]
            
            # Create temporary video file
            temp_video = self.temp_dir / 'temp_video.mp4'
            
            # Create video from frames
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            out = cv2.VideoWriter(str(temp_video), fourcc, fps, (width, height))
            
            for frame_file in frame_files:
                frame = cv2.imread(str(frame_file))
                if frame is not None:
                    out.write(frame)
            
            out.release()
            
            # Add audio if provided
            if audio_path is not None and Path(audio_path).exists():
                # Create temporary output
                temp_output = self.temp_dir / 'temp_output.mp4'
                
                # Combine video and audio
                cmd = [
                    'ffmpeg',
                    '-y',
                    '-i', str(temp_video),
                    '-i', str(audio_path),
                    '-c:v', 'copy',
                    '-c:a', 'aac',
                    '-strict', 'experimental',
                    '-shortest',
                    str(temp_output)
                ]
                
                result = subprocess.run(cmd, capture_output=True, text=True)
                if result.returncode != 0:
                    print(f"Error adding audio: {result.stderr}")
                    return False
                
                # Replace the video with the one that has audio
                temp_video.unlink()
                temp_output.rename(temp_video)
            
            # Move to final destination
            temp_video.rename(output_path)
            return True
            
        except Exception as e:
            print(f"Error creating video: {str(e)}")
            return False
    
    def extract_face(
        self,
        video_path: Union[str, Path],
        output_path: Union[str, Path],
        face_box: Tuple[int, int, int, int],
        padding: int = 20
    ) -> bool:
        """
        Extract and crop a face region from a video.
        
        Args:
            video_path: Path to the input video
            output_path: Path to save the output video
            face_box: Bounding box of the face (x, y, w, h)
            padding: Additional padding around the face
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            x, y, w, h = face_box
            
            # Add padding
            x = max(0, x - padding)
            y = max(0, y - padding)
            w = min(w + 2 * padding, 10000)  # Arbitrary large number
            h = min(h + 2 * padding, 10000)
            
            # Build FFmpeg command
            cmd = [
                'ffmpeg',
                '-y',
                '-i', str(video_path),
                '-filter:v', f'crop={w}:{h}:{x}:{y}',
                '-c:a', 'copy',
                str(output_path)
            ]
            
            # Run FFmpeg
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode == 0
            
        except Exception as e:
            print(f"Error extracting face: {str(e)}")
            return False
    
    def resize_video(
        self,
        input_path: Union[str, Path],
        output_path: Union[str, Path],
        size: Tuple[int, int],
        keep_aspect_ratio: bool = True
    ) -> bool:
        """
        Resize a video.
        
        Args:
            input_path: Path to the input video
            output_path: Path to save the output video
            size: Target size as (width, height)
            keep_aspect_ratio: Whether to maintain aspect ratio
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Build FFmpeg command
            cmd = [
                'ffmpeg',
                '-y',
                '-i', str(input_path),
                '-c:a', 'copy'
            ]
            
            if keep_aspect_ratio:
                cmd.extend(['-vf', f'scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease,pad={size[0]}:{size[1]}:(ow-iw)/2:(oh-ih)/2'])
            else:
                cmd.extend(['-vf', f'scale={size[0]}:{size[1]}'])
            
            cmd.append(str(output_path))
            
            # Run FFmpeg
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode == 0
            
        except Exception as e:
            print(f"Error resizing video: {str(e)}")
            return False
            
    def get_video_duration(self, video_path: Union[str, Path]) -> Optional[float]:
        """
        Get the duration of a video file in seconds.
        
        Args:
            video_path: Path to the video file
            
        Returns:
            Duration in seconds, or None if the file cannot be read
        """
        try:
            # First try with OpenCV (faster for supported formats)
            cap = cv2.VideoCapture(str(video_path))
            if cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS)
                frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                cap.release()
                if fps > 0 and frame_count > 0:
                    return frame_count / fps
            
            # Fall back to FFprobe if OpenCV fails
            cmd = [
                'ffprobe',
                '-v', 'error',
                '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(video_path)
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                # Parse the duration from FFprobe output
                match = re.search(r'([0-9]+\.?[0-9]*)', result.stdout)
                if match:
                    return float(match.group(1))
            return None
            
        except Exception as e:
            print(f"Error getting video duration: {str(e)}")
            return None
