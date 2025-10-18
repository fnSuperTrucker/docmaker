import os
import sys
import subprocess
import argparse
import shutil

def cleanup_previous_run():
    """Removes directories and files from previous runs to ensure a clean state."""
    print("\n" + "="*60)
    print("🧹 CLEANING UP PREVIOUS ARTIFACTS")
    print("="*60)
    
    dirs_to_remove = ["generated_images", "audio_clips"]
    files_to_remove = [
        "shot_list.json", "final_audio.mp3", "ffmpeg_concat_list.txt", 
        "audio_list.txt", "documentary_script.md", "final_documentary.mp4"
    ]

    for directory in dirs_to_remove:
        if os.path.isdir(directory):
            shutil.rmtree(directory)
            print(f"  - Removed directory: {directory}")
    
    for file_path in files_to_remove:
        if os.path.exists(file_path):
            os.remove(file_path)
            print(f"  - Removed file: {file_path}")
    print("✅ Cleanup complete.")

def check_env_vars():
    """Checks for required environment variables."""
    required_vars = ["GEMINI_API_KEY", "HF_TOKEN"]
    missing_vars = [var for var in required_vars if not os.environ.get(var)]
    if missing_vars:
        print("❌ CRITICAL ERROR: Missing required environment variables.", file=sys.stderr)
        for var in missing_vars:
            print(f"  - Please set the '{var}' environment variable.", file=sys.stderr)
        sys.exit(1)
    print("✅ Environment variables found.")

def run_step(step_name, command):
    """Runs a step in the pipeline and checks for errors."""
    print("\n" + "="*60)
    print(f"▶️  STARTING: {step_name}")
    print("="*60)
    try:
        # Using sys.executable to ensure it uses the python from the current venv
        process = subprocess.run([sys.executable] + command, check=True, capture_output=True, text=True)
        print(process.stdout)
        if process.stderr:
             print(f"--- STDERR from {step_name} ---", file=sys.stderr)
             print(process.stderr, file=sys.stderr)
             print("--- End STDERR ---", file=sys.stderr)
        print(f"✅ FINISHED: {step_name}")
    except subprocess.CalledProcessError as e:
        print(f"❌ ERROR during: {step_name}", file=sys.stderr)
        print(f"Return Code: {e.returncode}", file=sys.stderr)
        print("\n--- STDOUT ---", file=sys.stderr)
        print(e.stdout, file=sys.stderr)
        print("\n--- STDERR ---", file=sys.stderr)
        print(e.stderr, file=sys.stderr)
        sys.exit(1)

def main():
    """Main function to run the entire documentary generation pipeline."""
    parser = argparse.ArgumentParser(description="Generate a complete documentary video from a subject.")
    parser.add_argument("subject", type=str, nargs='?', default=None, help="The subject of the documentary.")
    parser.add_argument("-d", "--duration", type=int, choices=[5, 10, 20, 30, 60], default=10, help="Desired duration in minutes.")
    args = parser.parse_args()

    subject = args.subject
    if not subject:
        subject = input(f"Please enter the subject for the {args.duration}-minute documentary: ")
        if not subject:
            print("No subject provided. Exiting.")
            sys.exit(1)

    print("🚀 Starting Documentary Generation Pipeline...")
    
    # 0. Clean up and check for API keys
    cleanup_previous_run()
    check_env_vars()

    # 1. Generate the script
    run_step("Script Generation", ["documentary_generator.py", subject, "-d", str(args.duration)])

    # 2. Generate the images
    run_step("Visual Generation (Cloud)", ["cloud_visual_generator.py"])

    # 3. Generate audio clips and shot list
    run_step("Audio Generation & Shot List Creation", ["local_tts_reader.py"])

    # 4. Assemble the final video
    run_step("Final Video Assembly", ["video_assembler.py"])

    print("\n" + "="*60)
    print("🎉 PIPELINE COMPLETE! 🎉")
    print(f"Your final video has been saved as 'final_documentary.mp4'")
    print("="*60)

if __name__ == "__main__":
    main()
