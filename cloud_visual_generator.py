import json
import os
import re
import sys
import time
from typing import List, Dict, Any

try:
    import requests
    from tqdm import tqdm
except ImportError:
    print("ERROR: The 'tqdm' library is not installed. Please run: pip install tqdm", file=sys.stderr)
    sys.exit(1)

try:
    import google.generativeai as genai
except ImportError:
    print("-" * 60, file=sys.stderr)
    print("ERROR: The 'google-generativeai' library is not installed.", file=sys.stderr)
    print("Please install it by running: pip install google-generativeai", file=sys.stderr)
    print("-" * 60, file=sys.stderr)
    sys.exit(1)

# --- CONFIGURATION ---
SCRIPT_FILE = "documentary_script.md"
MODEL_NAME = "gemini-2.5-flash" # Use a known working model
IMAGE_OUTPUT_DIR = "generated_images"

# Hugging Face Inference API Configuration
# Switching to Stable Diffusion 1.5 as an alternative free model.
HF_INFERENCE_API_URL = "https://api-inference.huggingface.co/models/runwayml/stable-diffusion-v1-5"


# --- MAIN LOGIC ---

def get_subject_from_script(script_path: str) -> str:
    """Extracts the main subject from the script's H1 title."""
    try:
        with open(script_path, 'r', encoding='utf-8') as f:
            first_line = f.readline()
            match = re.match(r'#\s*(.*?)\s*-\s*A\s*\d+-Minute Documentary', first_line)
            if match:
                return match.group(1).strip()
    except FileNotFoundError:
        return "Unknown Subject"
    return "Unknown Subject"

def extract_visual_cues(script_path: str) -> List[str]:
    """Extracts all visual cue descriptions from the script file."""
    cues = []
    try:
        with open(script_path, 'r', encoding='utf-8') as f:
            content = f.read()
            # Regex to find [[VISUAL CUE ...: Description]]
            matches = re.findall(r'\[\[VISUAL CUE.*?:(.*?)\]\]', content)
            for match in matches:
                cues.append(match.strip())
    except FileNotFoundError:
        print(f"ERROR: Script file '{script_path}' not found.", file=sys.stderr)
    return cues

def generate_t2i_prompt_from_cue(subject: str, cue: str) -> str:
    """Uses Gemini to convert a generic cue into a detailed text-to-image prompt."""
    model = genai.GenerativeModel(MODEL_NAME)
    prompt = f"""
    As an expert prompt engineer for text-to-image models like Stable Diffusion, your task is to convert a generic documentary visual cue into a detailed, artistic, and effective prompt.

    Documentary Subject: "{subject}"
    Generic Cue: "{cue}"

    Generate a single, comma-separated text-to-image prompt. The prompt should be descriptive and evocative, focusing on visual elements.
    Include details about style (e.g., 'cinematic lighting', 'photorealistic', 'macro photography', 'National Geographic style'), composition, mood, and specify 'standard definition'.
    Do not include any conversational text, just the prompt itself.

    Example:
    Subject: "Ancient Rome"
    Cue: "A map showing the expansion of the empire."
    Output: "An ancient, weathered Roman map spread on a dark wood table, showing the expansion of the Roman Empire, detailed cartography, cinematic lighting, intricate details, photorealistic, standard definition."
    """
    try:
        response = model.generate_content(prompt)
        return response.text.strip()
    except Exception as e:
        print(f"Warning: Could not generate prompt for cue '{cue}'. Error: {e}", file=sys.stderr)
        return f"// ERROR: Could not generate prompt. Cue was: {cue}"

def generate_image_from_hf(prompt: str, hf_token: str) -> bytes:
    """Calls the Hugging Face Inference API to generate an image from a prompt."""
    headers = {"Authorization": f"Bearer {hf_token}"}
    payload = {"inputs": prompt}
    
    response = requests.post(HF_INFERENCE_API_URL, headers=headers, json=payload)
    
    # Handle case where the model is loading (HTTP 503)
    if response.status_code == 503:
        estimated_time = response.json().get("estimated_time", 20)
        print(f"  Model is loading, waiting for {estimated_time:.1f} seconds...")
        time.sleep(estimated_time)
        # Retry the request
        response = requests.post(HF_INFERENCE_API_URL, headers=headers, json=payload)

    if response.status_code != 200:
        raise Exception(f"Request failed with status {response.status_code}: {response.text}")
    
    return response.content

def generate_visuals(hf_token: str):
    """Main function to generate all visuals by calling the Hugging Face API."""
    subject = get_subject_from_script(SCRIPT_FILE)
    cues = extract_visual_cues(SCRIPT_FILE)
    if not cues:
        print("No visual cues found in the script. Nothing to generate.", file=sys.stderr)
        return

    if not os.path.exists(IMAGE_OUTPUT_DIR):
        os.makedirs(IMAGE_OUTPUT_DIR)

    print(f"Found {len(cues)} visual cues for subject: '{subject}'. Generating images via Hugging Face...")

    for i, cue in enumerate(tqdm(cues, desc="Generating Images")):
        # 1. Generate the detailed prompt
        # Add a negative prompt for better quality
        full_prompt = generate_t2i_prompt_from_cue(subject, cue)
        full_prompt += ", (worst quality, low quality, text, watermark, blurry, jpeg artifacts, deformed:1.2)"
        
        try:
            # 2. Generate the image in the cloud
            image_bytes = generate_image_from_hf(full_prompt, hf_token)
            
            # 3. Save the image locally
            image_filename = f"doc_image_{i+1:03d}.png"
            output_path = os.path.join(IMAGE_OUTPUT_DIR, image_filename)
            with open(output_path, "wb") as f:
                f.write(image_bytes)
                
        except Exception as e:
            print(f"\nERROR: Failed to generate image for cue: '{cue}'", file=sys.stderr)
            print(f"Details: {e}", file=sys.stderr)
            continue

    print(f"\nSUCCESS! All images have been generated and saved in the '{IMAGE_OUTPUT_DIR}' directory.")

if __name__ == "__main__":
    # 1. Check for API Key
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("-" * 60, file=sys.stderr)
        print("CRITICAL ERROR: The 'GEMINI_API_KEY' environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    hf_token = os.environ.get("HF_TOKEN")
    if not hf_token:
        print("-" * 60, file=sys.stderr)
        print("CRITICAL ERROR: The 'HF_TOKEN' environment variable is not set.", file=sys.stderr)
        print("Please get a token from huggingface.co and set the environment variable.", file=sys.stderr)
        sys.exit(1)

    genai.configure(api_key=api_key)

    # 2. Run the generator
    generate_visuals(hf_token)