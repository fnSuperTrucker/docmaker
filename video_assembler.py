import json
import os
import subprocess
import math
import sys

# --- CONFIGURATION ---
SHOT_LIST_FILE = "shot_list.json"
IMAGE_SOURCE_DIR = "generated_images" # The directory where cloud_visual_generator.py saves images.
FINAL_VIDEO_FILENAME = "final_documentary.mp4"
VIDEO_RESOLUTION = "640x480" # Switched to Standard Definition for faster processing
VIDEO_FRAMERATE = 24
VISUAL_DISPLAY_DURATION = 7 # Seconds to display each static image
# --- END CONFIGURATION ---

def assemble_video():
    """Assembles the final video using ffmpeg based on the shot list."""
    if not os.path.exists(IMAGE_SOURCE_DIR):
        print(f"ERROR: Image directory '{IMAGE_SOURCE_DIR}' not found.", file=sys.stderr)
        print("Please run the visual generator script first.", file=sys.stderr)
        return

    try:
        with open(SHOT_LIST_FILE, 'r') as f:
            shot_list = json.load(f)
    except FileNotFoundError:
        print(f"ERROR: Shot list '{SHOT_LIST_FILE}' not found. Please run local_tts_reader.py first.", file=sys.stderr)
        return
    
    image_files = sorted([img for img in os.listdir(IMAGE_SOURCE_DIR) if img.startswith('doc_image_')])
    if not image_files:
        print(f"ERROR: No images found in '{IMAGE_SOURCE_DIR}'. Cannot assemble video.", file=sys.stderr)
        return

    # --- 1. Concatenate all audio clips into one continuous track ---
    audio_clips = [shot['file'] for shot in shot_list if shot['type'] == 'audio']
    audio_concat_list_str = "|".join([os.path.abspath(clip) for clip in audio_clips])
    
    print("Concatenating audio tracks...")
    final_audio_path = "final_audio.mp3"
    subprocess.run([
        'ffmpeg', '-i', f"concat:{audio_concat_list_str}", 
        '-c', 'copy', '-y', final_audio_path
    ], check=True, capture_output=True)
    
    # --- 2. Build the complex filter for video ---
    print("Generating ffmpeg filter graph...")
    video_filter_complex = []
    last_video_stream = ""
    current_time = 0.0
    image_idx = 0
    
    # Create a black background as the base
    total_duration = sum(s.get('duration', 0) for s in shot_list if s['type'] == 'audio')
    video_filter_complex.append(f"color=c=black:s={VIDEO_RESOLUTION}:d={total_duration} [base];")
    # Parse width and height for the pad filter
    width, height = VIDEO_RESOLUTION.split('x')

    # --- This is the key fix ---
    # Immediately overlay the first image at the start of the video.
    first_image_path = os.path.abspath(os.path.join(IMAGE_SOURCE_DIR, image_files[0]))
    video_filter_complex.append(f"[0:v] scale={VIDEO_RESOLUTION}:force_original_aspect_ratio=decrease,pad=w={width}:h={height}:x=(ow-iw)/2:y=(oh-ih)/2 [img0];")
    video_filter_complex.append(f"[base][img0] overlay=enable='between(t,0,{total_duration})' [v0];")
    last_video_stream = "[v0]"
    image_idx = 1 # Start counting from the second image for subsequent cues
    # --- End of fix ---

    for shot in shot_list:
        if shot['type'] == 'visual':
            if image_idx < len(image_files):
                image_path = os.path.abspath(os.path.join(IMAGE_SOURCE_DIR, image_files[image_idx]))
                # Scale and pad the image to fit the resolution
                video_filter_complex.append(f"[{image_idx}:v] scale={VIDEO_RESOLUTION}:force_original_aspect_ratio=decrease,pad=w={width}:h={height}:x=(ow-iw)/2:y=(oh-ih)/2 [img{image_idx}];") # Use image_idx for input stream
                # Overlay the image at the correct time
                video_filter_complex.append(f"{last_video_stream}[img{image_idx}] overlay=enable='between(t,{current_time},{total_duration})' [v{image_idx}];") # Use image_idx for output stream
                last_video_stream = f"[v{image_idx}]"
                image_idx += 1
        elif shot['type'] == 'audio':
            current_time += shot['duration']
            
    final_filter_str = " ".join(video_filter_complex)
    
    # --- 3. Assemble the final video ---
    print("Assembling final video with ffmpeg... (This can take a while)")
    ffmpeg_command = ['ffmpeg', '-y']
    # Add all image inputs
    for i in range(image_idx):
        ffmpeg_command.extend(['-i', os.path.abspath(os.path.join(IMAGE_SOURCE_DIR, image_files[i]))])
    # Add audio input
    ffmpeg_command.extend(['-i', final_audio_path])
    # Add filters and output settings
    ffmpeg_command.extend([
        '-filter_complex', final_filter_str.strip(';'),
        '-map', last_video_stream,
        '-map', f"{image_idx}:a", # Map the final audio stream
        '-c:v', 'libx264', '-preset', 'medium', '-tune', 'stillimage', '-c:a', 'aac', '-b:a', '192k',
        '-pix_fmt', 'yuv420p', '-r', str(VIDEO_FRAMERATE),
        '-shortest', FINAL_VIDEO_FILENAME
    ])
    
    try:
        subprocess.run(ffmpeg_command, check=True)
        print(f"\n✅ SUCCESS! Video assembled as '{FINAL_VIDEO_FILENAME}'")
    except subprocess.CalledProcessError as e:
        print("\n❌ FFMPEG Error:")
        print("Command:", " ".join(e.cmd))
        print("Output:", e.stderr.decode() if e.stderr else "N/A")

if __name__ == "__main__":
    assemble_video()