from AppOpener import close, open as appopen  # Import functions to open and close apps.
from webbrowser import open as webopen  # Import web browser functionality.
from dotenv import dotenv_values  # Import dotenv to manage environment variables.
from datetime import datetime  # Import datetime for timestamping.
from bs4 import BeautifulSoup  # Import BeautifulSoup for parsing HTML content.
from rich import print  
from groq import Groq  # Import Groq for AI chat functionalities.
import webbrowser  # Import webbrowser for opening URLs.
import requests  # Import requests for making HTTP requests.
import asyncio  # Import asyncio for asynchronous programming.
import keyboard # Import keyboard for simulating keypresses.
import subprocess # Import subprocess for system commands.
import pythoncom # Import pythoncom for system commands.
import ctypes # Import ctypes for system commands.
import wmi # Import wmi for system commands.
import time # Import time for time-related functions.
import pyautogui # Import pyautogui for GUI automation.
import re
import sys
import os
import random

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
                emoji_map = {
                    "error": "❌", "success": "✅", "search": "🔍", "play": "▶️",
                    "camera": "📸", "warning": "⚠️", "record": "⏺️", "write": "✍️"
                }
                return emoji_map.get(key.lower(), "")
                
            @staticmethod
            def enrich_json_response(json_data, preserve_original=True):
                return json_data
                
            @staticmethod
            def insert_emoji_in_text(text, emoji=None, emoji_key=None):
                """Fallback implementation that simply adds emoji at beginning"""
                if emoji:
                    return f"{emoji} {text}"
                elif emoji_key:
                    emoji_map = {"error": "❌", "success": "✅", "chat": "💬", "write": "✍️"}
                    emoji = emoji_map.get(emoji_key.lower(), "")
                    if emoji:
                        return f"{emoji} {text}"
                return text
                
        EmojiManager = FallbackEmojiManager

# Load environment variables from the .env file.
env_vars = dotenv_values(".env")
GroqAPIKey = env_vars.get("GroqAPIKey")
if not GroqAPIKey:
    raise ValueError("❌ GroqAPIKey is missing from .env file.")
else:
    try:
        client = Groq(api_key=GroqAPIKey)
    except Exception as e:
        print(f"{EmojiManager.get_emoji('error')} Failed to initialize Groq API client {e}")

# Define CSS classes for parsing specific elements in HTML content.
classes = ["zCubwf", "hgKEIc", "LTKOO sY7ric", "Z0LcW", "gsrt vk_bk FzvWSb YwPhnf", "pclqee",
           "tw-Data-text tw-text-small tw-ta", "IZ6rdc", "O5uR6d LTKOO", "vLzY6d", "webanswers-webanswers_table__webanswers-table",
           "dDoNo ikb4Bb gsrt", "sXLaOe", "LWkFke", "VQF4g", "qv3Wpe", "kno-rdesc", "SPZz6b"]

# Define a user-agent for making web requests.
useragent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.75 Safari/537.36'

# Groq client with the API key For Content Writing.
client = Groq(api_key=GroqAPIKey)

# Predefined professional responses for user interactions.
professional_responses = [
    "Your satisfaction is my top priority; feel free to reach out if there's anything else I can help you with.",
    "I'm at your service for any additional questions or support you may need—don't hesitate to ask."
]

# List to store chatbot messages.
messages = []

# System message to provide context to the chatbot.
SystemChatBot = [{
    "role": "system", 
    "content": f"Hello, I am {os.getenv('Username', 'User')}. You are a content writer."
}]

# Function to perform a Google search.
def GoogleSearch(Topic):
    try:
        from pywhatkit import search
    except Exception as e:
        print(f"{EmojiManager.get_emoji('error')} pywhatkit unavailable: {e}")
        return False
    try:
        search(Topic)
        print(f"{EmojiManager.get_emoji('search')} Searching on Google '{Topic}' Sir")
        return True
    except Exception as e:
        print(f"{EmojiManager.get_emoji('error')} GoogleSearch failed: {e}")
        return False 

