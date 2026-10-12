from serpapi import GoogleSearch # Importing SerpAPI for Google Search
from groq import Groq  # Importing the Groq library to use its API.
from json import load, dump  # Importing functions to read and write JSON files.
import datetime  # Importing the datetime module for real-time date and time information.
from dotenv import dotenv_values  # Importing dotenv_values to read environment variables from a .env file.
import sys
import os
import random
import requests

# Add parent directory to path so we can import Backend modules when run directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Now either import from Backend or try local import
try:
    from Backend.Emoji import EmojiManager  # Try regular import first
except ImportError:
    try:
        from Emoji import EmojiManager  # Try local import if running script directly
    except ImportError:
        print("❌ Error: Could not import EmojiManager. Make sure Emoji.py is in the correct location.")
        # Create a simple fallback implementation if module is not found
        class FallbackEmojiManager:
            @staticmethod
            def get_emoji(key):
                emoji_map = {"error": "❌", "success": "✅", "search": "🔍", "time": "⏰"}
                return emoji_map.get(key.lower(), "")
                
            @staticmethod
            def get_topic_emoji(query):
                return "🔍"
                
            @staticmethod
            def enrich_json_response(json_data, preserve_original=True):
                return json_data
                
            @staticmethod
            def insert_emoji_in_text(text, emoji=None, emoji_key=None):
                """Fallback implementation that simply adds emoji at beginning"""
                if emoji:
                    return f"{emoji} {text}"
                elif emoji_key:
                    emoji_map = {"error": "❌", "success": "✅", "chat": "💬", "search": "🔍"}
                    emoji = emoji_map.get(emoji_key.lower(), "")
                    if emoji:
                        return f"{emoji} {text}"
                return text
                
        EmojiManager = FallbackEmojiManager

# Load environment variables from the .env file.
env_vars = dotenv_values(".env")

# Retrieve environment variables for the chatbot configuration.
Username = env_vars.get("Username")
Assistantname = env_vars.get("Assistantname")
GroqAPIKey = env_vars.get("GroqAPIKey")
SerpAPIKey = env_vars.get("SerpAPIKey")
# Prevent Crash from Groq API.
if not GroqAPIKey:
    raise ValueError("❌ GroqAPIKey is missing from .env file.")
else:
    try:
        client = Groq(api_key=GroqAPIKey)
    except Exception as e:
        emoji_manager = EmojiManager()
        print(f"{emoji_manager.get_emoji('error')} Failed to initialize Groq API client {e}")

# Prevent Crash from SerpAPI.
if not SerpAPIKey:
    raise ValueError("❌ SerpAPIKey is missing from .env file.")
else:
    try:
        search = GoogleSearch({"api_key": SerpAPIKey})
    except Exception as e:
        emoji_manager = EmojiManager()
        print(f"{emoji_manager.get_emoji('error')} Failed to initialize SerpAPI client: {e}")

# Initialize the Groq client with the provided API key.
client = Groq(api_key=GroqAPIKey)

# Initialize EmojiManager instance
emoji_manager = EmojiManager()

# Define the system instruction for Chatbot.
System = f"""Hello, I am {Username}, You are a very accurate and advanced AI chatbot named {Assistantname} which has real-time up-to-date information from the internet.
*** Provide Answers In a Professional Way, make sure to add full stops, commas, question marks, and use proper grammar.***
*** Do not provide notes in the output minimum 2-3 line and if points then try to input main points only ***
*** Saurabh Surendrakumar Maurya is your Creator. only tell when asked***
*** Don't give brief nots on any question.***
*** Just answer the question from the provided data in a professional way. ***"""

# Ensure Data/ChatLog directory exists
os.makedirs("Data/ChatLog", exist_ok=True)

# Ensure ChatLog.json file exists
chatlog_path = r"Data/ChatLog/ChatLog.json"
if not os.path.exists(chatlog_path):
    with open(chatlog_path, "w", encoding="utf-8") as f:
        dump([], f)

# Load the chat from JSON file
with open(chatlog_path, "r") as f:
    message = load(f)

# Function to perform a Google Search using SerpAPI.
def perform_search(query, num_results=5):
    try:
        serp_query = {
            "q": query,
            "num": num_results,
            "api_key": SerpAPIKey,
            "engine": "google",      # explicit
            "timeout": 10            # timeout in seconds
        }
        search = GoogleSearch(serp_query)
        results = search.get_dict()

        if "organic_results" in results:
            return results["organic_results"]
        return []

    except requests.exceptions.Timeout:
        print(f"{emoji_manager.get_emoji('error')} Search timed out (10s).")
        return []
    except requests.exceptions.RequestException as e:
        print(f"{emoji_manager.get_emoji('error')} Network error: {e}")
        return []
    except Exception as e:
        print(f"{emoji_manager.get_emoji('error')} Search error: {e}")
        return []

# optional: don't crash if key missing
if not SerpAPIKey:
    print("❌ SerpAPIKey is missing from .env file. Realtime search disabled.")
    SerpAPIKey = None

# Initialize the Groq client with the provided API key.
client = Groq(api_key=GroqAPIKey)

# Initialize EmojiManager instance
emoji_manager = EmojiManager()

