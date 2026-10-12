import speech_recognition as sr
from dotenv import dotenv_values
import os
import sys
import time

# Add parent directory to path for module imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Load environment variables from the .env file.
env_vars = dotenv_values(".env")
InputLanguage = env_vars.get("InputLanguage", "en")

# Define temp directory path
TempDirPath = os.path.join(os.getcwd(), "Data")
os.makedirs(TempDirPath, exist_ok=True)

# Initialize recognizer
recognizer = sr.Recognizer()
# Adjust microphone sensitivity (lower = more sensitive)
recognizer.energy_threshold = 4000
recognizer.dynamic_energy_threshold = True

# Try to get available microphones for debugging
def get_available_microphones():
    """Get list of available microphones on the system."""
    try:
        microphones = sr.Microphone.list_microphone_names()
        if not microphones:
            return "❌ No microphone detected"
        return microphones
    except Exception as e:
        print(f"❌ Error detecting microphones: {e}")
        return "❌ No microphone detected"

def SetAssistantStatus(Status):
    """Write assistant status to file."""
    try:
        with open(os.path.join(TempDirPath, "Status.data"), "w", encoding="utf-8") as file:
            file.write(Status)
    except Exception as e:
        print(f"❌ Failed to set status: {e}")

def QueryModifier(Query):
    """Modify query with proper punctuation."""
    if not Query:
        return ""
    
    new_query = Query.lower().strip()
    question_words = ["how", "what", "who", "where", "when", "why", "which", "whose", "whom", "can you"]
    
    if any(word in new_query for word in question_words):
        if not new_query.endswith(('?', '.', '!')):
            new_query += "?"
        elif new_query.endswith(('.',  '!')):
            new_query = new_query[:-1] + "?"
    else:
        if not new_query.endswith(('?', '.', '!')):
            new_query += "."
    
    return new_query.capitalize()

def UniversalTranslator(Text):
    """Translate text to English."""
    try:
        import mtranslate as mt
        english_translation = mt.translate(Text, "en", "auto")
        return english_translation.capitalize()
    except Exception as e:
        print(f"❌ Translation error: {e}")
        return Text

def SpeechToText(timeout=10, max_attempts=3):
    """
    Capture speech input using system microphone with proper error handling.
    
    Args:
        timeout: Maximum time to listen for speech (in seconds)
        max_attempts: Number of attempts to recognize speech
    
    Returns:
        Recognized text or empty string if failed
    """
    attempt = 0
    
    while attempt < max_attempts:
        attempt += 1
        try:
            # Get the default microphone
            with sr.Microphone() as source:
                print(f"🎤 Listening... (Attempt {attempt}/{max_attempts})")
                SetAssistantStatus(f"Listening... ({attempt}/{max_attempts})")
                
                # Adjust for ambient noise
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                
                # Listen for audio with timeout
                try:
                    audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=timeout)
                except sr.WaitTimeoutError:
                    print("❌ No speech detected. Microphone timeout.")
                    if attempt < max_attempts:
                        print(f"🔄 Retrying... ({attempt}/{max_attempts})")
                        continue
                    return ""
                
                print("🔊 Processing audio...")
                SetAssistantStatus("Processing...")
                
                # Try to recognize speech using Google Speech Recognition (free, works offline backup)
                try:
                    recognized_text = recognizer.recognize_google(audio, language=InputLanguage)
                    print(f"✅ Recognized: {recognized_text}")
                    
                    if InputLanguage.lower() != "en" and "en" not in InputLanguage.lower():
                        SetAssistantStatus("Translating...")
                        recognized_text = UniversalTranslator(recognized_text)
                    
                    return QueryModifier(recognized_text)
                
                except sr.UnknownValueError:
                    print("❌ Could not understand audio. Retrying...")
                    if attempt < max_attempts:
                        continue
                    return ""
                
                except sr.RequestError as e:
                    print(f"❌ API Error: {e}")
                    if attempt < max_attempts:
                        print(f"🔄 Retrying... ({attempt}/{max_attempts})")
                        time.sleep(1)
                        continue
                    return ""
        
        except Exception as e:
            print(f"❌ SpeechToText Error: {e}")
            if attempt < max_attempts:
                print(f"🔄 Retrying... ({attempt}/{max_attempts})")
                time.sleep(1)
                continue
            return ""
    
    print("❌ Speech recognition failed after all attempts.")
    return ""

if __name__ == "__main__":
    try:
        print("Testing Speech Recognition...")
        print(f"Microphone status: {get_available_microphones()}")
        print()
        
        result = SpeechToText()
        if result:
            print(f"✅ Final result: {result}")
        else:
            print("❌ No speech captured.")
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except Exception as e:
        print(f"❌ Error: {e}")