# Function to generate content using the AI chatbot.
def Content(Topic):
    
    def ContentWriterAI(prompt):
        messages.append({"role": "user", "content": prompt})

        completion = client.chat.completions.create(
            model="llama3-70b-8192",
            messages=SystemChatBot + messages,
            max_tokens=2048,
            temperature=0.7,
            top_p=1,
            stream=True
        )

        Answer = ""
        for chunk in completion:
            content_piece = getattr(chunk.choices[0].delta, "content", "")
            if content_piece:
                Answer += content_piece

        Answer = Answer.replace(r"<\s>", "")  # fix invalid escape (or use raw string)
        
        # Add appropriate emoji
        if not Answer.startswith(tuple(EmojiManager.EMOJI_MAP.values())):
            write_emoji = EmojiManager.get_emoji("write")
            # With 60% probability, insert emoji within the text
            if random.random() < 0.6:
                Answer = EmojiManager.insert_emoji_in_text(Answer, emoji=write_emoji)
            else:
                # Otherwise add at beginning (preserving previous behavior)
                Answer = f"{write_emoji} {Answer}"
            
        messages.append({"role": "assistant", "content": Answer})
        print(f"{EmojiManager.get_emoji('success')} Content generated for '{prompt}' Completed Sir.")
        return Answer

    Topic = Topic.replace("Content ", "").strip()  # Ensure proper formatting
    ContentByAI = ContentWriterAI(Topic)

    # Ensure 'Data/Content' directory exists with correct path formatting.
    content_dir = os.path.join(os.getcwd(), "Data", "Content")
    os.makedirs(content_dir, exist_ok=True)

    # Save File in Data/Content.
    cleaned_topic = re.sub(r'[^\w\-]', '_', Topic.lower().strip())

    file_path = os.path.join(content_dir, f"{cleaned_topic}.txt")

    # Save content
    with open(file_path, "w", encoding="utf-8") as file:
        file.write(ContentByAI)

    # Open file in Notepad
    subprocess.Popen(["notepad.exe", file_path])

    return True

# Function to search for a topic on YouTube.
def YouTubeSearch(Topic):
    Url4Search = f"https://www.youtube.com/results?search_query={Topic}"
    webbrowser.open(Url4Search)
    print(f"{EmojiManager.get_emoji('success')} Searching on YouTube '{Topic}' Sir.")
    return True

# Function to play a video on YouTube.
def PlayYouTube(query):
    try:
        from pywhatkit import playonyt
    except Exception as e:
        print(f"{EmojiManager.get_emoji('error')} pywhatkit unavailable: {e}")
        return False
    try:
        playonyt(query)
        print(f"{EmojiManager.get_emoji('play')} Playing '{query}' Sir")
        return True
    except Exception as e:
        print(f"{EmojiManager.get_emoji('error')} PlayYouTube failed: {e}")
        return False

# Function to open application or a relevant webpage.
def OpenApp(app, sess=requests.session()):
    
    try:
        # Try opening the app using AppOpener
        appopen(app, match_closest=True, output=True, throw_error=True)  # Attempt to open the app
        print(f"{EmojiManager.get_emoji('success')} '{app}' opened successfully.")
        return True  # Success
        
    except:
        # Perform Search if app not found.
        if not any(char.isalnum() for char in app):
            print(f"{EmojiManager.get_emoji('error')} {app} not Found.")
            return False
        
        search_url = f"https://www.google.com/search?q={app}"  # Search on default browser.
        webopen(search_url)  # Open the search result in default browser.
        print(f"{EmojiManager.get_emoji('success')} Opening relevent webpage.")
        return None
    
# Function to close an application.
def CloseApp(app):

    if "chrome" in app:
        pass  # Skip if the app is Chrome then don't close it.
    else:
        try:
            close(app, match_closest=True, output=True, throw_error=True)  # Attempt to close the app.
            print(f"{EmojiManager.get_emoji('success')} '{app}' closed successfully.")
            return True  # Indicate success.
        except:
            print(f"{EmojiManager.get_emoji('error')} Error while closing '{app}'.")
            return False  # Indicate failure.

