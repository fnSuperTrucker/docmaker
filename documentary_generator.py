import json
import time
import os
import re
import random
import sys
from typing import List, Dict, Any

try:
    from tqdm import tqdm
except ImportError:
    print("ERROR: The 'tqdm' library is not installed. Please run: pip install tqdm", file=sys.stderr)
    sys.exit(1)


# --- CONFIGURATION ---
# Note: In a real application, replace this mock function with actual API calls to Gemini.
# The Gemini API is required here to generate the high-quality, cited text.
# Model used for generation: gemini-1.5-flash (or a newer, more powerful model)

try:
    import google.generativeai as genai
except ImportError:
    print("-" * 60, file=sys.stderr)
    print("ERROR: The 'google-generativeai' library is not installed.", file=sys.stderr)
    print("Please install it by running: pip install google-generativeai", file=sys.stderr)
    print("-" * 60, file=sys.stderr)
    sys.exit(1)

# --- API and Model Configuration ---
MODEL_NAME = "gemini-2.5-flash"

# --- DYNAMIC STRUCTURE GENERATION ---

def _get_structure_from_llm(subject: str, duration_minutes: int) -> List[Dict[str, Any]]:
    """
    Generates the documentary structure (parts and chapter topics) in a single API call.
    """
    # Each chapter is roughly 3 minutes long.
    chapter_duration = 3
    num_chapters = max(1, duration_minutes // chapter_duration)
    word_count_per_chapter = chapter_duration * 150
    # For a standard structure, aim for parts with 4-5 chapters each.
    num_parts = max(1, round(num_chapters / 5))

    print(f"\n[API Call 1]: Generating {num_chapters}-chapter structure for '{subject}'...")
    model = genai.GenerativeModel(MODEL_NAME)
    prompt = f"""
    As a world-class documentary producer, create a {duration_minutes}-minute documentary outline for the subject: '{subject}'.
    The outline must contain exactly {num_chapters} chapters in total.
    Organize these {num_chapters} chapters into {num_parts} thematic parts.
    Each "part" object must have a "title" string and a "chapters" array.
    Each "chapter" object must have only one key: "topic".
    Return your response as a single, valid JSON object with a top-level key "documentary". Do not include any other text.
    Example: {{"documentary": [{{"title": "Part 1 Title", "chapters": [{{"topic": "Chapter 1 Topic"}}]}}]}}
    """
    try:
        response = model.generate_content(prompt)
        match = re.search(r'\{.*\}', response.text, re.DOTALL)
        if not match:
            raise ValueError("No valid JSON object found in the model's response for structure.")
        json_text = match.group(0)
        return json.loads(json_text)["documentary"]
    except (json.JSONDecodeError, KeyError, ValueError, Exception) as e:
        print(f"\n--- ERROR: Failed to generate or parse the documentary structure ---", file=sys.stderr)
        print(f"Error details: {e}", file=sys.stderr)
        print(f"Model Response Text: {response.text if 'response' in locals() else 'No response from model.'}", file=sys.stderr)
        sys.exit(1)

def _get_content_for_part_from_llm(subject: str, part_title: str, chapters: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Generates the narration content for all chapters within a single part."""
    word_count_per_chapter = 3 * 150
    chapter_topics = [c['topic'] for c in chapters]

    model = genai.GenerativeModel(MODEL_NAME)
    prompt = f"""
    As a world-class documentary scriptwriter, write the narration for several chapters of a documentary about '{subject}'.
    The documentary part is titled: "{part_title}".
    The chapters to write for are: {json.dumps(chapter_topics)}.

    Return a single, valid JSON object. The top-level key should be "chapters", which is an array.
    Each object in the "chapters" array must correspond to the requested topics and contain a "narration" object.
    The "narration" object must have three string keys: "hook", "body" (approx {word_count_per_chapter} words), and "detail".

    The tone must be engaging, professional, and factually accurate.
    Do not include any text outside the main JSON object.
    """
    try:
        response = model.generate_content(prompt)
        match = re.search(r'\{.*\}', response.text, re.DOTALL)
        if not match:
            raise ValueError("No valid JSON object found in the model's response for content.")
        json_text = match.group(0)
        return json.loads(json_text)["chapters"]
    except (json.JSONDecodeError, KeyError, ValueError, Exception) as e:
        print(f"\n--- ERROR: Failed to generate content for part '{part_title}' ---", file=sys.stderr)
        print(f"Error details: {e}", file=sys.stderr)
        print(f"Model Response Text: {response.text if 'response' in locals() else 'No response from model.'}", file=sys.stderr)
        # Return empty data so the script can continue if possible
        return [{"narration": {"hook": "Error.", "body": "Error.", "detail": "Error."}} for _ in chapters]

def generate_documentary_script(subject: str, duration_minutes: int):
    """Generates the full documentary script and saves it to a file."""
    
    global DOCUMENTARY_TITLE
    DOCUMENTARY_TITLE = f"{subject} - A {duration_minutes}-Minute Documentary"
    
    # 1. Get the structure first
    documentary_structure = _get_structure_from_llm(subject, duration_minutes)

    # 2. Iterate through parts to get content in batches
    for part in tqdm(documentary_structure, desc="[API Calls] Generating Content for Parts"):
        part_title = part.get('title', 'Untitled Part')
        chapters_to_generate = part.get('chapters', [])
        if not chapters_to_generate:
            continue
        
        generated_content = _get_content_for_part_from_llm(subject, part_title, chapters_to_generate)
        
        # Merge the generated narration back into the main structure
        for i, chapter in enumerate(chapters_to_generate):
            if i < len(generated_content):
                chapter['narration'] = generated_content[i].get('narration', {})
    
    output_filename = "documentary_script.md"
    print(f"\nAPI calls complete. Formatting and saving script to '{output_filename}'...")
    
    try:
        with open(output_filename, 'w', encoding='utf-8') as f:
            f.write(f"# {DOCUMENTARY_TITLE}\n\n")
            f.write(f"## Total Runtime Estimate: {duration_minutes} Minutes\n\n")
            f.write("--- SCRIPT START ---\n\n")

            citation_index = 1
            chapter_number = 1
            all_chapters = [chap for part in documentary_structure for chap in part.get('chapters', [])]
            total_chapters = len(all_chapters)

            for part_idx, part in enumerate(tqdm(documentary_structure, desc="[Formatting] Writing Script File")):
                # Use the title from the LLM-generated structure
                f.write(f"# {part.get('title', 'PART UNTITLED')}\n\n")
                
                for chap_idx, chapter in enumerate(part.get('chapters', [])):
                    topic = chapter.get('topic', 'Untitled Topic')
                    narration = chapter.get('narration', {})
                    
                    # Build the script content for this chapter
                    script_content = f"## {chapter_number}. {topic} (3:00)\n\n"
                    script_content += f"[[TONE: engaging]]\n{narration.get('hook', '')}\n\n"
                    script_content += f"[[VISUAL CUE 1 - TIME 0:45: Archival footage or stylized animation depicting the genesis of '{subject}'.]]\n\n"
                    script_content += f"[[TONE: urgent]]\n{narration.get('body', '')}\n\n"
                    script_content += f"[[VISUAL CUE 2 - TIME 1:45: A map or infographic illustrating key developments related to '{subject}'.]]\n\n"
                    script_content += f"[[TONE: reflective]]\n{narration.get('detail', '')}\n\n"
                    script_content += f"[[VISUAL CUE 3 - TIME 2:30: Close-up on a key document, artifact, or photograph from the era, with a specific detail highlighted.]]\n\n"

                    # Use a concise, natural-sounding transition that doesn't include the long chapter title.
                    script_content += f"[[TRANSITION]]\nThis set the stage for the next chapter in this unfolding saga, where we will explore the consequences and triumphs that followed.\n"

                    # Simulate Citation Replacement
                    script_content, new_citations = re.subn(r'\[Source \d+\]', lambda m: f'[Ref {citation_index + m.start()//100}]', script_content)
                    citation_index += new_citations

                    f.write(script_content)
                    f.write("\n\n---\n\n")
                    chapter_number += 1

            f.write("--- SCRIPT END ---\n\n")

            # Append Simulated Bibliography/Citations Section
            f.write("## Appendix: Bibliography and Suggested Sources (Simulated)\n\n")
            f.write("Note: These are placeholders. Real citations (URLs, Titles, Authors) would be generated by the Gemini model using its Google Search grounding tool.\n\n")
            for i in range(1, citation_index):
                # Using a generic placeholder URL for simulation
                f.write(f"[Ref {i}]: [Source Title Placeholder {i}] - https://www.citation-source.com/details-{i}\n")
            print(f"\nSUCCESS! The full {duration_minutes}-minute script has been saved to '{output_filename}'.")
            print(f"File: {output_filename}")


    except Exception as e:
        print(f"An error occurred during script generation: {e}", file=sys.stderr)

if __name__ == "__main__":
    import argparse

    # 1. Check for API Key
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("-" * 60, file=sys.stderr)
        print("CRITICAL ERROR: The 'GEMINI_API_KEY' environment variable is not set.", file=sys.stderr)
        print("Please get an API key from Google AI Studio and set it:", file=sys.stderr)
        print("  - For Linux/macOS: export GEMINI_API_KEY='YOUR_API_KEY'", file=sys.stderr)
        print("  - For Windows: set GEMINI_API_KEY=YOUR_API_KEY", file=sys.stderr)
        print("-" * 60, file=sys.stderr)
        sys.exit(1)
    
    genai.configure(api_key=api_key)

    parser = argparse.ArgumentParser(description="Generate a documentary script on any subject.")
    parser.add_argument("subject", type=str, nargs='?', default=None, help="The subject of the documentary (e.g., 'The History of Whaling').")
    parser.add_argument("-d", "--duration", type=int, choices=[5, 10, 20, 30, 60], default=60, help="The desired duration of the documentary in minutes. Defaults to 60.")
    args = parser.parse_args()

    subject = args.subject
    if not subject:
        subject = input(f"Please enter the subject for the {args.duration}-minute documentary: ")
        if not subject:
            subject = "The Great Pyramids of Giza"
            print(f"No subject entered. Using default: '{subject}'")

    generate_documentary_script(subject, args.duration)
