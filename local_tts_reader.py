import os
import sys
import re
import time
import threading
import itertools
import json

try:
    from mutagen.mp3 import MP3
except ImportError:
    print("ERROR: The 'mutagen' library is not installed. Please run: pip install mutagen", file=sys.stderr)
    sys.exit(1)

# --- CONFIGURATION ---
# The name of the file created by documentary_generator.py
SCRIPT_FILE = "documentary_script.md"
# The name of the resulting MP3 file
OUTPUT_FILENAME = "documentary_narration.mp3"
# The language code for the TTS service.
TTS_LANGUAGE_CODE = 'en'
# The accent to use, determined by the Google Translate TLD (Top-Level Domain).
# 'co.za' for South African, 'com.au' for Australian, 'co.uk' for UK, 'com' for US.
TTS_ACCENT_TLD = 'co.za'

# Directory to store audio clips
AUDIO_CLIPS_DIR = "audio_clips"
SHOT_LIST_FILE = "shot_list.json"
# --- END CONFIGURATION ---

# The environment name where gTTS is installed
VENV_NAME = "doc_env"

class Spinner:
    """A terminal spinner to indicate that the script is actively waiting
       for the network response from the TTS service."""
    def __init__(self, message="Working"):
        self.spinner = itertools.cycle(['-', '\\', '|', '/'])
        self.message = message
        self.stop_running = False
        self.thread = threading.Thread(target=self._run)

    def _run(self):
        while not self.stop_running:
            sys.stdout.write(f'\r{self.message} {next(self.spinner)}')
            sys.stdout.flush()
            time.sleep(0.1)
        sys.stdout.write('\r' + ' ' * (len(self.message) + 2) + '\r') # Clear the line

    def start(self):
        self.stop_running = False
        self.thread.start()

    def stop(self):
        self.stop_running = True
        self.thread.join()

def ensure_virtual_environment():
    """Checks if the script is running inside the required virtual environment.
       If not, it relaunches itself using the correct venv interpreter."""
    if os.environ.get('VIRTUAL_ENV') is None or not os.environ.get('VIRTUAL_ENV').endswith(VENV_NAME):
        # We are not in the target venv. Attempt self-re-execution.
        venv_python = os.path.join(os.getcwd(), VENV_NAME, 'bin', 'python')

        if not os.path.exists(venv_python):
            print("-" * 50)
            print(f"VIRTUAL ENVIRONMENT ('{VENV_NAME}') NOT FOUND!")
            print("Please create and install dependencies first:")
            print(f"1. python3 -m venv {VENV_NAME}")
            print(f"2. source {VENV_NAME}/bin/activate (or . {VENV_NAME}/bin/activate)")
            print("3. python3 -m pip install gTTS requests websocket-client tqdm google-generativeai mutagen")
            print("-" * 50)
            sys.exit(1)

        # Relaunch the script using the venv's Python interpreter
        os.execv(venv_python, [venv_python] + sys.argv)
        # Execution stops here if os.execv is successful

def process_script_for_timing(script_path):
    """
    Reads the script, splits it into narration and visual cue segments,
    and returns a structured list for processing.
    """
    try:
        with open(script_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"Error: Script file '{script_path}' not found. Did you run documentary_generator.py first?")
        return None

    # Split the script by our double-bracket cues
    segments = re.split(r'(\[\[.*?\]\])', content)
    
    processed_segments = []
    visual_cue_counter = 1

    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue

        if segment.startswith('[[') and segment.endswith(']]'):
            if 'VISUAL CUE' in segment:
                processed_segments.append({
                    "type": "visual",
                    "image_index": visual_cue_counter
                })
                visual_cue_counter += 1
        else:
            # This is a narration block. Clean it.
            # Skip headers (lines starting with #) and appendix
            if segment.strip().startswith('#') or 'Appendix:' in segment:
                continue
            
            # Clean the text for TTS
            narration_text = re.sub(r'\[.*?\]', '', segment) # remove [Ref]
            narration_text = re.sub(r'[\*\`\_]', '', narration_text) # remove markdown
            narration_text = narration_text.strip()

            if narration_text:
                processed_segments.append({
                    "type": "narration",
                    "text": narration_text
                })

    return processed_segments

def generate_audio_clips_and_shot_list(segments):
    """Generates an audio clip for each narration segment and creates a shot list with timings."""
    if not os.path.exists(AUDIO_CLIPS_DIR):
        os.makedirs(AUDIO_CLIPS_DIR)

    try:
        from gtts import gTTS
    except ImportError:
        print("CRITICAL ERROR: gTTS not installed. Please run: pip install gTTS", file=sys.stderr)
        return

    shot_list = []
    narration_clip_index = 1
    total_duration = 0.0

    print(f"\nGenerating {len([s for s in segments if s['type'] == 'narration'])} audio clips...")
    spinner = Spinner(message="Processing audio on Google's servers")
    spinner.start()

    for segment in segments:
        if segment['type'] == 'narration':
            clip_filename = os.path.join(AUDIO_CLIPS_DIR, f"narration_{narration_clip_index:03d}.mp3")
            try:
                tts = gTTS(text=segment['text'], lang=TTS_LANGUAGE_CODE, tld=TTS_ACCENT_TLD)
                tts.save(clip_filename)
            except Exception as e:
                spinner.stop()
                print(f"\nError generating audio clip {clip_filename}: {e}")
                continue

            # Get duration of the generated clip
            audio_duration = MP3(clip_filename).info.length
            shot_list.append({
                "type": "audio",
                "file": clip_filename,
                "duration": audio_duration
            })
            total_duration += audio_duration
            narration_clip_index += 1
        
        elif segment['type'] == 'visual':
            # Placeholder for the visual. The assembler will decide how long to show it.
            shot_list.append({
                "type": "visual",
                "image_file": f"doc_image_{segment['image_index']:03d}.png" # Assuming .png, adjust if needed
            })

    spinner.stop()
    
    with open(SHOT_LIST_FILE, 'w') as f:
        json.dump(shot_list, f, indent=2)

    print(f"\n✅ Audio clips saved to '{AUDIO_CLIPS_DIR}' directory.")
    print(f"✅ Shot list with timings saved to '{SHOT_LIST_FILE}'.")
    print(f"Total estimated audio duration: {time.strftime('%M:%S', time.gmtime(total_duration))}")

if __name__ == "__main__":
    ensure_virtual_environment()
    segments = process_script_for_timing(SCRIPT_FILE)
    if segments:
        generate_audio_clips_and_shot_list(segments)
