import os
import sys
import logging
import subprocess
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('ChatterboxGenerator')

class ChatterboxGenerator:
    def __init__(self):
        """Initialize the Chatterbox voice generator."""
        self.chatterbox_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'chatterbox-env')
        self.chatterbox_python = os.path.join(self.chatterbox_env_path, 'Scripts', 'python.exe')
        
        if not os.path.exists(self.chatterbox_python):
            logger.error(f"Chatterbox environment not found at: {self.chatterbox_python}")
            raise FileNotFoundError(f"Chatterbox environment not found at: {self.chatterbox_python}")
            
        logger.info(f"Chatterbox environment found at: {self.chatterbox_env_path}")
        
    def generate_voice(
        self,
        text: str,
        speaker_wav: str,
        output_path: str,
        exaggeration: float = 0.5,
        cfg_weight: float = 7.0
    ) -> bool:
        """
        Generate voice audio from text using Chatterbox for voice cloning.
        
        Args:
            text: Text to convert to speech
            speaker_wav: Path to reference voice sample
            output_path: Path to save generated audio
            exaggeration: Emotional exaggeration value (0.0-2.0)
            cfg_weight: CFG weight for voice generation (0.0-20.0)
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Create output directory if needed
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            # Create a temporary script for chatterbox
            script_path = os.path.join(os.path.dirname(output_path), 'temp_chatterbox_gen.py')
            with open(script_path, 'w', encoding='utf-8') as f:
                f.write(f'''# -*- coding: utf-8 -*-
# Temporary script for chatterbox voice generation
import torchaudio as ta
from chatterbox.tts import ChatterboxTTS
import os

# Create output directory if it doesn't exist
os.makedirs(os.path.dirname(r"{output_path}"), exist_ok=True)

try:
    # Load the Chatterbox model
    print("Loading Chatterbox model...")
    model = ChatterboxTTS.from_pretrained(device="cuda")  # Will use CPU if CUDA not available
    
    # Define text and voice sample
    text = {repr(text)}
    custom_voice = r"{speaker_wav}"
    
    print(f"Generating voice with exaggeration={exaggeration} and cfg_weight={cfg_weight}")
    # Generate speech
    wav = model.generate(
        text,
        audio_prompt_path=custom_voice,
        exaggeration={exaggeration},    # more or less emotion (0-2)
        cfg_weight={cfg_weight}         # rhythm / creativity (0-20)
    )
    
    # Save the generated audio
    output_path = r"{output_path}"
    ta.save(output_path, wav, model.sr)
    print(f"Successfully generated voice to: {{output_path}}")
    exit(0)
except Exception as e:
    print(f"Error in chatterbox generation: {{str(e)}}")
    exit(1)
''')
            
            # Run the script with the chatterbox Python interpreter
            logger.info(f"Running chatterbox voice generation script: {script_path}")
            result = subprocess.run(
                [self.chatterbox_python, script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=self.chatterbox_env_path
            )
            
            if result.returncode == 0:
                logger.info(f"Chatterbox voice generation succeeded: {result.stdout.strip()}")
                return os.path.exists(output_path)
            else:
                logger.error(f"Chatterbox voice generation failed: {result.stderr}")
                return False
                
        except Exception as e:
            logger.error(f"Voice generation failed: {str(e)}")
            return False