# Function to execute system-related commands.
def System(command):
    # Mute / Unmute Toggle
    def mute_unmute():
        """Mute or Unmute the volume"""
        keyboard.press_and_release("volume_mute")

    # Volume Increase
    def volume_up():
        """Increase volume"""
        for _ in range(5):  
            ctypes.windll.user32.keybd_event(0xAF, 0, 0, 0)
            time.sleep(0.1)

    # Volume Decrease
    def volume_down():
        """Decrease volume"""
        for _ in range(5):
            ctypes.windll.user32.keybd_event(0xAE, 0, 0, 0)
            time.sleep(0.1)

    # Brightness Increase
    def brightness_up():
        """Increase brightness"""
        pythoncom.CoInitialize()
        c = wmi.WMI(namespace="wmi")
        methods = c.WmiMonitorBrightnessMethods()[0]
        current_brightness = c.WmiMonitorBrightness()[0].CurrentBrightness
        new_brightness = min(current_brightness + 10, 100)
        methods.WmiSetBrightness(new_brightness, 0)

    # Brightness Decrease
    def brightness_down():
        """Decrease brightness"""
        pythoncom.CoInitialize()
        c = wmi.WMI(namespace="wmi")
        methods = c.WmiMonitorBrightnessMethods()[0]
        current_brightness = c.WmiMonitorBrightness()[0].CurrentBrightness
        new_brightness = max(current_brightness - 10, 0)
        methods.WmiSetBrightness(new_brightness, 0)
        
    # Bluetooth Toggle
    def bluetooth_toggle():
        """Toggle Bluetooth settings"""
        os.system("start ms-settings:bluetooth")

    # Battery status
    def battery_status():
        """battery percentage, charging, battery status"""
        os.system("powercfg /batteryreport /output data/battery-report.html && start data/battery-report.html")

    # Cast Screen
    def cast_screen():
        """Open Cast screen"""
        keyboard.press_and_release("win + k")

    # Project Screen
    def project_screen():
        """Open Project screen"""
        keyboard.press_and_release("win + p")

    # Nearby Share Toggle
    def nearby_share_toggle():
        """Open Nearby Share settings"""
        os.system("start ms-settings:sharedexperiences")

    # Function for FullScreen.
    def FullScreen():
        """FullScreen it"""
        time.sleep(0.5)
        pyautogui.hotkey("F11")  # Press F11 to toggle fullscreen mode.
    
    # ScreenShort Function using ctypes.
    def take_screenshot():
        """Take a screenshot using Windows' built-in function (Win + PrintScreen)."""
        ctypes.windll.user32.keybd_event(0x5B, 0, 0, 0)  # Press Win key
        ctypes.windll.user32.keybd_event(0x2C, 0, 0, 0)  # Press PrintScreen
        ctypes.windll.user32.keybd_event(0x2C, 0, 2, 0)  # Release PrintScreen
        ctypes.windll.user32.keybd_event(0x5B, 0, 2, 0)  # Release Win key
        print(f"{EmojiManager.get_emoji('camera')} Screenshot saved to '~\\Pictures\\Screenshots' in main disk")

    # ScreeRecoding with ffmpeg.
    def record_screen(duration=10, output_file="screen_record.mp4"):
        """Record screen using FFmpeg with high quality settings."""
        output_path = os.path.expanduser(f"~/Videos/Screen Recordings/{output_file}")
        command = (
            f'ffmpeg -y -f gdigrab -framerate 60 -video_size 1920x1080 -i desktop '
            f'-c:v libx264 -preset ultrafast -t {duration} "{output_path}"'
        )
        print(f"{EmojiManager.get_emoji('record')} Recording screen for {duration} seconds... (Saved as {output_path})")
        command = [
            "ffmpeg", "-y", "-f", "gdigrab", "-framerate", "60", "-video_size", "1920x1080",
            "-i", "desktop", "-c:v", "libx264", "-preset", "ultrafast", "-t", str(duration),
            output_path
        ]
        subprocess.run(command)  # No need for `shell=True`

    # Convert command to lowercase and strip spaces
    command = command.lower().strip()

    # Voice Command to execute system tasks
    actions = {
        "mute": mute_unmute, "volume mute": mute_unmute, "mute volume": mute_unmute, # Mute / Unmute
        "unmute": mute_unmute, "volume unmute": mute_unmute, "unmute volume": mute_unmute, # Mute / Unmute
        "volume up": volume_up, "increase volume": volume_up, "volume increase": volume_up, # Volume Increase
        "volume down": volume_down, "decrease volume": volume_down, "volume decrease": volume_down, # Volume Decrease
        "bluetooth": bluetooth_toggle, "turn on bluetooth": bluetooth_toggle, "turn off bluetooth": bluetooth_toggle, # Bluetooth Toggle
        "brightness up": brightness_up, "increase brightness": brightness_up, "brightness increase": brightness_up, # Brightness Increase
        "brightness down": brightness_down, "decrease brightness": brightness_down, "brightness decrease": brightness_down, # Brightness Decrease
        "battery percentage": battery_status, "battery status": battery_status, "battery": battery_status, # Battery Status
        "cast": cast_screen, "cast screen": cast_screen, "turn on screen cast": cast_screen, # Cast Screen
        "project": project_screen, "project screen": project_screen, # Project Screen
        "nearby share": nearby_share_toggle, "turn on nearby share": nearby_share_toggle, # Nearby Share Toggle
        "full screen": FullScreen, "exit full screen": FullScreen, "fullscreen it": FullScreen, # Full Screen
        "take screenshot": take_screenshot, "take screen shot": take_screenshot, "screen shot": take_screenshot, # ScreenShort
        "start screen recording": record_screen, "record screen": record_screen, "record this": record_screen # Screen Recording
    }

    # Execute command if valid
    if command in actions:
        actions[command]()
        print(f"{EmojiManager.get_emoji('success')} Executin system command {command} Sir.")
    else:
        print(f"{EmojiManager.get_emoji('error')} Fail system command {command} Sir.")
    return None

