from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QSlider, QLabel, 
    QPushButton, QSizePolicy, QStyle
)
from PyQt6.QtCore import Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget
import os
from pathlib import Path

class TrimDialog(QDialog):
    def __init__(self, video_path: str, parent=None, max_duration: int = 30):
        super().__init__(parent)
        self.video_path = video_path
        self.max_duration = max_duration  # Maximum duration in seconds
        self.start_time = 0
        self.end_time = max_duration
        self.video_duration = 0
        self.is_playing = False
        
        self.setWindowTitle("Trim Video")
        self.setMinimumSize(800, 600)
        
        self.init_ui()
        self.load_video()
    
    def init_ui(self):
        """Initialize the user interface."""
        layout = QVBoxLayout(self)
        
        # Video preview
        self.video_widget = QVideoWidget()
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)
        
        # Time labels
        self.time_layout = QHBoxLayout()
        self.current_time_label = QLabel("00:00")
        self.duration_label = QLabel("00:00")
        self.time_layout.addWidget(self.current_time_label)
        self.time_layout.addStretch()
        self.time_layout.addWidget(self.duration_label)
        
        # Position slider
        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.sliderMoved.connect(self.set_position)
        
        # Trim slider
        self.trim_slider = QSlider(Qt.Orientation.Horizontal)
        self.trim_slider.setRange(0, 1000)  # Will be updated with actual duration
        self.trim_slider.valueChanged.connect(self.trim_position_changed)
        
        # Controls layout
        controls_layout = QHBoxLayout()
        
        # Play/Pause button
        self.play_button = QPushButton()
        self.play_button.setIcon(self.style().standardIcon(
            getattr(QStyle.StandardPixmap, 'SP_MediaPlay')
        ))
        self.play_button.clicked.connect(self.toggle_playback)
        
        # Trim controls
        trim_controls = QHBoxLayout()
        self.trim_start_label = QLabel("Start: 00:00")
        self.trim_end_label = QLabel(f"End: {self.format_time(self.max_duration)}")
        
        trim_controls.addWidget(QLabel("Trim Range:"))
        trim_controls.addWidget(self.trim_start_label)
        trim_controls.addStretch()
        trim_controls.addWidget(self.trim_end_label)
        
        # Button box
        button_box = QHBoxLayout()
        self.ok_button = QPushButton("OK")
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.reject)
        
        button_box.addStretch()
        button_box.addWidget(self.ok_button)
        button_box.addWidget(self.cancel_button)
        
        # Add widgets to main layout
        layout.addWidget(self.video_widget)
        layout.addLayout(self.time_layout)
        layout.addWidget(self.position_slider)
        layout.addWidget(QLabel(f"Select {self.max_duration}-second segment:"))
        layout.addWidget(self.trim_slider)
        layout.addLayout(trim_controls)
        layout.addLayout(controls_layout)
        layout.addLayout(button_box)
        
        # Timer for updating the position slider
        self.timer = QTimer(self)
        self.timer.setInterval(100)  # Update every 100ms
        self.timer.timeout.connect(self.update_position)
    
    def load_video(self):
        """Load the video file."""
        if not os.path.exists(self.video_path):
            QMessageBox.critical(self, "Error", "Video file not found!")
            self.reject()
            return
            
        self.media_player.setSource(QUrl.fromLocalFile(self.video_path))
        
        # Connect signals
        self.media_player.playbackStateChanged.connect(self.media_state_changed)
        self.media_player.positionChanged.connect(self.position_changed)
        self.media_player.durationChanged.connect(self.duration_changed)
        
        # Start with video paused
        self.media_player.pause()
    
    def media_state_changed(self, state):
        """Handle media player state changes."""
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.play_button.setIcon(
                self.style().standardIcon(
                    getattr(QStyle.StandardPixmap, 'SP_MediaPause')
                )
            )
            self.timer.start()
        else:
            self.play_button.setIcon(
                self.style().standardIcon(
                    getattr(QStyle.StandardPixmap, 'SP_MediaPlay')
                )
            )
            self.timer.stop()
    
    def position_changed(self, position):
        """Update position slider and time label."""
        if not self.position_slider.isSliderDown():
            self.position_slider.setValue(position)
        self.update_duration_info(position, self.media_player.duration())
    
    def duration_changed(self, duration):
        """Update duration information when media duration changes."""
        if duration > 0:
            self.position_slider.setRange(0, duration)
            self.video_duration = duration
            
            # Update trim slider range (allowing for max_duration at the end)
            max_pos = max(0, duration - (self.max_duration * 1000))
            self.trim_slider.setRange(0, max_pos)
            self.trim_slider.setValue(0)
            
            # Update end time label
            self.update_trim_labels(0)
    
    def update_duration_info(self, current_info, duration):
        """Update the time labels."""
        current_time = current_info // 1000
        total_time = duration // 1000
        
        self.current_time_label.setText(self.format_time(current_time))
        self.duration_label.setText(self.format_time(total_time))
    
    def update_position(self):
        """Update the position slider."""
        self.position_slider.setValue(self.media_player.position())
    
    def set_position(self, position):
        """Set the media player position."""
        self.media_player.setPosition(position)
    
    def update_trim_labels(self, position):
        """Update the trim range labels."""
        start_sec = position // 1000
        end_sec = min(start_sec + self.max_duration, self.video_duration // 1000)
        
        self.trim_start_label.setText(f"Start: {self.format_time(start_sec)}")
        self.trim_end_label.setText(f"End: {self.format_time(end_sec)}")
    
    def format_time(self, seconds):
        """Format seconds to MM:SS."""
        minutes = int(seconds // 60)
        seconds = int(seconds % 60)
        return f"{minutes:02d}:{seconds:02d}"
    
    def toggle_playback(self):
        """Toggle play/pause of the media player."""
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player.pause()
        else:
            # If we're at the end, go back to start
            if self.media_player.position() >= self.end_time * 1000:
                self.media_player.setPosition(self.start_time * 1000)
            self.media_player.play()
    
    def trim_position_changed(self, position):
        """Handle changes to the trim slider position."""
        self.start_time = position / 1000.0  # Convert to seconds
        self.end_time = min((position + (self.max_duration * 1000)) / 1000.0, 
                           self.video_duration / 1000.0)
        self.update_trim_labels(position)
        
        # If playing, adjust position if needed
        if self.media_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            current_pos = self.media_player.position() / 1000.0
            if current_pos < self.start_time or current_pos > self.end_time:
                self.media_player.setPosition(int(self.start_time * 1000))
    
    def get_trim_times(self) -> tuple[float, float]:
        """
        Get the start and end times of the trimmed section.
        
        Returns:
            tuple: (start_time, end_time) in seconds
        """
        return self.start_time, self.end_time
    
    def keyPressEvent(self, event):
        """Handle key press events."""
        if event.key() == Qt.Key.Key_Space:
            self.toggle_playback()
        else:
            super().keyPressEvent(event)
