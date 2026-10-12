# -*- coding: utf-8 -*-
import os
import sys

# Fix Windows console encoding for emoji support
if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import time
import random
import shutil
import datetime
import traceback
import re
from json import load, dump, JSONDecodeError
from dotenv import dotenv_values
from groq import Groq

# Add parent directory to path for module imports
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Try importing EmojiManager
try:
    from Backend.Emoji import EmojiManager
except ImportError:
    try:
        from Emoji import EmojiManager
    except ImportError:
        print("❌ Error: Could not import EmojiManager. Ensure Emoji.py is in the correct location.")
        class FallbackEmojiManager:
            @staticmethod
            def get_emoji(key):
                emoji_map = {"error": "❌", "success": "✅", "chat": "💬", "time": "⏰"}
                return emoji_map.get(key.lower(), "")
            @staticmethod
            def get_topic_emoji(query):
                return "💬"
            @staticmethod
            def enrich_json_response(json_data, preserve_original=True):
                return json_data
            @staticmethod
            def insert_emoji_in_text(text, emoji=None, emoji_key=None):
                if emoji:
                    return f"{emoji} {text}"
                elif emoji_key:
                    emoji_map = {"error": "❌", "success": "✅", "chat": "💬", "time": "⏰"}
                    emoji = emoji_map.get(emoji_key.lower(), "")
                    if emoji:
                        return f"{emoji} {text}"
                return text
        EmojiManager = FallbackEmojiManager

# Load environment variables
env_vars = dotenv_values(".env")
Username = env_vars.get("Username")
Assistantname = env_vars.get("Assistantname")
GroqAPIKey = env_vars.get("GroqAPIKey")
ModelName = env_vars.get("ModelName", "llama3-70b-8192")

# Initialize Groq client
client = None
if not GroqAPIKey:
    print("❌ GroqAPIKey is missing from .env file.")
else:
    try:
        client = Groq(api_key=GroqAPIKey)
        print(f"✅ Groq client initialized with model: {ModelName}")
    except Exception as e:
        emoji_manager = EmojiManager()
        print(f"{emoji_manager.get_emoji('error')} Failed to initialize Groq API client: {e}")

# Initialize EmojiManager
emoji_manager = EmojiManager()

# System message for chatbot
System = f"""Hello, I am {Username}. You are {Assistantname}, a highly advanced AI capable of performing various tasks.  

*** Rules: ***
- **Minimize comma usage** to improve response speed.
- **Address me as 'Sir'** instead of using my name too often, but not too often.
- **Do not** use "*" / "**" / "asterisk" in responses.
- **Do not** tell the time unless explicitly asked. Always use **12-hour format** when providing time.  
- **Voice-to-text may misinterpret words**; adapt accordingly.  
- Keep responses **concise** and to the point—avoid unnecessary details.  
- Always **reply in English**, even if the input is in another language.  
- **Do not** provide lengthy explanations—keep answers **short** (1-2 lines).  
- Avoid **point-form answers** unless absolutely necessary.
- **Do not use the asterisk (*) symbol** in responses.
- Never provide **personal information** or discuss training data.  
- **Saurabh Surendrakumar Maurya** is your creator—mention only if asked. He is an artist, coder, and he loves to draw paper Drawing.**  
- You can **generate images**, **perform automation tasks**, and **control system functions** (open/close apps, send WhatsApp messages, play media, execute commands, and write content).  
- **Do not** provide **medical, legal, or financial advice**.
- **Use emojis in responses** to make it more engaging and fun.
Let me know if you need further improvements, Sir. 🚀
"""

# System instructions for chatbot
SystemChatBot = [
    {"role": "system", "content": System}
]

# Initialize an empty list to store chat messages
messages = []

# Ensure Data/ChatLog directory exists
os.makedirs("Data/ChatLog", exist_ok=True)

# Ensure ChatLog.json file exists
chatlog_path = r"Data/ChatLog/ChatLog.json"
if not os.path.exists(chatlog_path):
    with open(chatlog_path, "w", encoding="utf-8") as f:
        dump([], f)

# Load initial chat log
with open(chatlog_path, "r", encoding='utf-8') as f:
    messages = load(f)