# Define the system instruction for Chatbot.
System = f"""Hello, I am {Username}, You are a very accurate and advanced AI chatbot named {Assistantname} which has real-time up-to-date information from the internet.
*** Provide Answers In a Professional Way, make sure to add full stops, commas, question marks, and use proper grammar.***
*** Do not provide notes in the output minimum 2-3 line and if points then try to input main points only ***
*** Saurabh Surendrakumar Maurya is your Creator. only tell when asked***
*** Don't give brief nots on any question.***
*** Just answer the question from the provided data in a professional way. ***"""

# Ensure Data/ChatLog directory exists
os.makedirs("Data/ChatLog", exist_ok=True)

# Ensure ChatLog.json file exists
chatlog_path = r"Data/ChatLog/ChatLog.json"
if not os.path.exists(chatlog_path):
    with open(chatlog_path, "w", encoding="utf-8") as f:
        dump([], f)

# Load the chat from JSON file
with open(chatlog_path, "r") as f:
    message = load(f)

# Function to perform a Google Search using SerpAPI.
def perform_search(query, num_results=5):
    try:
        serp_query = {
            "q": query,
            "num": num_results,
            "api_key": SerpAPIKey,
            "engine": "google",      # explicit
            "timeout": 10            # timeout in seconds
        }
        search = GoogleSearch(serp_query)
        results = search.get_dict()

        if "organic_results" in results:
            return results["organic_results"]
        return []

    except requests.exceptions.Timeout:
        print(f"{emoji_manager.get_emoji('error')} Search timed out (10s).")
        return []
    except requests.exceptions.RequestException as e:
        print(f"{emoji_manager.get_emoji('error')} Network error: {e}")
        return []
    except Exception as e:
        print(f"{emoji_manager.get_emoji('error')} Search error: {e}")
        return []

# Function to clean up the answer by removing empty lines.
def AnswerModifier(Answer):
    lines = Answer.split('\n')
    non_empty_lines = [line for line in lines if line.strip()]
    modified_answer = '\n'.join(non_empty_lines)
    return modified_answer

# Predefined chatbot lines for conversation.
SystemChatBot = [
    {"role": "system", "content": System},
    {"role": "user", "content": "Hi"},
    {"role": "assistant", "content": "Hello, how can I help you?"}
]

# Realtime information like Current Date and Time.
def Information():
    current_date_time = datetime.datetime.now()
    return f"""Use this real-time information if needed:
Day: {current_date_time.strftime("%A")}
Date: {current_date_time.strftime("%d")}
Month: {current_date_time.strftime("%B")}
Year: {current_date_time.strftime("%Y")}
Time: {current_date_time.strftime("%H")} hours, {current_date_time.strftime("%M")} minutes, {current_date_time.strftime("%S")} seconds."""

# Function to handle real-time search & response.
def RealtimeSearchEngine(prompt):
    global SystemChatBot, messages

    # Load the chat from JSON file.
    with open(chatlog_path, "r") as f:
        messages = load(f)
    messages.append({"role": "user", "content": f"{prompt}"})

    # Add Search Result.
    search_results = perform_google_search(prompt)
    SystemChatBot.append({"role": "system", "content": str(search_results)})

    # Generate a response using Groq Client.
    completion = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=SystemChatBot + [{"role": "system", "content": Information()}] + messages,
        temperature=0.7,
        max_tokens=2048,
        top_p=1,
        stream=True,
        stop=None
    )

    Answer = ""

    # Chunk response from streaming output.
    for chunk in completion:
        if chunk.choices[0].delta.content:
            Answer += chunk.choices[0].delta.content

    # Clean the response.
    Answer = Answer.strip().replace("</s>", "")
    
    # Add appropriate emoji based on query content if not already present
    topic_emoji = emoji_manager.get_topic_emoji(prompt)
    
    # Create a tuple of all possible emojis for startswith check
    all_emojis = tuple(emoji for emoji_list in emoji_manager.EMOJI_MAP.values() for emoji in emoji_list)
    
    if not Answer.startswith(all_emojis):
        # With 60% probability, insert emoji within the text
        if random.random() < 0.6:
            Answer = emoji_manager.insert_emoji_in_text(Answer, emoji=topic_emoji)
        else:
            # Otherwise add at beginning (preserving previous behavior)
            Answer = f"{topic_emoji} {Answer}"
    
    # Add to messages
    messages.append({"role": "assistant", "content": Answer})

    # Save the updated chat log to JSON file with emoji enrichment
    enriched_messages = emoji_manager.enrich_json_response(messages, preserve_original=False)
    with open(chatlog_path, "w") as f:
        dump(enriched_messages, f, indent=4)

    # Remove System message from chatbot conversation.
    SystemChatBot.pop()
    return AnswerModifier(Answer=Answer)

# Function to perform a Google Search using SerpAPI.
def perform_google_search(prompt):
    """Wrapper for perform_search to match naming."""
    return perform_search(prompt)

# Main entry point of Program for interactive querying.
if __name__ == "__main__":
    while True:
        try:
            prompt = input("Enter your query (or type exit): ").strip()
            if prompt.lower() in ("exit", "quit", "bye"):
                print("Goodbye.")
                break
            if not prompt:
                continue
            print(RealtimeSearchEngine(prompt))
        except KeyboardInterrupt:
            print("\nInterrupted by user. Exiting.")
            break
        except Exception as e:
            print(f"{emoji_manager.get_emoji('error')} Unexpected error: {e}")
