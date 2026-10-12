import asyncio
import os
import random

from dotenv import dotenv_values


env_vars = dotenv_values(".env")
AssistantVoice = env_vars.get("AssistantVoice") or "en-US-JennyNeural"
TTS_TIMEOUT_SECONDS = 30
SPEECH_FILE = os.path.join("Data", "speech.mp3")


def RemoveEmojis(text):
    return str(text).encode("ascii", "ignore").decode("ascii")


async def TextToAudioFile(text) -> bool:
    if os.path.exists(SPEECH_FILE):
        os.remove(SPEECH_FILE)

    try:
        # Keep this import lazy so Main_1.py can start even if TTS has an issue.
        import edge_tts

        communicate = edge_tts.Communicate(
            text,
            AssistantVoice,
            pitch="+3Hz",
            rate="+13%",
        )
        await asyncio.wait_for(
            communicate.save(SPEECH_FILE),
            timeout=TTS_TIMEOUT_SECONDS,
        )
        return True
    except asyncio.TimeoutError:
        print(f"TTS generation timed out after {TTS_TIMEOUT_SECONDS} seconds.")
        return False
    except Exception as e:
        print(f"TTS generation failed: {e}")
        return False


def TTS(Text, func=lambda r=None: True):
    try:
        Text = RemoveEmojis(Text)

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        audio_created = loop.run_until_complete(TextToAudioFile(Text))
        loop.close()

        if not audio_created:
            return False

        # Keep pygame lazy too, so importing this module does not initialize audio.
        import pygame

        if not pygame.mixer.get_init():
            pygame.mixer.init()

        if os.path.exists(SPEECH_FILE):
            pygame.mixer.music.load(SPEECH_FILE)
            pygame.mixer.music.play()

            while pygame.mixer.music.get_busy():
                if not func():
                    break
                pygame.time.Clock().tick(10)

            return True

        print("Error: Speech file not found.")
        return False

    except Exception as e:
        print(f"Error in TTS: {e}")
        return False

    finally:
        try:
            func(False)
            try:
                import pygame

                if pygame.mixer.get_init():
                    pygame.mixer.music.stop()
                    pygame.mixer.quit()
            except Exception:
                pass
        except Exception as e:
            print(f"Error in finally block: {e}")


def TextTOSpeech(Text, func=lambda r=None: True):
    Text = RemoveEmojis(Text)
    Data = str(Text).split(".")

    responses = [
        "The rest of the text is now on the chat screen sir, please check it.",
        "The rest of the answer is now on the chat screen sir.",
        "Sir, please look at the chat screen, the rest of the answer is there.",
        "You'll find the complete answer on the chat screen sir.",
        "Sir, look at the chat screen for the complete answer.",
    ]

    if len(Data) > 6 and len(Text) >= 600:
        return TTS(". ".join(Text.split(".")[:4]) + ". " + random.choice(responses), func)

    return TTS(Text, func)


if __name__ == "__main__":
    while True:
        user_input = input("Enter the text (type 'exit' to quit): ")
        if user_input.lower() == "exit":
            break
        TextTOSpeech(user_input)
