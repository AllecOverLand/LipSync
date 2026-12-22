import sys
import queue
import threading
import traceback
import os
import time
import tempfile
import shutil
import subprocess
import logging
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any
from PyQt6.QtCore import pyqtSlot, QMetaObject, Qt, Q_ARG

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('LipSyncApp')

print(f"Python executable: {sys.executable}")
print(f"Python path: {sys.path}")

try:
    from PyQt6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QSlider, QFileDialog, QTextEdit, QComboBox,
        QMessageBox, QProgressDialog, QProgressBar, QSizePolicy, QSplitter, QFrame, QDialog
    )
    from PyQt6.QtCore import Qt, QUrl, QThread, pyqtSignal, QTimer, QSize
    from PyQt6.QtGui import QPixmap, QImage, QIcon, QKeyEvent
    from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
    from PyQt6.QtMultimediaWidgets import QVideoWidget
    print("PyQt6 imported successfully")
except ImportError as e:
    print(f"PyQt6 import error: {e}")
    raise

# Import local modules
try:
    # Import our custom modules
    from modules.chatterbox_generator import ChatterboxGenerator
    from modules.video_trimmer import VideoTrimmer, VideoTrimmerDialog
    from modules.box_selection import BoxSelectionDialog
    print("Local modules imported successfully")
except ImportError as e:
    print(f"Local modules import error: {e}")
    raise

import os
import time
import tempfile
import shutil
from pathlib import Path
from typing import Optional, Tuple, List, Dict, Any

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QSlider, QFileDialog, QTextEdit, QComboBox,
    QMessageBox, QProgressDialog, QProgressBar, QSizePolicy, QSplitter, QFrame, QDialog
)
from PyQt6.QtCore import Qt, QUrl, QThread, pyqtSignal, QTimer, QSize
from PyQt6.QtGui import QPixmap, QImage, QIcon, QKeyEvent
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from PyQt6.QtMultimediaWidgets import QVideoWidget

# Import local modules
from modules.wav2lip_wrapper import Wav2LipWrapper
from modules.audio_processor import AudioProcessor
from modules.video_processor import VideoProcessor
from modules.trim_dialog import TrimDialog
from modules.video_utils import trim_video, get_video_duration
from modules.voice_generator import VoiceGenerator

class VoiceGenerationThread(QThread):
    """Thread for generating voice using ChatterboxGenerator."""
    finished = pyqtSignal(bool, str)
    progress_updated = pyqtSignal(int, str)
    
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.generator = ChatterboxGenerator()
        
    def run(self):
        try:
            # Emit progress update
            self.progress_updated.emit(10, "Initializing voice generation...")
            
            # Get parameters from config
            text = self.config['text']
            speaker_wav = self.config['speaker_wav']
            output_path = self.config['output_path']
            exaggeration = float(self.config.get('exaggeration', 1.0))
            cfg_weight = float(self.config.get('cfg_weight', 7.5))
            
            # Emit progress update
            self.progress_updated.emit(20, "Starting Chatterbox voice generation...")
            
            # Generate voice using ChatterboxGenerator
            success = self.generator.generate_voice(
                text=text,
                speaker_wav=speaker_wav,
                output_path=output_path,
                exaggeration=exaggeration,
                cfg_weight=cfg_weight
            )
            
            # Emit final progress
            self.progress_updated.emit(100, "Voice generation complete!")
            
            # Emit result
            self.finished.emit(
                success and os.path.exists(output_path), 
                output_path if (success and os.path.exists(output_path)) else "Voice generation failed"
            )
            
        except Exception as e:
            logger.error(f"Error in voice generation thread: {str(e)}")
            self.progress_updated.emit(0, f"Error: {str(e)}")
            self.finished.emit(False, str(e))