# Asynchronous function to execute user command.
async def TranslateAndExecute(commands: list[str]):

    funcs = []
    
    for command in commands:

        if command.startswith("open "):
            if "open it" in command:
                pass
            if "open file" == command:
                pass
            else:
                fun = asyncio.to_thread(OpenApp, command.removeprefix("open"))
                funcs.append(fun)

        elif command.startswith("general "): # Handle  General commands.
            pass

        elif command.startswith("realtime "): # Handle Realtime commands.
            pass

        elif command.startswith("close "): # Handle Close commands.
            fun = asyncio.to_thread(CloseApp, command.removeprefix("close"))
            funcs.append(fun)

        elif command.startswith("play "): # Handle Play commands.
            fun = asyncio.to_thread(PlayYouTube, command.removeprefix("play "))
            funcs.append(fun)

        elif command.startswith("content "): # Handle Content commands.
            fun= asyncio.to_thread(Content, command.removeprefix("content "))
            funcs.append(fun)

        elif command.startswith("google search "):  # Handle Google search commands.
            fun = asyncio.to_thread(GoogleSearch, command.removeprefix("google search "))  # Schedule Google search.
            funcs.append(fun)

        elif command.startswith("youtube search "):  # Handle YouTube search commands.
            fun = asyncio.to_thread(YouTubeSearch, command.removeprefix("youtube search "))  # Schedule YouTube search.
            funcs.append(fun)

        elif command.startswith("system "):  # Handle system commands.
            fun = asyncio.to_thread(System, command.removeprefix("system "))  # Schedule system command.
            funcs.append(fun)

        else:
            print(f"{EmojiManager.get_emoji('warning')} No Function Found. For {command}")  # Print an error for unrecognized commands.

    results = await asyncio.gather(*funcs)

    for result in results:
        if isinstance(result, str):
            yield result
        else:
            yield result

# Asynchoronous function to automate command.
async def Automation(commands: list[str]):

    async for result in TranslateAndExecute(commands):
        pass

    return True

if __name__ == "__main__":
    try:
        asyncio.run(Automation([ "open steam", "play faded song" ]))  # Executable automation script.
    except Exception as e:
        print(f"{EmojiManager.get_emoji('error')} Unexpected error: {e}")