# Function to get real-time data and time information
def RealtimeInformation():
    current_date_time = datetime.datetime.now()
    return (
        "Please use this real-time information if needed:\n"
        f"Day: {current_date_time.strftime('%A')}\n"
        f"Date: {current_date_time.strftime('%d')}\n"
        f"Month: {current_date_time.strftime('%B')}\n"
        f"Year: {current_date_time.strftime('%Y')}\n"
        f"Time: The Current time is {emoji_manager.get_emoji('time')} {current_date_time.strftime('%I:%M %p')} (HH:MM AM/PM)\n"
    )

# Function to modify chatbot response
def AnswerModifier(Answer):
    if Answer is None:
        return "I didn't get a proper response. Could you please try again?"
    cleaned_answer = re.sub(r'\n\s*\n', '\n', Answer.strip())
    cleaned_answer = re.sub(r"</s>|<br>|<\s>", "", cleaned_answer)
    cleaned_answer = cleaned_answer.replace("*", "").replace("**", "")
    if not cleaned_answer or cleaned_answer.isspace():
        return "I didn't get a proper response. Could you please try again?"
    return cleaned_answer

# Function to safely save chat log
def safe_save_chatlog(data):
    try:
        temp_file = r"Data/ChatLog/ChatLog_temp.json"
        with open(temp_file, "w", encoding='utf-8') as f:
            dump(data, f, indent=4)
        os.replace(temp_file, r"Data/ChatLog/ChatLog.json")
        return True
    except Exception as e:
        print(f"Error saving chat log: {e}")
        traceback.print_exc()
        return False

# Function to process user query and get response
def process_query(user_query):
    try:
        # Validate user query before processing
        if not user_query or not isinstance(user_query, str) or not user_query.strip():
            print(f"{emoji_manager.get_emoji('error')} Invalid user query: query is empty or None")
            return "I didn't catch that. Could you please repeat?"
        
        # Validate client is initialized
        if client is None:
            print(f"{emoji_manager.get_emoji('error')} Groq client not initialized. Check your GroqAPIKey in .env file.")
            return "I'm having trouble connecting to my AI brain. Please check your API configuration."
        
        user_query = user_query.strip()
        messages.append({"role": "user", "content": user_query})
        realtime_info = RealtimeInformation()
        completion = client.chat.completions.create(
            model=ModelName,
            messages=SystemChatBot + [{"role": "system", "content": realtime_info}] + messages,
            temperature=0.7,
            max_tokens=2048,
            top_p=1,
            stream=True,
            stop=None
        )
        response = ""
        start_time = time.time()
        timeout = 30
        for chunk in completion:
            if time.time() - start_time > timeout:
                print(f"{emoji_manager.get_emoji('warning')} Response generation timed out")
                break
            if chunk.choices[0].delta.content is not None:
                response += chunk.choices[0].delta.content
            if chunk.choices[0].finish_reason == "stop":
                break
        response = AnswerModifier(response.strip())
        messages.append({"role": "assistant", "content": response})
        safe_save_chatlog(messages)
        return response
    except Exception as e:
        error_message = f"Error processing query: {str(e)}"
        print(f"{emoji_manager.get_emoji('error')} {error_message}")
        return None

# Main chatbot function
def ChatBot(user_query):
    try:
        topic_emoji = emoji_manager.get_topic_emoji(user_query)
        response = process_query(user_query)
        if not response:
            return f"I couldn't process your request. {emoji_manager.get_emoji('error')}"
        response = emoji_manager.add_emoji_to_response(response, 'default')
        sentences = response.split('.')
        if len(sentences) > 2:
            response = emoji_manager.insert_emoji_in_text(response, emoji_key='information')
        return response
    except Exception as e:
        error_message = f"An error occurred: {str(e)} {emoji_manager.get_emoji('error')}"
        return error_message

# Main Program entry point
if __name__ == "__main__":
    while True:
        try:
            User_input = input("Enter Your Question >>> ")
            if User_input.lower() in ["exit", "quit", "bye"]:
                print("Exiting chatbot. Goodbye!")
                break
            response = ChatBot(User_input)
            print(response)
        except KeyboardInterrupt:
            print("\nExiting chatbot. Goodbye!")
            break
        except Exception as e:
            print(f"{emoji_manager.get_emoji('error')} Unexpected error: {e}")