class LipSyncThread(QThread):
    """Thread for generating lip sync video using Wav2Lip with asynchronous output reading."""
    finished = pyqtSignal(bool, str)
    progress_updated = pyqtSignal(int, str)
    _is_running = False # Class attribute for running state

    def __init__(self, command_args: list, wav2lip_path: str, output_file_path: str, parent=None):
        super().__init__(parent)
        self.command_args = command_args
        self.wav2lip_path = wav2lip_path
        self.output_file_path = output_file_path # Store the expected output file path
        self.process = None
        self._is_running = False
        self.stdout_queue = queue.Queue()
        self.stderr_queue = queue.Queue()

    def _enqueue_output(self, stream, queue_obj, stream_name):
        try:
            for line in iter(stream.readline, ''):
                if not self._is_running:
                    break
                queue_obj.put(line)
        except ValueError:
            pass # Stream might be closed
        finally:
            if hasattr(stream, 'close') and callable(stream.close):
                 try:
                     stream.close()
                 except Exception as e:
                     logging.debug(f"Error closing stream in _enqueue_output for {stream_name}: {e}")
        
    def run(self):
        self._is_running = True
        process_to_assign = None  # Temporary variable for Popen
        stdout_thread = None
        stderr_thread = None
        collected_stderr = []

        try:
            self.progress_updated.emit(10, "Initializing Wav2Lip...")

            if not os.path.exists(self.wav2lip_path) or not os.path.isdir(self.wav2lip_path):
                error_msg = f"Wav2Lip directory not found at: {self.wav2lip_path}"
                self.progress_updated.emit(0, error_msg)
                self.finished.emit(False, error_msg)
                return

            self.progress_updated.emit(20, "Running Wav2Lip...")
            cmd = self.command_args
            logger.info(f"Running Wav2Lip: {' '.join(cmd)}")
            self.progress_updated.emit(30, "Processing video with Wav2Lip...")

            process_to_assign = subprocess.Popen(
                cmd,
                cwd=self.wav2lip_path,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            self.process = process_to_assign # Assign to self.process for stop() method
            
            indeterminate_progress_value = 50

            stdout_thread = threading.Thread(target=self._enqueue_output, args=(self.process.stdout, self.stdout_queue, "STDOUT"))
            stderr_thread = threading.Thread(target=self._enqueue_output, args=(self.process.stderr, self.stderr_queue, "STDERR"))
            stdout_thread.daemon = True
            stderr_thread.daemon = True
            stdout_thread.start()
            stderr_thread.start()

            while self._is_running and self.process.poll() is None:
                try:
                    stdout_line = self.stdout_queue.get_nowait()
                    self.progress_updated.emit(indeterminate_progress_value, f"Wav2Lip: {stdout_line.strip()}")
                    logging.info(f"Wav2Lip STDOUT: {stdout_line.strip()}")
                except queue.Empty:
                    pass

                try:
                    stderr_line = self.stderr_queue.get_nowait()
                    collected_stderr.append(stderr_line.strip())
                    self.progress_updated.emit(indeterminate_progress_value, f"Wav2Lip Status: {stderr_line.strip()}")
                    logging.warning(f"Wav2Lip STDERR: {stderr_line.strip()}")
                except queue.Empty:
                    pass
                
                if not stdout_thread.is_alive() and not stderr_thread.is_alive() and self.stdout_queue.empty() and self.stderr_queue.empty() and self.process.poll() is not None:
                    break
                QThread.msleep(50)

            # After loop: process has either finished or self._is_running became False (stop called)
            if stdout_thread and stdout_thread.is_alive():
                stdout_thread.join(timeout=2)
            if stderr_thread and stderr_thread.is_alive():
                stderr_thread.join(timeout=2)

            while not self.stdout_queue.empty():
                try:
                    logging.info(f"Wav2Lip STDOUT (final drain): {self.stdout_queue.get_nowait().strip()}")
                except queue.Empty:
                    break
            while not self.stderr_queue.empty():
                try:
                    collected_stderr.append(self.stderr_queue.get_nowait().strip())
                    logging.warning(f"Wav2Lip STDERR (final drain): {collected_stderr[-1]}")
                except queue.Empty:
                    break

            return_code = self.process.wait()
            logging.info(f"Wav2Lip process finished with return code: {return_code}")

            if not self._is_running and self.process.poll() is not None:
                logging.info("Lip sync process was stopped by user.")
                # self.progress_updated.emit(0, "Lip sync process stopped.") # stop() method handles this
                # self.finished.emit(False, "Lip sync process stopped by user.") # stop() method handles this
            elif return_code == 0 and os.path.exists(self.output_file_path):
                self.progress_updated.emit(100, "Lip sync processing complete!")
                self.finished.emit(True, self.output_file_path)
                logging.info(f"Lip sync successful. Output: {self.output_file_path}")
            else: # Covers non-zero return_code or missing output file after process completion
                error_detail = f"Process exited with code {return_code}."
                if not os.path.exists(self.output_file_path):
                    error_detail += f" Output file was NOT found at '{self.output_file_path}'."
                else:
                    # This case means return_code != 0 but the output file *might* exist (e.g. partial/corrupt)
                    error_detail += f" Output file found at '{self.output_file_path}' despite error code."
                
                if collected_stderr:
                    error_detail += "\nRecent Stderr:\n" + "\n".join(collected_stderr[-5:]) # Append last 5 lines of stderr
                
                logging.error(f"Lip sync failed. {error_detail}")
                self.progress_updated.emit(0, f"Lip sync failed: {error_detail.splitlines()[0]}") # Show first line of error in UI
                self.finished.emit(False, f"Lip sync failed. Full details: {error_detail}")

        except Exception as e:
            error_msg = f"An error occurred in LipSyncThread: {e}\n{traceback.format_exc()}"
            self.progress_updated.emit(0, error_msg)
            logging.error(error_msg)
            self.finished.emit(False, error_msg)
        finally:
            self._is_running = False
            if self.process and self.process.poll() is None:
                logging.info("Terminating Wav2Lip process in finally block...")
                self.process.terminate()
                try:
                    self.process.wait(timeout=5) # Wait for graceful termination
                except subprocess.TimeoutExpired:
                    logging.warning("Wav2Lip process did not terminate gracefully, killing it.")
                    self.process.kill() # Force kill if terminate doesn't work
                    self.process.wait() # Ensure it's killed
            self.process = None # Clear self.process
            # Ensure reader threads are signaled to stop and joined if they were started
            # Check if threads were defined (i.e., process started)
            if 'stdout_thread' in locals() and stdout_thread.is_alive():
                stdout_thread.join(timeout=0.5)
            if 'stderr_thread' in locals() and stderr_thread.is_alive():
                stderr_thread.join(timeout=0.5)
            logging.info("LipSyncThread run method finished.")

    def stop(self):
        logging.info("LipSyncThread stop called.")
        self._is_running = False
        if self.process and self.process.poll() is None:
            logging.info("Attempting to terminate Wav2Lip process...")
            self.process.terminate() # Send SIGTERM
            try:
                self.process.wait(timeout=2) # Wait for 2 seconds
                logging.info("Wav2Lip process terminated.")
            except subprocess.TimeoutExpired:
                logging.warning("Wav2Lip process did not terminate in time, killing it.")
                self.process.kill() # Send SIGKILL
                self.process.wait() # Ensure it's killed
                logging.info("Wav2Lip process killed.")
        else:
            logging.info("Wav2Lip process was not running or already terminated when stop was called.")
        self.progress_updated.emit(0, "Lip sync process stopping...")

class LipSyncApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("LipSyncIt - AI Lip Sync Tool")
        self.setMinimumSize(1000, 700)
        
        # Set up paths
        self.base_dir = Path(os.path.dirname(os.path.abspath(__file__)))
        self.chatterbox_env_dir = self.base_dir / "chatterbox-env"
        self.wav2lip_path = self.base_dir / "Wav2Lip"
        self.samples_dir = self.base_dir / "samples"
        self.output_dir = self.base_dir / "output"
        self.temp_dir = self.base_dir / "temp"
        
        # Create necessary directories
        os.makedirs(self.samples_dir, exist_ok=True)
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.temp_dir, exist_ok=True)
        
        # Initialize variables
        self.video_path = None
        self.original_video_path = None
        self.voice_sample = None
        self.voice_generation_thread = None
        self.lip_sync_thread = None
        self.trimmed_video_chunk = None
        self.generated_voice_path = None
        self.output_video_path = None
        self.video_duration = 0
        self.chunk_duration = 30.0  # Default chunk duration in seconds
        self.selected_chunk_start = 0
        self.selected_chunk_end = 30.0
        self.face_box = None  # Coordinates for face box [y1, y2, x1, x2]
        
        # Setup UI
        self.setup_ui()
        
        # Setup media players
        self.setup_media_players()
        
        # Initialize voice generator
        self.voice_generator = ChatterboxGenerator()
        
        # Load available voice samples
        self.load_voice_samples(initial_load=True)
        
        # Update UI state
        self.update_ui_state()
        
        # Check model availability
        self.check_model_availability()
    
    def check_model_availability(self):
        """Check if required Wav2Lip model is available."""
        checkpoint_path = self.wav2lip_path / 'checkpoints' / 'wav2lip_gan.pth'
        if not checkpoint_path.exists():
            QMessageBox.critical(
                self,
                "Model Missing",
                "Wav2Lip model checkpoint not found.\n\n"
                "Please download 'wav2lip_gan.pth' from:\n"
                "https://drive.google.com/uc?id=1tBGBiVf1W5BX6abfcwsbW5hr--Igy2L_\n\n"
                "and place it in: Wav2Lip\\checkpoints\\"
            )
            self.model_status_label.setText("<span style='color:red;'>Model missing! Click for instructions</span>")
            self.model_status_label.setToolTip("Click to view download instructions")
        else:
            self.model_status_label.setText("<span style='color:green;'>Model loaded</span>")
    
    def setup_ui(self):
        """Set up the user interface components."""
        # Main widget and layout
        self.main_widget = QWidget()
        self.setCentralWidget(self.main_widget)
        self.layout = QVBoxLayout(self.main_widget)
        
        # Create model status label
        self.model_status_label = QLabel("Checking model...")
        self.model_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.model_status_label.mousePressEvent = self.show_model_instructions
        
        # Create a splitter for resizable panels
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # Left side for controls
        left_widget = QWidget()
        self.left_layout = QVBoxLayout(left_widget)
        
        # Right side for video preview
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        # Add widgets to splitter
        self.splitter.addWidget(left_widget)
        self.splitter.addWidget(right_widget)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 2)
        
        # Add components to the main layout
        self.layout.addWidget(self.model_status_label)
        self.layout.addWidget(self.splitter)
        
        # Add components to the left layout
        
        # Text input
        self.left_layout.addWidget(QLabel("Text input:"))
        self.text_input = QTextEdit()
        self.left_layout.addWidget(self.text_input)
        
        # Voice selection
        self.left_layout.addWidget(QLabel("Voice sample:"))
        voice_layout = QHBoxLayout()
        self.voice_combo = QComboBox()
        self.voice_combo.currentIndexChanged.connect(self.on_voice_changed)
        voice_layout.addWidget(self.voice_combo)
        
        # Refresh button for voice samples
        self.refresh_voices_btn = QPushButton("Refresh")
        self.refresh_voices_btn.clicked.connect(lambda: self.load_voice_samples(False))
        voice_layout.addWidget(self.refresh_voices_btn)
        self.left_layout.addLayout(voice_layout)

        # Voice duration label
        self.voice_duration_label = QLabel("Voice Duration: N/A")
        self.left_layout.addWidget(self.voice_duration_label)
        
        # Set up the rest of the UI components
        self.setup_parameters()
        self.setup_video_controls()
        self.setup_buttons()
        
        # Status bar
        self.statusBar().showMessage("Ready")
    
    def setup_parameters(self):
        """Set up parameter sliders and controls."""
        # Create sliders for Chatterbox parameters
        self.exaggeration_slider = self.create_slider("Exaggeration:", 0.0, 2.0, 0.7)
        exaggeration_layout = self.get_slider_layout(
            self.exaggeration_slider, "Exaggeration:", 0.0, 2.0, 0.7)
        self.left_layout.addLayout(exaggeration_layout)
        
        # CFG weight slider
        self.cfg_slider = self.create_slider("CFG Weight:", 0.0, 20.0, 0.7)
        cfg_layout = self.get_slider_layout(
            self.cfg_slider, "CFG Weight:", 0.0, 20.0, 0.7)
        self.left_layout.addLayout(cfg_layout)
    
    def setup_video_controls(self):
        """Set up video loading and chunk selection controls."""
        # Load video button
        self.load_video_btn = QPushButton("Load Video")
        self.load_video_btn.clicked.connect(self.load_video)
        self.left_layout.addWidget(self.load_video_btn)
        
        # Video info
        self.video_info_label = QLabel("No video loaded")
        self.left_layout.addWidget(self.video_info_label)
        
        # Video duration
        self.video_duration_label = QLabel("Duration: --:--")
        self.left_layout.addWidget(self.video_duration_label)
        
        # Chunk slider
        chunk_slider_layout = QVBoxLayout()
        chunk_slider_layout.addWidget(QLabel("Select Video Chunk:"))
        
        # Slider for chunk selection
        self.chunk_slider = QSlider(Qt.Orientation.Horizontal)
        self.chunk_slider.setEnabled(False)  # Initially disabled until video is loaded
        self.chunk_slider.valueChanged.connect(self.update_chunk_selection)
        chunk_slider_layout.addWidget(self.chunk_slider)
        
        # Labels for chunk start and end times
        times_layout = QHBoxLayout()
        self.chunk_start_label = QLabel("Start: 0:00")
        self.chunk_end_label = QLabel("End: 0:30")
        times_layout.addWidget(self.chunk_start_label)
        times_layout.addStretch()
        times_layout.addWidget(self.chunk_end_label)
        chunk_slider_layout.addLayout(times_layout)
        
        # Add chunk selection layout
        self.left_layout.addLayout(chunk_slider_layout)
        
        # Button to select the current chunk
        self.select_chunk_btn = QPushButton("Preview & Select Chunk")
        self.select_chunk_btn.clicked.connect(self.preview_and_select_chunk)
        self.select_chunk_btn.setEnabled(False)  # Initially disabled
        self.left_layout.addWidget(self.select_chunk_btn)
    
    def setup_buttons(self):
        """Set up action buttons for voice generation and lip-sync."""
        # Voice generation button
        self.generate_voice_btn = QPushButton("Generate Voice")
        self.generate_voice_btn.clicked.connect(self.generate_voice)
        self.left_layout.addWidget(self.generate_voice_btn)
        
        # Preview voice button (initially disabled)
        self.preview_voice_btn = QPushButton("Preview Generated Voice")
        self.preview_voice_btn.clicked.connect(self.preview_generated_voice)
        self.preview_voice_btn.setEnabled(False)
        self.left_layout.addWidget(self.preview_voice_btn)
        
        # Lip sync generation button (initially disabled)
        self.generate_lip_sync_btn = QPushButton("Generate Lip-Sync Video")
        self.generate_lip_sync_btn.clicked.connect(self.generate_lip_sync)
        self.generate_lip_sync_btn.setEnabled(False)
        self.left_layout.addWidget(self.generate_lip_sync_btn)
        
        # Status label for generation process
        self.status_label = QLabel("Ready")
        self.left_layout.addWidget(self.status_label)
        
        # Progress bar (initially hidden)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False) 
        self.left_layout.addWidget(self.progress_bar)
        self.left_layout.addStretch()
    
    def setup_media_players(self):
        """Initialize the media players for video playback."""
        # Create a splitter for the right panel to hold both video players
        self.video_splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.widget(1).layout().addWidget(self.video_splitter)
        
        # Original video player
        original_video_container = QWidget()
        original_video_layout = QVBoxLayout(original_video_container)
        original_video_layout.addWidget(QLabel("Original Video:"))
        
        # Video player widget
        self.original_video_widget = QVideoWidget()
        self.original_video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        original_video_layout.addWidget(self.original_video_widget)
        
        # Playback controls
        original_controls = QHBoxLayout()
        self.play_original_btn = QPushButton("Play/Pause")
        self.play_original_btn.clicked.connect(self.toggle_original_playback)
        original_controls.addWidget(self.play_original_btn)
        original_video_layout.addLayout(original_controls)
        
        # Set up the media player
        self.media_player_original = QMediaPlayer()
        self.original_audio = QAudioOutput()
        self.media_player_original.setAudioOutput(self.original_audio)
        self.media_player_original.setVideoOutput(self.original_video_widget)
        
        # Add to splitter
        self.video_splitter.addWidget(original_video_container)
        
        # Processed video player
        processed_video_container = QWidget()
        processed_video_layout = QVBoxLayout(processed_video_container)
        processed_video_layout.addWidget(QLabel("Processed Video:"))
        
        # Video player widget
        self.processed_video_widget = QVideoWidget()
        self.processed_video_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        processed_video_layout.addWidget(self.processed_video_widget)
        
        # Playback controls
        processed_controls = QHBoxLayout()
        self.play_processed_btn = QPushButton("Play/Pause")
        self.play_processed_btn.clicked.connect(self.toggle_processed_playback)
        processed_controls.addWidget(self.play_processed_btn)
        processed_video_layout.addLayout(processed_controls)
        
        # Set up the media player
        self.media_player_processed = QMediaPlayer()
        self.processed_audio = QAudioOutput()
        self.media_player_processed.setAudioOutput(self.processed_audio)
        self.media_player_processed.setVideoOutput(self.processed_video_widget)
        
        # Add to splitter
        self.video_splitter.addWidget(processed_video_container)

        # Voice player for previewing generated audio
        self.voice_player = QMediaPlayer()
        self.voice_audio_output = QAudioOutput() # Needs to be stored as an attribute to prevent garbage collection
        self.voice_player.setAudioOutput(self.voice_audio_output)
    
    def create_slider(self, label: str, min_val: float, max_val: float, default: float):
        """Create a slider with the given properties."""
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(int(min_val * 100))
        slider.setMaximum(int(max_val * 100))
        slider.setValue(int(default * 100))
        slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        slider.setTickInterval(int((max_val - min_val) * 10))
        return slider
    
    def get_slider_layout(self, slider, label: str, min_val: float, max_val: float, default: float):
        """Get a layout with a labeled slider and value display."""
        layout = QHBoxLayout()
        
        # Label
        layout.addWidget(QLabel(label))
        
        # Slider
        layout.addWidget(slider)
        
        # Value display
        value_label = QLabel(f"{default:.2f}")
        layout.addWidget(value_label)
        
        # Connect value change
        slider.valueChanged.connect(lambda v: value_label.setText(f"{v/100:.2f}"))
        
        return layout
    
    def load_voice_samples(self, initial_load=False):
        """Load available voice samples.
        
        Args:
            initial_load: If True, this is the initial load and we should skip updating durations
        """
        self.voice_combo.clear()
        
        # Check if samples directory exists
        if not os.path.exists(self.samples_dir):
            os.makedirs(self.samples_dir, exist_ok=True)
            self.voice_combo.addItem("No voice samples found")
            return
        
        # Get all WAV files in the samples directory
        wav_files = [f for f in os.listdir(self.samples_dir) if f.lower().endswith(".wav")]
        
        if not wav_files:
            self.voice_combo.addItem("No voice samples found")
            return
        
        # Add samples to combo box
        for wav_file in wav_files:
            self.voice_combo.addItem(wav_file, str(self.samples_dir / wav_file))
        
        # Set first sample as default
        if self.voice_combo.count() > 0:
            self.voice_sample = self.voice_combo.itemData(0)
        
        # Update UI state
        if not initial_load:
            self.update_ui_state()
    
    def format_duration(self, seconds: float):
        """Format duration in seconds to a human-readable string."""
        minutes, seconds = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        else:
            return f"{minutes}:{seconds:02d}"
    
    def _format_time(self, seconds):
        """Format time in seconds to MM:SS format."""
        minutes = int(seconds // 60)
        seconds_remainder = int(seconds % 60)
        return f"{minutes}:{seconds_remainder:02d}"
    
    def _seconds_to_ffmpeg_time(self, seconds):
        """Convert seconds to ffmpeg time format (HH:MM:SS.mmm)."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds_remainder = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds_remainder:06.3f}"
        
    def load_video(self):
        """Open a file dialog to select a video file and initialize chunking."""
        file_dialog = QFileDialog()
        file_path, _ = file_dialog.getOpenFileName(
            self, "Select Video File", "", "Video Files (*.mp4 *.avi *.mkv *.mov);;All Files (*)"
        )
        
        if not file_path:
            return  # User cancelled
        
        try:
            # Store original path
            self.original_video_path = file_path
            self.video_path = file_path
            
            # Update UI with video info
            file_name = os.path.basename(file_path)
            self.video_info_label.setText(f"Loaded: {file_name}")
            
            # Get video duration
            import subprocess
            result = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1", file_path
                ],
                capture_output=True,
                text=True
            )
            
            if result.returncode == 0:
                self.video_duration = float(result.stdout.strip())
                self.video_duration_label.setText(f"Duration: {self.format_duration(self.video_duration)}")
                
                # Configure chunk slider
                self.chunk_slider.setMinimum(0)
                max_val = max(0, int((self.video_duration - self.chunk_duration) * 10))
                self.chunk_slider.setMaximum(max_val)
                self.chunk_slider.setValue(0)
                self.chunk_slider.setEnabled(True)
                
                # Enable chunk selection
                self.select_chunk_btn.setEnabled(True)
                
                # Update chunk selection
                self.update_chunk_selection(0)
                
                # Load the video into the player
                self.media_player_original.setSource(QUrl.fromLocalFile(file_path))
            else:
                QMessageBox.warning(self, "Error", f"Could not determine video duration: {result.stderr}")
        
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error loading video: {str(e)}")
            logger.error(f"Error loading video: {str(e)}")
        
        # Update UI state
        self.update_ui_state()
    
    def update_ui_state(self):
        """Update UI state based on selected items."""
        # Enable/disable voice generation button
        has_text = bool(self.text_input.toPlainText().strip())
        has_voice_sample = self.voice_sample is not None
        self.generate_voice_btn.setEnabled(has_text and has_voice_sample)
        
        # Enable/disable lip-sync generation button
        has_generated_voice = self.generated_voice_path is not None and os.path.exists(self.generated_voice_path)
        has_video_chunk = self.trimmed_video_chunk is not None and os.path.exists(self.trimmed_video_chunk)
        self.generate_lip_sync_btn.setEnabled(has_generated_voice and has_video_chunk)
        
        # Enable/disable preview voice button
        if hasattr(self, 'preview_voice_btn'): # Check if exists before enabling
            self.preview_voice_btn.setEnabled(has_generated_voice)
        
        # Video info, duration, chunk slider, and select_chunk_btn are created in setup_video_controls
        # generate_voice_btn, preview_voice_btn, generate_lip_sync_btn are created in setup_buttons
        # status_label and progress_bar are now also created in setup_buttons

        # Ensure progress bar visibility is set correctly
        if hasattr(self, 'progress_bar'): # Check if exists
             self.progress_bar.setVisible(self.progress_bar.value() > 0 and self.progress_bar.value() < 100) # Show only if active

        # Add stretch to push everything up in the left_layout (if not already there)
        # This should ideally be part of the initial layout setup in setup_ui if it's a permanent feature.
        # For now, we'll assume it's correctly placed or handle it if it causes issues.
        # self.left_layout.addStretch() # Re-adding stretch here might duplicate it if already added in setup_ui
        
        # Right panel (video preview)
        self.right_panel = QWidget()
        self.right_layout = QVBoxLayout(self.right_panel)
        
        # Original video
        self.original_video_label = QLabel("Original Video")
        self.original_video = QVideoWidget()
        self.original_video.setMinimumSize(400, 300)
        self.right_layout.addWidget(self.original_video_label)
        self.right_layout.addWidget(self.original_video)
        
        # Video controls
        original_controls = QHBoxLayout()
        self.play_original_btn = QPushButton("Play")
        self.play_original_btn.clicked.connect(self.toggle_original_playback)
        original_controls.addWidget(self.play_original_btn)
        self.right_layout.addLayout(original_controls)
        
        # Processed video
        self.processed_video_label = QLabel("Processed Video")
        self.processed_video_label.setVisible(False)
        self.processed_video = QVideoWidget()
        self.processed_video.setMinimumSize(400, 300)
        self.processed_video.setVisible(False)
        self.right_layout.addWidget(self.processed_video_label)
        self.right_layout.addWidget(self.processed_video)
        
        # Processed video controls
        processed_controls = QHBoxLayout()
        self.play_processed_btn = QPushButton("Play")
        self.play_processed_btn.clicked.connect(self.toggle_processed_playback)
        self.play_processed_btn.setVisible(False)
        processed_controls.addWidget(self.play_processed_btn)
        self.right_layout.addLayout(processed_controls)
        
        # Add panels to splitter
        self.splitter.addWidget(self.left_panel)
        self.splitter.addWidget(self.right_panel)
        
        # Set splitter sizes
        self.splitter.setSizes([400, 600])
        
        # Add splitter to main layout
        self.layout.addWidget(self.splitter)
        
        # Set up voice player
        self.voice_player = QMediaPlayer()
        self.voice_audio_output = QAudioOutput()
        self.voice_player.setAudioOutput(self.voice_audio_output)
        
        # Status bar
        self.statusBar().showMessage("Ready")
    
    def init_media_players(self):
        """Initialize the media players."""
        # Original video player
        self.media_player_original = QMediaPlayer()
        self.audio_output_original = QAudioOutput()
        self.media_player_original.setAudioOutput(self.audio_output_original)
        self.media_player_original.setVideoOutput(self.original_video)
        
        # Processed video player
        self.media_player_processed = QMediaPlayer()
        self.audio_output_processed = QAudioOutput()
        self.media_player_processed.setAudioOutput(self.audio_output_processed)
        self.media_player_processed.setVideoOutput(self.processed_video)
    
    def create_slider(self, label: str, min_val: float, max_val: float, default: float) -> QSlider:
        """Create a slider."""
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(int(min_val * 10))
        slider.setMaximum(int(max_val * 10))
        slider.setValue(int(default * 10))
        return slider
        
    def get_slider_layout(self, slider, label: str, min_val: float, max_val: float, default: float) -> QHBoxLayout:
        """Get a layout with a labeled slider and value display."""
        layout = QHBoxLayout()
        layout.addWidget(QLabel(label))
        
        # Value label to display current value
        value_label = QLabel(f"{default:.1f}")
        
        # Connect slider to value label
        slider.valueChanged.connect(lambda v: value_label.setText(f"{v/10:.1f}"))
        
        # Add to layout
        layout.addWidget(slider)
        layout.addWidget(value_label)
        
        return layout
    
    def load_voice_samples(self, initial_load=False):
        """Load available voice samples.
        
        Args:
            initial_load: If True, this is the initial load and we should skip updating durations
        """
        self.voice_combo.blockSignals(True)  # Prevent triggering updates while loading
        self.voice_combo.clear()
        samples_dir = Path("samples")
        samples_dir.mkdir(exist_ok=True)
        
        # Add default option
        self.voice_combo.addItem("Select a voice sample...", None)
        
        # Add WAV files from samples directory
        for file in samples_dir.glob("*.wav"):
            self.voice_combo.addItem(file.stem, str(file.absolute()))
        
        self.voice_combo.blockSignals(False)
        
        # Only update duration info if not the initial load
        if not initial_load:
            self.update_duration_info()
        
    def format_duration(self, seconds: float) -> str:
        """Format duration in seconds to a human-readable string."""
        if seconds is None:
            return "N/A"
        minutes, seconds = divmod(int(seconds), 60)
        hours, minutes = divmod(minutes, 60)
        
        if hours > 0:
            return f"{hours}h {minutes:02d}m {seconds:02d}s"
        return f"{minutes:02d}m {seconds:02d}s"
        
    def load_video(self):
        """Open a file dialog to select a video file and initialize chunking."""
        file_name, _ = QFileDialog.getOpenFileName(
            self, "Select Video File", "", "Video Files (*.mp4 *.avi *.mov)")
            
        if not file_name:
            return
        
        self.original_video_path = file_name
        
        try:
            # Get video duration using VideoTrimmer utility
            video_duration = VideoTrimmer.get_video_duration(file_name)
            if video_duration <= 0:
                QMessageBox.critical(self, "Error", "Could not determine video duration or video is empty.")
                return
                
            self.video_duration = video_duration
            
            # Update UI with video information
            self.video_info_label.setText(f"{Path(file_name).name}")
            self.video_duration_label.setText(f"Duration: {self._format_time(video_duration)}")
            
            # Configure chunk slider
            self.chunk_duration = min(30.0, video_duration)  # Maximum 30 seconds or video duration
            max_start_time = max(0, video_duration - self.chunk_duration)
            
            # Set up the slider (0 to max_start_time * 10 for precision)
            self.chunk_slider.setMinimum(0)
            self.chunk_slider.setMaximum(int(max_start_time * 10))
            self.chunk_slider.setValue(0)  # Start at beginning
            self.chunk_slider.setEnabled(True)
            self.select_chunk_btn.setEnabled(True)
            
            # Update chunk labels
            self.update_chunk_selection(0)
            
            # Load the video into the player
            self.media_player_original.setSource(QUrl.fromLocalFile(file_name))
            self.media_player_original.pause()
            self.video_path = file_name  # Store original path
            
            # Enable UI for generating voice if voice is selected
            self.update_ui_state()
            
            self.statusBar().showMessage(f"Loaded video: {Path(file_name).name}")
        except Exception as e:
            logger.error(f"Error loading video: {str(e)}")
            QMessageBox.critical(self, "Error", f"Failed to load video: {str(e)}")
    
    def update_chunk_selection(self, value):
        """Update the chunk selection based on the slider value."""
        # Convert slider value to start time (seconds)
        start_time = value / 10.0  # Divide by 10 for precision (e.g., 0.1 second increments)
        
        # Calculate end time (capped by video duration)
        end_time = min(start_time + self.chunk_duration, self.video_duration)
        
        # Store selected chunk times
        self.selected_chunk_start = start_time
        self.selected_chunk_end = end_time
        
        # Update labels
        self.chunk_start_label.setText(f"Start: {self._format_time(start_time)}")
        self.chunk_end_label.setText(f"End: {self._format_time(end_time)}")
        
        # Seek to this position in the video
        self.media_player_original.setPosition(int(start_time * 1000))
    
    def preview_and_select_chunk(self):
        """Preview and select the current video chunk and face box."""
        if not self.original_video_path or not os.path.exists(self.original_video_path):
            QMessageBox.warning(self, "No Video", "Please load a video first.")
            return
        
        # Show progress dialog
        progress = QProgressDialog("Extracting video chunk...", None, 0, 0, self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setCancelButton(None)
        progress.show()
        QApplication.processEvents()
        
        try:
            # Create output directory if it doesn't exist
            output_dir = os.path.join(os.path.dirname(self.original_video_path), "temp")
            os.makedirs(output_dir, exist_ok=True)
            
            # Generate output file name
            input_filename = os.path.basename(self.original_video_path)
            base_name, ext = os.path.splitext(input_filename)
            chunk_video_path = os.path.join(output_dir, f"{base_name}_chunk{ext}")
            
            # Extract the chunk using ffmpeg
            start_str = self._seconds_to_ffmpeg_time(self.selected_chunk_start)
            duration = self.selected_chunk_end - self.selected_chunk_start
            duration_str = self._seconds_to_ffmpeg_time(duration)
            
            cmd = [
                "ffmpeg", "-y",
                "-i", self.original_video_path,
                "-ss", start_str,
                "-t", duration_str,
                "-c:v", "copy",
                "-c:a", "copy",
                chunk_video_path
            ]
            
            logger.info(f"Running ffmpeg: {' '.join(cmd)}")
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            
            # Update the video path to the chunk
            self.trimmed_video_chunk = chunk_video_path
            
            # Close progress dialog
            progress.close()
            
            # Open box selection dialog
            try:
                box_dialog = BoxSelectionDialog(chunk_video_path, parent=self)
                box_dialog.selection_completed.connect(self.on_box_selection_completed)
                result = box_dialog.exec()
                
                if result != QDialog.DialogCode.Accepted:
                    # User cancelled box selection
                    self.statusBar().showMessage("Box selection cancelled")
                    return
            except Exception as e:
                logger.error(f"Error in box selection dialog: {str(e)}")
                QMessageBox.warning(self, "Box Selection Error", 
                                  f"Could not open box selection dialog: {str(e)}\n\nContinuing without custom box selection.")
                # Reset face box if there was an error
                self.face_box = None
            
            # Load the chunk into the player
            self.media_player_original.setSource(QUrl.fromLocalFile(chunk_video_path))
            self.media_player_original.play()
            
            # Update UI
            self.video_path = chunk_video_path
            self.update_ui_state()
            self.statusBar().showMessage(f"Extracted video chunk: {self._format_time(self.selected_chunk_start)} - {self._format_time(self.selected_chunk_end)}")
            
            # Play the chunk
            self.play_original_btn.setText("Pause")
            
        except Exception as e:
            logger.error(f"Error extracting video chunk: {str(e)}")
            QMessageBox.critical(self, "Error", f"Failed to extract video chunk: {str(e)}")
            if progress.isVisible():
                progress.close()
    
    def on_box_selection_completed(self, box_coords):
        """Handle completion of face box selection."""
        self.face_box = box_coords
        logger.info(f"Face box selected: {self.face_box}")
        
        # Display a confirmation message in the status bar
        self.statusBar().showMessage(f"Face region selected: [{self.face_box[0]}, {self.face_box[1]}, {self.face_box[2]}, {self.face_box[3]}]")
    
    def toggle_original_playback(self):
        """Toggle play/pause of the original video."""
        if self.media_player_original.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player_original.pause()
            self.play_original_btn.setText("Play")
        else:
            self.media_player_original.play()
            self.play_original_btn.setText("Pause")
    
    def toggle_processed_playback(self):
        """Toggle play/pause of the processed video."""
        if self.media_player_processed.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player_processed.pause()
            self.play_processed_btn.setText("Play")
        else:
            self.media_player_processed.play()
            self.play_processed_btn.setText("Pause")
    
    def on_voice_changed(self, index):
        """Handle voice selection change."""
        self.update_duration_info()
        self.update_ui_state()
    
    def update_ui_state(self):
        """Update UI state based on selected items."""
        has_voice = self.voice_combo.currentIndex() > 0  # Not the default option
        has_video = bool(self.video_path) and os.path.exists(self.video_path)
        has_text = bool(self.text_input.toPlainText().strip())
        has_generated_voice = bool(self.generated_voice_path) and os.path.exists(self.generated_voice_path)
        
        # Enable/disable voice generation button
        self.generate_voice_btn.setEnabled(has_voice and has_text and has_video)
        
        # Enable/disable preview voice button
        self.preview_voice_btn.setEnabled(has_generated_voice)
        
        # Enable/disable lip sync generation button
        self.generate_lip_sync_btn.setEnabled(has_generated_voice and has_video)
    
    def _format_time(self, seconds):
        """Format time in seconds to MM:SS format."""
        minutes = int(seconds) // 60
        seconds_remainder = int(seconds % 60)
        return f"{minutes}:{seconds_remainder:02d}"
    
    def _seconds_to_ffmpeg_time(self, seconds):
        """Convert seconds to ffmpeg time format (HH:MM:SS.mmm)."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds_remainder = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds_remainder:06.3f}"
        
    def generate_voice(self):
        """Generate voice audio from text using Chatterbox."""
        # Get text input
        text = self.text_input.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "Missing Text", "Please enter text to generate voice")
            return
        
        # Get selected voice sample
        voice_path = self.voice_combo.currentData()
        if not voice_path or not os.path.exists(voice_path):
            QMessageBox.warning(self, "Missing Voice Sample", "Please select a voice sample")
            return
        
        # Create output directory if it doesn't exist
        output_dir = self.temp_dir
        os.makedirs(output_dir, exist_ok=True)
        
        # Generate output file path
        output_path = os.path.join(output_dir, f"generated_voice_{int(time.time())}.wav")
        
        # Get parameters from sliders
        exaggeration = self.exaggeration_slider.value() / 10.0
        cfg_weight = self.cfg_slider.value() / 10.0
        
        # Create configuration for voice generation
        config = {
            "text": text,
            "speaker_wav": voice_path,
            "output_path": output_path,
            "exaggeration": exaggeration,
            "cfg_weight": cfg_weight
        }
        
        # Disable UI during processing
        self.set_ui_enabled(False)
        
        # Start voice generation thread
        self.voice_thread = VoiceGenerationThread(config)
        self.voice_thread.progress_updated.connect(self.update_progress)
        self.voice_thread.finished.connect(self.on_voice_generation_finished)
        self.voice_thread.start()
    
    def on_voice_generation_finished(self, success: bool, output_path: str):
        """Handle completion of voice generation."""
        # Re-enable UI
        self.set_ui_enabled(True)
        
        if success and os.path.exists(output_path):
            self.generated_voice_path = output_path
            
            # Show confirm dialog with audio preview
            confirm_box = QMessageBox(self)
            confirm_box.setWindowTitle("Generated Voice")
            confirm_box.setText("Voice generated successfully! Listen to the preview:")
            confirm_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            yes_button = confirm_box.button(QMessageBox.StandardButton.Yes)
            if yes_button:
                yes_button.setText("Continue with Lip Sync")
            
            no_button = confirm_box.button(QMessageBox.StandardButton.No)
            if no_button:
                no_button.setText("Cancel")
            
            # Play the audio preview
            self.voice_player.setSource(QUrl.fromLocalFile(output_path))
            self.voice_player.play()
            
            # Update UI state
            self.update_ui_state()
            self.preview_voice_btn.setEnabled(True)
            
            # Show confirm dialog
            if confirm_box.exec() == QMessageBox.StandardButton.Yes:
                # Stop audio playback
                self.voice_player.stop()
                # Proceed with lip sync generation
                self.generate_lip_sync()
            else:
                # Just update UI state
                self.statusBar().showMessage("Voice generation completed but lip sync was canceled.")
        else:
            error_msg = output_path if isinstance(output_path, str) else "Unknown error"
            QMessageBox.critical(self, "Voice Generation Failed", f"Failed to generate voice: {error_msg}")
    
    def preview_generated_voice(self):
        """Preview the generated voice file."""
        if hasattr(self, 'generated_voice_path') and self.generated_voice_path and os.path.exists(self.generated_voice_path):
            # Play the audio
            self.voice_player.setSource(QUrl.fromLocalFile(self.generated_voice_path))
            self.voice_player.play()
        else:
            QMessageBox.warning(self, "No Voice", "No generated voice file available to preview.")
    
    def generate_lip_sync(self):
        """Generate lip-sync video by combining the video and generated voice."""
        logger.info("Generating lip-sync video...")
        
        # Check if we have a generated voice and selected video chunk
        if not hasattr(self, 'generated_voice_path') or not self.generated_voice_path:
            QMessageBox.warning(self, "No Voice", "Please generate a voice first.")
            return
        
        # Verify the audio file exists
        if not os.path.exists(self.generated_voice_path):
            error_msg = f"Generated voice file does not exist at: {self.generated_voice_path}"
            logger.error(error_msg)
            QMessageBox.warning(self, "File Missing", error_msg)
            return
            
        if not hasattr(self, 'trimmed_video_chunk') or not self.trimmed_video_chunk:
            QMessageBox.warning(self, "No Video", "Please select a video chunk first.")
            return
        
        # Verify the video file exists
        if not os.path.exists(self.trimmed_video_chunk):
            error_msg = f"Video chunk file does not exist at: {self.trimmed_video_chunk}"
            logger.error(error_msg)
            QMessageBox.warning(self, "File Missing", error_msg)
            return
            
        # Create output directory if it doesn't exist
        output_dir = Path("output")
        output_dir.mkdir(exist_ok=True)
        
        # Define output path 
        timestamp = int(time.time())
        basename = os.path.basename(self.trimmed_video_chunk).split('.')[0]
        self.output_video_path = str(output_dir / f"{basename}_lip_synced_{timestamp}.mp4")
        
        # Get selected face box coordinates if available
        box = None
        if hasattr(self, 'face_box') and self.face_box:
            # Validate the box dimensions
            try:
                y1, y2, x1, x2 = self.face_box
                width = abs(x2 - x1)
                height = abs(y2 - y1)
                
                # Check if the dimensions are reasonable
                if width < 20 or height < 20:
                    logger.warning(f"Box dimensions too small: {width}x{height}. Using automatic face detection instead.")
                    box = None
                elif width > 1000 or height > 1000:
                    logger.warning(f"Box dimensions too large: {width}x{height}. Using automatic face detection instead.")
                    box = None
                else:
                    # Make sure the box has minimum dimensions
                    box = [y1, y2, x1, x2]
                    logger.info(f"Using face box coordinates: {box} (dimensions: {width}x{height})")
            except (ValueError, IndexError) as e:
                logger.error(f"Invalid box coordinates: {self.face_box}. Error: {e}")
                box = None
        
        # Create a thread for long-running task
        self.set_ui_enabled(False)
        self.update_progress(0, "Starting lip-sync generation...")
        
        # Set up the thread parameters
        face_det_batch_size = 16  # Default in Wav2Lip
        wav2lip_batch_size = 16   # Default in Wav2Lip
        resize_factor = 1         # Default in Wav2Lip
        crop = None               # No crop by default
        rotate = False            # No rotation by default
        nosmooth = False          # Enable temporal smoothing by default
        
        # Stop any running media players
        if hasattr(self, 'media_player_original') and self.media_player_original.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player_original.stop()
            logger.info("Original video player stopped before lip sync generation.")
        if hasattr(self, 'media_player_processed') and self.media_player_processed.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player_processed.stop()
            logger.info("Processed video player stopped before lip sync generation.")
        if hasattr(self, 'voice_player') and self.voice_player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.voice_player.stop()
            logger.info("Voice player stopped before lip sync generation.")
            
        if box:
            # Log the box coordinates we'll be using
            self.update_progress(5, f"Using selected face region: {box}")
            
        self.update_progress(10, "Starting lip-sync generation with Wav2Lip...")
        
        # Log the exact file paths that will be used
        logger.info(f"Video file for lip sync: {self.trimmed_video_chunk} (exists: {os.path.exists(self.trimmed_video_chunk)})")
        logger.info(f"Audio file for lip sync: {self.generated_voice_path} (exists: {os.path.exists(self.generated_voice_path)})")
        logger.info(f"Output file path: {self.output_video_path}")
        
        # Start the lip sync in a separate thread to keep the UI responsive
        self.lip_sync_thread = threading.Thread(
            target=self._run_lip_sync_process, 
            args=(
                str(self.trimmed_video_chunk).replace('\\', '/'),  # Ensure forward slashes
                str(self.generated_voice_path).replace('\\', '/'),  # Ensure forward slashes
                str(self.output_video_path).replace('\\', '/'),  # Ensure forward slashes
                face_det_batch_size,
                wav2lip_batch_size,
                resize_factor,
                crop,
                rotate,
                box,
                nosmooth
            )
        )
        self.lip_sync_thread.daemon = True
        self.lip_sync_thread.start()

    def _run_lip_sync_process(self, video_path, audio_path, output_path, face_det_batch_size, wav2lip_batch_size, 
                              resize_factor, crop, rotate, box, nosmooth):
        """Run the lip sync process in a separate thread."""
        try:
            # We can't use QTimer in a non-Qt thread, so instead we'll use a simple
            # message posting approach with signals and slots
            
            # Debug the box coordinates
            if box:
                logger.info(f"Using box coordinates: {box} (type: {type(box)})")
                # Ensure the box is properly formatted as a tuple of integers
                if isinstance(box, list):
                    box = tuple(int(i) for i in box)  # Convert list of values to tuple of ints
                    logger.info(f"Converted box coordinates to: {box}")
            
            # Set up Wav2Lip wrapper - don't use the wrapper's default command building
            # Instead, we'll build and execute the command ourselves with proper formatting
            cmd = [
                sys.executable, 
                str(self.wav2lip_path / 'inference.py'),
                '--checkpoint_path', str(self.wav2lip_path / 'checkpoints' / 'wav2lip_gan.pth'),
                '--face', video_path,
                '--audio', audio_path,
                '--outfile', output_path,
                '--face_det_batch_size', str(face_det_batch_size),
                '--wav2lip_batch_size', str(wav2lip_batch_size),
                '--resize_factor', str(resize_factor),
                '--fps', '25',       # Default in the wrapper
                # Fix the pads argument: separate integers instead of a comma-separated string
                '--pads', '0', '10', '0', '0',
            ]
            
            # Add box coordinates if available
            if box:
                # BoxSelectionDialog provides [y1, y2, x1, x2], and Wav2Lip also expects [y1, y2, x1, x2]
                # So we don't need to reorder the coordinates
                logger.info(f"Using box coordinates directly: {box}")
                cmd.extend(['--box', str(int(box[0])), str(int(box[1])), str(int(box[2])), str(int(box[3]))]) # Make sure they're integers
                
            # Add nosmooth flag if needed
            if nosmooth:
                cmd.append('--nosmooth')
                
            logger.info(f"Executing command: {' '.join(cmd)}")
            
            # Run the command
            result = subprocess.run(cmd, capture_output=True, text=True)
            logger.info(f"Command exit code: {result.returncode}")
            logger.info(f"Command stdout: {result.stdout}")
            if result.returncode != 0:
                logger.error(f"Command stderr: {result.stderr}")
                
            success = result.returncode == 0 and os.path.exists(output_path)
            
            # Use QMetaObject.invokeMethod to safely call a method in the main thread
            # but since we can't easily do that, we'll post the result back to the main thread
            # using a single-shot timer that runs in the main thread
            
            # Post-processing in the main thread via a single-shot timer that's created in the main thread
            if success:
                logger.info(f"Lip sync completed successfully: {output_path}")
                QMetaObject.invokeMethod(self, "on_lip_sync_success", 
                                        Qt.ConnectionType.QueuedConnection,
                                        Q_ARG(str, output_path))
            else:
                error_message = f"Lip sync failed. Full details: {result.stderr}"
                logger.error(error_message)
                QMetaObject.invokeMethod(self, "on_lip_sync_error",
                                        Qt.ConnectionType.QueuedConnection,
                                        Q_ARG(str, error_message))
            
        except Exception as e:
            logger.exception("Error in lip sync process")
            # Report the error back to the main thread
            error_message = str(e)
            QMetaObject.invokeMethod(self, "on_lip_sync_error",
                                   Qt.ConnectionType.QueuedConnection,
                                   Q_ARG(str, error_message))
    

    def update_progress(self, value: int, message: str=""):
        """Update the progress bar and status label."""
        self.status_label.setText(message)
        logger.info(f"Progress Update: {value}% - {message}")

        if not self.progress_bar.isVisible():
            self.progress_bar.setVisible(True)

        # Use a specific value (e.g., 50 from LipSyncThread, or a new convention like -1)
        # to indicate indeterminate progress for ongoing status messages from Wav2Lip.
        # For this example, let's assume any value that isn't 0 or 100 and is accompanied 
        # by a message starting with 'Wav2Lip:' or 'Chatterbox:' implies indeterminate.
        # A more robust way would be to agree on a specific value like -1 or use the value 50 as set in LipSyncThread.
        
        # Let's use the convention that value 50 from LipSyncThread means indeterminate (ongoing processing)
        # and value from VoiceGenerationThread (e.g. 10, 20, etc.) are determinate steps.
        if value == 50 and (message.startswith("Wav2Lip:") or message.startswith("Processing video with Wav2Lip...")):
            self.progress_bar.setMinimum(0)
            self.progress_bar.setMaximum(0)  # Indeterminate
        elif value == 0: # Error or reset
            self.progress_bar.setMinimum(0)
            self.progress_bar.setMaximum(100)
            self.progress_bar.setValue(0)
            # Optionally hide if it's a final error state and UI is re-enabled
            # if not (self.voice_generation_thread and self.voice_generation_thread.isRunning()) and \
            #    not (self.lip_sync_thread and self.lip_sync_thread.isRunning()):
            #     self.progress_bar.setVisible(False)
        elif value == 100: # Completion
            self.progress_bar.setMinimum(0)
            self.progress_bar.setMaximum(100)
            self.progress_bar.setValue(100)
            # Optionally hide after a short delay or keep it at 100%
        else: # Standard progress update
            self.progress_bar.setMinimum(0)
            self.progress_bar.setMaximum(100)
            self.progress_bar.setValue(value)

        # Ensure UI updates immediately
        QApplication.processEvents()
    
    # Slots that will be called via QMetaObject.invokeMethod from the worker thread
    @pyqtSlot(str)
    def on_lip_sync_success(self, output_path: str):
        """Handle successful completion of lip-sync generation."""
        logger.info(f"Lip sync success handler called with output path: {output_path}")
        self.set_ui_enabled(True)
        self.progress_bar.setVisible(False)
        
        if os.path.exists(output_path):
            self.output_video_path = output_path
            
            # Show confirm dialog with video preview
            confirm_box = QMessageBox(self)
            confirm_box.setWindowTitle("Generated Lip-Sync Video")
            confirm_box.setText("Lip-sync video generated successfully! Review the video:")
            confirm_box.setStandardButtons(QMessageBox.StandardButton.Ok)
            
            # Load the processed video in the right video player
            self.media_player_processed.setSource(QUrl.fromLocalFile(output_path))
            self.media_player_processed.play()
            self.play_processed_btn.setText("Pause")
            
            # Update UI
            self.statusBar().showMessage(f"Lip-sync generation completed: {os.path.basename(output_path)}")
            
            # Show confirm dialog
            confirm_box.exec()
        else:
            # This should not happen, but just in case
            error_msg = f"Output file was not found at expected location: {output_path}"
            QMessageBox.critical(self, "Lip-Sync Generation Failed", error_msg)
    
    @pyqtSlot(str)
    def on_lip_sync_error(self, error_message: str):
        """Handle errors during lip-sync generation."""
        logger.info(f"Lip sync error handler called with message: {error_message}")
        self.set_ui_enabled(True)
        self.progress_bar.setVisible(False)
        self.update_progress(0, "Lip-sync generation failed")
        
        QMessageBox.critical(self, "Lip-Sync Generation Failed", f"Failed to generate lip-sync video: {error_message}")
        
    def on_lip_sync_finished(self, success: bool, output_path: str):
        """Legacy handler for completion of lip-sync generation."""
        logger.warning("Legacy on_lip_sync_finished was called. This should be updated to use the new handlers.")
        # Simply redirect to the appropriate new handler
        if success:
            self.on_lip_sync_success(output_path)
        else:
            self.on_lip_sync_error(output_path)
    
    def update_duration_info(self):
        """Update the duration information for video and audio."""
        # Update audio duration
        audio_processor = AudioProcessor()
        voice_path = self.voice_combo.currentData()
        if voice_path and Path(voice_path).exists():
            duration = audio_processor.get_audio_duration(voice_path)
            self.voice_duration_label.setText(f"Duration: {self.format_duration(duration)}")
        else:
            self.voice_duration_label.setText("Duration: N/A")
        
        # Update video duration
        if hasattr(self, 'video_path') and self.video_path and Path(self.video_path).exists():
            video_processor = VideoProcessor()
            duration = video_processor.get_video_duration(self.video_path)
            self.video_duration_label.setText(f"Duration: {self.format_duration(duration)}")
    
    def validate_durations(self) -> tuple[bool, str]:
        """
        Validate that video and audio durations are compatible.
        
        Returns:
            tuple: (is_valid, error_message)
        """
        if not hasattr(self, 'video_path') or not self.video_path:
            return False, "No video file loaded."
            
        if self.voice_combo.currentData() is None:
            return False, "No voice sample selected."
            
        # Get durations
        video_processor = VideoProcessor()
        audio_processor = AudioProcessor()
        
        video_duration = video_processor.get_video_duration(self.video_path)
        audio_duration = audio_processor.get_audio_duration(self.voice_combo.currentData())
        
        if video_duration is None:
            return False, "Could not determine video duration."
            
        if audio_duration is None:
            return False, "Could not determine audio duration."
        
        # Check if audio is significantly longer than video (more than 5 seconds)
        if audio_duration > video_duration + 5:
            return False, f"Audio ({self.format_duration(audio_duration)}) is significantly longer than video ({self.format_duration(video_duration)})."
            
        # Check if video is significantly longer than audio (more than 5 seconds)
        if video_duration > audio_duration + 5:
            return False, f"Video ({self.format_duration(video_duration)}) is significantly longer than audio ({self.format_duration(audio_duration)})."
            
    def set_ui_enabled(self, enabled: bool):
        """Enable or disable UI elements during processing."""
        self.load_video_btn.setEnabled(enabled)
        self.generate_voice_btn.setEnabled(enabled)
        self.generate_lip_sync_btn.setEnabled(enabled)
        self.voice_combo.setEnabled(enabled)
        self.text_input.setEnabled(enabled)
    
    def closeEvent(self, event):
        """Handle application close event."""
        logging.info("Application close event triggered.")
        
        # We're using standard Python threads now, not QThread objects,
        # so we need to handle them differently
        
        # For voice generation thread (if it's a QThread)
        if hasattr(self, 'voice_gen_thread') and self.voice_gen_thread:
            if hasattr(self.voice_gen_thread, 'isRunning') and self.voice_gen_thread.isRunning():
                logging.info("Stopping voice generation QThread...")
                self.voice_gen_thread.stop()  # Assuming VoiceGenerationThread has a stop method
                self.voice_gen_thread.wait()  # Wait for thread to finish
                logging.info("Voice generation QThread stopped.")

        # For lip sync thread (standard Python thread)
        if hasattr(self, 'lip_sync_thread') and self.lip_sync_thread:
            if hasattr(self.lip_sync_thread, 'is_alive') and self.lip_sync_thread.is_alive():
                logging.info("Lip sync Python thread is still running, but we can't forcefully stop it.")
                # Python threads can't be forcefully stopped in a clean way
                # We'll just log it and continue
        
        # Clean up temporary files if they exist
        if hasattr(self, 'temp_trimmed_video_path') and self.temp_trimmed_video_path and os.path.exists(self.temp_trimmed_video_path):
            try:
                os.remove(self.temp_trimmed_video_path)
                logging.info(f"Temporary trimmed video deleted: {self.temp_trimmed_video_path}")
            except OSError as e:
                logging.error(f"Error deleting temporary trimmed video {self.temp_trimmed_video_path}: {e}")
        
        if hasattr(self, 'temp_final_output_path') and self.temp_final_output_path and os.path.exists(self.temp_final_output_path):
            try:
                os.remove(self.temp_final_output_path)
                logging.info(f"Temporary final output video deleted: {self.temp_final_output_path}")
            except OSError as e:
                logging.error(f"Error deleting temporary final output {self.temp_final_output_path}: {e}")
        
        # Legacy worker handling (in case it exists)
        if hasattr(self, 'worker') and self.worker is not None:
            if hasattr(self.worker, 'isRunning') and self.worker.isRunning():
                logging.info("Stopping legacy worker thread...")
                if hasattr(self.worker, 'cancel'):
                    self.worker.cancel()
                if hasattr(self.worker, 'wait'):
                    self.worker.wait(2000)  # Wait up to 2 seconds
                
        # Stop media players
        self.media_player_original.stop()
        self.media_player_processed.stop()
            
        # Clean up temporary files
        temp_dir = Path("temp")
        if temp_dir.exists():
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception as e:
                print(f"Warning: Could not clean up temp directory: {e}")
            
        event.accept()
    
    def show_model_instructions(self, event):
        """Show model download instructions."""
        QMessageBox.information(
            self,
            "Model Installation Instructions",
            "To use LipSyncIt, you need to download the Wav2Lip model:\n\n"
            "1. Visit: https://drive.google.com/uc?id=1tBGBiVf1W5BX6abfcwsbW5hr--Igy2L_\n"
            "2. Download 'wav2lip_gan.pth'\n"
            "3. Place it in: Wav2Lip\\checkpoints\\"
        )
    
    def update_chunk_selection(self, value):
        """Update the chunk selection based on the slider value."""
        # Calculate start time in seconds (slider value is in tenths of seconds)
        self.selected_chunk_start = value / 10.0
        
        # Calculate end time, clamping to video duration
        self.selected_chunk_end = min(self.selected_chunk_start + self.chunk_duration, self.video_duration)
        
        # Update labels
        self.chunk_start_label.setText(f"Start: {self._format_time(self.selected_chunk_start)}")
        self.chunk_end_label.setText(f"End: {self._format_time(self.selected_chunk_end)}")
    
    # This method has been replaced with a new implementation above that includes box selection
    
    def toggle_original_playback(self):
        """Toggle play/pause of the original video."""
        if self.media_player_original.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player_original.pause()
            self.play_original_btn.setText("Play")
        else:
            self.media_player_original.play()
            self.play_original_btn.setText("Pause")
    
    def toggle_processed_playback(self):
        """Toggle play/pause of the processed video."""
        if self.media_player_processed.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media_player_processed.pause()
            self.play_processed_btn.setText("Play")
        else:
            self.media_player_processed.play()
            self.play_processed_btn.setText("Pause")

def main():
    app = QApplication(sys.argv)
    
    # Set application style
    app.setStyle('Fusion')
    
    # Create and show the main window
    window = LipSyncApp()
    window.show()
    
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
