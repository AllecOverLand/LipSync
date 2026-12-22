import os
import logging
import subprocess
from pathlib import Path
import cv2
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, 
    QSlider, QSpinBox, QDoubleSpinBox, QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal, QTimer, QUrl
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget
from PyQt6.QtGui import QPixmap, QImage

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('VideoTrimmer')

class VideoTrimmerDialog(QDialog):
    """Dialog for trimming video with a sliding window."""
    trimming_completed = pyqtSignal(str, float, float)  # output_path, start_time, end_time
    
    def __init__(self, video_path, window_duration=30.0, parent=None):
        """
        Initialize the video trimmer dialog.
        
        Args:
            video_path: Path to the input video
            window_duration: Duration of the sliding window in seconds
            parent: Parent widget
        """
        super().__init__(parent)
        self.video_path = video_path
        self.window_duration = window_duration
        self.video_duration = self._get_video_duration()
        self.current_position = 0.0
        self.output_video_path = ""
        
        # Initialize UI
        self.setWindowTitle("Trim Video")
        self.resize(800, 600)
        self.init_ui()
        
    def init_ui(self):
        """Initialize the user interface."""
        layout = QVBoxLayout()
        
        # Video preview
        self.video_widget = QVideoWidget()
        self.video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)
        
        # Position slider
        slider_layout = QHBoxLayout()
        self.position_label = QLabel("Position: 0:00")
        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setRange(0, int(self.video_duration * 1000))
        self.position_slider.setTracking(True)
        slider_layout.addWidget(self.position_label)
        slider_layout.addWidget(self.position_slider)
        
        # Window duration control
        duration_layout = QHBoxLayout()
        duration_layout.addWidget(QLabel("Window Duration (seconds):"))
        self.duration_spinbox = QDoubleSpinBox()
        self.duration_spinbox.setRange(1.0, min(60.0, self.video_duration))
        self.duration_spinbox.setValue(self.window_duration)
        self.duration_spinbox.setSingleStep(0.5)
        duration_layout.addWidget(self.duration_spinbox)
        
        # Window start/end display
        window_layout = QHBoxLayout()
        window_layout.addWidget(QLabel("Window:"))
        self.start_label = QLabel("Start: 0:00")
        window_layout.addWidget(self.start_label)
        window_layout.addWidget(QLabel("-"))
        self.end_label = QLabel(f"End: {self._format_time(min(self.window_duration, self.video_duration))}")
        window_layout.addWidget(self.end_label)
        
        # Buttons
        button_layout = QHBoxLayout()
        self.play_button = QPushButton("Play")
        self.trim_button = QPushButton("Select This Segment")
        self.cancel_button = QPushButton("Cancel")
        button_layout.addWidget(self.play_button)
        button_layout.addWidget(self.trim_button)
        button_layout.addWidget(self.cancel_button)
        
        # Add all to main layout
        layout.addWidget(self.video_widget)
        layout.addLayout(slider_layout)
        layout.addLayout(duration_layout)
        layout.addLayout(window_layout)
        layout.addLayout(button_layout)
        self.setLayout(layout)
        
        # Connect signals
        self.play_button.clicked.connect(self.toggle_playback)
        self.trim_button.clicked.connect(self.trim_video)
        self.cancel_button.clicked.connect(self.reject)
        self.position_slider.sliderMoved.connect(self.set_position)
        self.position_slider.sliderReleased.connect(self.seek_to_position)
        self.media_player.positionChanged.connect(self.update_position)
        self.duration_spinbox.valueChanged.connect(self.update_window_duration)
        
        # Load video
        self.media_player.setSource(QUrl.fromLocalFile(self.video_path))
        
        # Update timer
        self.update_timer = QTimer(self)
        self.update_timer.setInterval(100)  # 100ms update interval
        self.update_timer.timeout.connect(self.update_ui)
        self.update_timer.start()
        
    def _get_video_duration(self):
        """Get the duration of the video in seconds."""
        try:
            cap = cv2.VideoCapture(self.video_path)
            if not cap.isOpened():
                return 30.0
            
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            duration = frame_count / fps if fps > 0 else 30.0
            cap.release()
            
            logger.info(f"Video duration: {duration} seconds")
            return duration
        except Exception as e:
            logger.error(f"Error getting video duration: {e}")
            return 30.0
            
    def _format_time(self, seconds):
        """Format time in seconds to MM:SS format."""
        minutes = int(seconds) // 60
        seconds = int(seconds) % 60
        return f"{minutes}:{seconds:02d}"
        
    def toggle_playback(self):
        """Toggle video playback."""
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
            self.play_button.setText("Play")
        else:
            self.media_player.play()
            self.play_button.setText("Pause")
            
    def set_position(self, position):
        """Set the slider position."""
        self.current_position = position / 1000.0
        self.update_labels()
        
    def seek_to_position(self):
        """Seek to the current slider position."""
        self.media_player.setPosition(int(self.current_position * 1000))
        
    def update_position(self, position):
        """Update position from media player."""
        if not self.position_slider.isSliderDown():
            self.position_slider.setValue(position)
            self.current_position = position / 1000.0
            self.update_labels()
            
    def update_window_duration(self, value):
        """Update the window duration."""
        self.window_duration = value
        self.update_labels()
        
    def update_labels(self):
        """Update all time labels."""
        self.position_label.setText(f"Position: {self._format_time(self.current_position)}")
        
        start_time = self.current_position
        end_time = min(start_time + self.window_duration, self.video_duration)
        
        self.start_label.setText(f"Start: {self._format_time(start_time)}")
        self.end_label.setText(f"End: {self._format_time(end_time)}")
        
    def update_ui(self):
        """Update UI elements."""
        # This is called by the timer to update UI elements even when media isn't playing
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.current_position = self.media_player.position() / 1000.0
            self.update_labels()
        
    def trim_video(self):
        """Trim the video to the selected segment."""
        start_time = self.current_position
        end_time = min(start_time + self.window_duration, self.video_duration)
        
        # Create output directory if it doesn't exist
        output_dir = os.path.join(os.path.dirname(self.video_path), "temp")
        os.makedirs(output_dir, exist_ok=True)
        
        # Generate output file name
        input_filename = os.path.basename(self.video_path)
        base_name, ext = os.path.splitext(input_filename)
        self.output_video_path = os.path.join(output_dir, f"{base_name}_trimmed{ext}")
        
        # Format start and end times for ffmpeg
        start_str = self._seconds_to_ffmpeg_time(start_time)
        duration_str = self._seconds_to_ffmpeg_time(end_time - start_time)
        
        try:
            # Use ffmpeg to trim the video
            cmd = [
                "ffmpeg", "-y",
                "-i", self.video_path,
                "-ss", start_str,
                "-t", duration_str,
                "-c:v", "copy",
                "-c:a", "copy",
                self.output_video_path
            ]
            
            logger.info(f"Running ffmpeg: {' '.join(cmd)}")
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            
            logger.info(f"Video trimmed successfully: {self.output_video_path}")
            self.trimming_completed.emit(self.output_video_path, start_time, end_time)
            self.accept()
            
        except subprocess.CalledProcessError as e:
            logger.error(f"Error trimming video: {e}")
            logger.error(f"ffmpeg stderr: {e.stderr}")
            self.output_video_path = ""
        
    def _seconds_to_ffmpeg_time(self, seconds):
        """Convert seconds to ffmpeg time format (HH:MM:SS.mmm)."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:06.3f}"


class VideoTrimmer:
    """Utility class for trimming videos."""
    
    @staticmethod
    def trim_to_duration(input_path, output_path, target_duration):
        """
        Trim a video to match a specific duration.
        
        Args:
            input_path: Path to the input video
            output_path: Path to save the trimmed video
            target_duration: Target duration in seconds
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Get the current video duration
            cap = cv2.VideoCapture(input_path)
            if not cap.isOpened():
                logger.error(f"Could not open video: {input_path}")
                return False
                
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            current_duration = frame_count / fps if fps > 0 else 0
            cap.release()
            
            # If the video is already shorter than the target duration, just copy it
            if current_duration <= target_duration:
                cmd = [
                    "ffmpeg", "-y",
                    "-i", input_path,
                    "-c:v", "copy",
                    "-c:a", "copy",
                    output_path
                ]
            else:
                # Trim the video to the target duration
                cmd = [
                    "ffmpeg", "-y",
                    "-i", input_path,
                    "-t", f"{target_duration:0.3f}",
                    "-c:v", "copy",
                    "-c:a", "copy",
                    output_path
                ]
            
            logger.info(f"Running ffmpeg: {' '.join(cmd)}")
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            
            logger.info(f"Video trimmed successfully: {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Error trimming video to duration: {e}")
            return False
            
    @staticmethod
    def get_video_duration(video_path):
        """Get the duration of a video file in seconds."""
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                logger.error(f"Could not open video: {video_path}")
                return 0.0
                
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            duration = frame_count / fps if fps > 0 else 0.0
            cap.release()
            
            return duration
        except Exception as e:
            logger.error(f"Error getting video duration: {e}")
            return 0.0
            
    @staticmethod
    def get_audio_duration(audio_path):
        """Get the duration of an audio file in seconds."""
        try:
            cmd = [
                "ffprobe", 
                "-v", "error", 
                "-show_entries", "format=duration", 
                "-of", "default=noprint_wrappers=1:nokey=1", 
                audio_path
            ]
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            duration = float(result.stdout.strip())
            return duration
        except Exception as e:
            logger.error(f"Error getting audio duration: {e}")
            return 0.0
