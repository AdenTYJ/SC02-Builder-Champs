import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
import base64
import pathlib

load_dotenv()

client = genai.Client(
    api_key=os.environ["GEMINI_API_KEY"]
)

# I kinda just used the original example for this, but I think we are discussing about the brainwaves thingy
# Just use this as an example for Gemini lol, all the code is referenced from Gemini's official documentation

# Input Prompt Here
prompt = "Tell me whats the best recovery after a leg day workout?"

myFile = pathlib.Path("Files/Week_4_Cohort_Electrochemistry_Instructor Version.pdf")

# Prompt Engineering
system_instructions = (
    'Give me a brief recap before you quiz me.'
    "See the file and quiz me."
)

#Model Parameters
def generate_LLM():

    output = client.interactions.create(
        system_instruction=system_instructions,
        model="gemini-3.5-flash",
        input= [{"type": "text", "text": prompt},   
                {"type": "document", "data": base64.b64encode(myFile.read_bytes()).decode('utf-8'), "mime_type": "application/pdf"}],
        generation_config={"thinking_level": "low"}, 
        stream=True
        )

    for event in output:
        if event.event_type == "step.delta":
            if event.delta.type == "text":
                print(event.delta.text, end="", flush=True)

    # print(output)

if __name__ == "__main__":
    generate_LLM()