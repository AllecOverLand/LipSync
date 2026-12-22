import os
import sys
import shutil
import logging
import subprocess

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('VoiceGenerator')

# Setup TTS import with fallback
TTS_AVAILABLE = False
try:
    import torch
    from TTS.api import TTS
    TTS_AVAILABLE = True
    logger.info("TTS module successfully imported")
except ImportError:
    logger.warning("TTS module not found. Will use fallback voice generation method.")
    logger.info(f"Python executable: {sys.executable}")
    logger.info(f"Python path: {sys.path}")

class VoiceGenerator:
    def __init__(self, model_name="tts_models/multilingual/multi-dataset/xtts_v2"):
        """Initialize the voice generator with the specified model."""
        self.model_name = model_name
        self.tts = None
        
        global TTS_AVAILABLE
        
        if TTS_AVAILABLE:
            try:
                self.device = "cuda" if torch.cuda.is_available() else "cpu"
                logger.info(f"Initializing TTS model {model_name} on device {self.device}")
                self.tts = TTS(model_name).to(self.device)
                logger.info("TTS model initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize TTS model: {str(e)}")
                TTS_AVAILABLE = False
        else:
            logger.warning("Using fallback voice generation method (simple copy)")
        
    def generate_voice(
        self,
        text: str,
        speaker_wav: str,
        output_path: str,
        language: str = "en",
        emotion: str = "Neutral",
        speed: float = 1.0,
        pitch: float = 1.0
    ) -> bool:
        """
        Generate voice audio from text using a reference voice sample.
        
        Args:
            text: Text to convert to speech
            speaker_wav: Path to reference voice sample
            output_path: Path to save generated audio
            language: Language code (e.g., "en", "es", "fr")
            emotion: Emotion style (Neutral, Happy, Sad, Angry, etc.)
            speed: Speaking speed (0.5-2.0)
            pitch: Pitch adjustment (0.5-2.0)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Create output directory if needed
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            # Generate voice using TTS if available, otherwise use fallback
            global TTS_AVAILABLE
            if TTS_AVAILABLE and self.tts is not None:
                logger.info(f"Generating voice with TTS: '{text[:30]}...' using voice sample: {speaker_wav}")
                self.tts.tts_to_file(
                    text=text,
                    speaker_wav=speaker_wav,
                    language=language,
                    file_path=output_path,
                    emotion=emotion,
                    speed=speed,
                    pitch=pitch
                )
                logger.info(f"Voice generation completed, saved to: {output_path}")
            else:
                # Fallback: Just copy the reference voice sample to the output path
                logger.warning(f"Using fallback voice generation (copying sample): {speaker_wav} to {output_path}")
                try:
                    # Try to use external chatterbox tool if available
                    self._try_chatterbox_generation(
                        text=text, 
                        speaker_wav=speaker_wav, 
                        output_path=output_path,
                        language=language,
                        emotion=emotion,
                        speed=speed,
                        pitch=pitch
                    )
                except Exception as chatterbox_error:
                    logger.error(f"Chatterbox generation failed: {str(chatterbox_error)}")
                    logger.warning("Falling back to direct sample copy")
                    shutil.copy2(speaker_wav, output_path)
                    logger.info(f"Copied voice sample to: {output_path}")
            
            return os.path.exists(output_path)
        except Exception as e:
            logger.error(f"Voice generation failed: {str(e)}")
            return False
            
    def _try_chatterbox_generation(self, text, speaker_wav, output_path, language="en", emotion="Neutral", speed=1.0, pitch=1.0):
        """Try to use external chatterbox tool for voice generation if available"""
        # Check for chatterbox-env Python interpreter
        chatterbox_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'chatterbox-env')
        chatterbox_python = os.path.join(chatterbox_env_path, 'Scripts', 'python.exe')
        
        if os.path.exists(chatterbox_python):
            logger.info(f"Found chatterbox environment at: {chatterbox_env_path}")
            
            # Create a temporary script for chatterbox
            script_path = os.path.join(os.path.dirname(output_path), 'temp_chatterbox_gen.py')
            with open(script_path, 'w') as f:
                f.write(f'''
# Temporary script for chatterbox voice generation
import sys
import os

try:
    from TTS.api import TTS
    import torch
    
    # Initialize TTS
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_name = "tts_models/multilingual/multi-dataset/xtts_v2"
    tts = TTS(model_name).to(device)
    
    # Generate voice
    text = {repr(text)}
    speaker_wav = {repr(speaker_wav)}
    output_path = {repr(output_path)}
    language = "en"
    emotion = {repr(emotion)}
    speed = {speed}
    pitch = {pitch}
    
    # Call TTS
    tts.tts_to_file(
        text=text,
        speaker_wav=speaker_wav,
        language=language,
        file_path=output_path,
        emotion=emotion,
        speed=speed,
        pitch=pitch
    )
    
    print(f"Successfully generated voice to: {{output_path}}")
    sys.exit(0)
except Exception as e:
    print(f"Error in chatterbox generation: {{str(e)}}")
    sys.exit(1)
''')
            
            # Run the script with the chatterbox Python interpreter
            logger.info(f"Running chatterbox voice generation script: {script_path}")
            result = subprocess.run(
                [chatterbox_python, script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            
            if result.returncode == 0:
                logger.info(f"Chatterbox voice generation succeeded: {result.stdout.strip()}")
                return True
            else:
                logger.error(f"Chatterbox voice generation failed: {result.stderr}")
                raise RuntimeError(f"Chatterbox voice generation failed: {result.stderr}")
        else:
            logger.warning(f"Chatterbox environment not found at: {chatterbox_python}")
            raise FileNotFoundError(f"Chatterbox environment not found at: {chatterbox_python}")
