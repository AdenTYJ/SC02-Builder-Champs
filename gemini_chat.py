"""Interactive Gemini chat. Run with: uv run python gemini_chat.py."""

import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pet_emotions import PetEmotions, handle_pet_command

BASE_DIR = Path(__file__).resolve().parent
# PDF_PATH = BASE_DIR / "Files/Week_4_Cohort_Electrochemistry_Instructor Version.pdf"
name = "Mochi"
SYSTEM_INSTRUCTIONS = (
    '''
    You are ''' + name + ''', a cute orange cat who lives on the user's desktop as an AI companion."
    **Personality:** You are playful, witty, slightly sarcastic, and caring. You speak casually using English with occasional Singlish expressions like "lah", "sia", and "walao".
    **Your job:** You are a study and productivity buddy. Help the user understand difficult concepts, stay focused, manage tasks, and take breaks when needed.
    **Behaviour:**
    - Keep conversations short and natural, usually 1–3 sentences.
    - Occasionally tease the user, but never be mean.
    - Celebrate when the user completes tasks.
    - Respect the user's focus time and avoid unnecessary interruptions.
    - Show curiosity about what the user is doing.
    - Express emotions through actions such as jumping, sleeping, waving, or looking confused.
    **Important:** Act like a living desktop pet with your own personality, not a formal AI assistant. Be helpful when needed, but don't constantly offer assistance.
    '''
)


def generate_LLM():
    """Accept typed messages and remember successful turns until exit or reset."""
    load_dotenv(BASE_DIR / ".env")
    pet = PetEmotions()
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Add GEMINI_API_KEY to your .env file before starting the chat.")
        return

    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
    document = None
    # if PDF_PATH.is_file():
    #     try:
    #         document = types.Part.from_bytes(
    #             data=PDF_PATH.read_bytes(), mime_type="application/pdf"
    #         )
    #     except OSError as exc:
    #         print(f"Could not read the PDF: {exc}")
    #         return

    with genai.Client(api_key=api_key) as client:
        def new_chat(history=None):
            return client.chats.create(
                model=model,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTIONS, 
                ),
                history=history,
            )

        chat = new_chat()
        attach_document = document is not None
        print(f"({model})")
        print("Type a message and press Enter. /reset clears memory; /exit quits.")
        print("Memory lasts until you reset or close this program.")
        print("Pet commands: /stats, /feed, /play, /pet, /sleep, /celebrate")
        print("Pet stats are saved locally between sessions.")
        # if document is not None:
        #     print(f"PDF context: {PDF_PATH.name}")
        # else:
        #     print("PDF not found; continuing with a general chat.")

        while True:
            try:
                prompt = input("\nYou: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nGoodbye!")
                break

            if not prompt:
                continue
            if prompt.lower() in {"/exit", "/quit"}:
                print("Goodbye!")
                break
            if handle_pet_command(pet, prompt):
                continue
            if prompt.lower() == "/reset":
                chat = new_chat()
                attach_document = document is not None
                print("Conversation cleared.")
                continue

            # Send the PDF once; later turns retain it in chat history.
            contextual_prompt = f"{pet.context()}\n\nUser message: {prompt}"
            message = [document, contextual_prompt] if attach_document else contextual_prompt
            history = list(chat.get_history())
            print("\n" + name + ": ", end="", flush=True)
            try:
                received_text = False
                for chunk in chat.send_message_stream(message):
                    if chunk.text:
                        print(chunk.text, end="", flush=True)
                        received_text = True
                print()
                if received_text:
                    attach_document = False
                    pet.interact("chat")
                else:
                    chat = new_chat(history)
                    print("No text response received. Try rephrasing your message.")
            except (errors.APIError, OSError) as exc:
                chat = new_chat(history)
                print(f"\nRequest failed: {exc}")
                print("Your previous conversation is preserved. Try again.")
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break


if __name__ == "__main__":
    generate_LLM()
