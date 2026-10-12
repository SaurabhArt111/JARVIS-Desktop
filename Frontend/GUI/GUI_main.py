import os
import random
import psutil
import sys
from dotenv import dotenv_values, set_key
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QIcon
from PIL import Image
import logging
import json
import asyncio
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
import Frontend.GUI.GUI as GUI

# Define paths
current_dir = os.getcwd()
TempDirPath = os.path.join(current_dir, "Frontend", "Files")
GraphicsDirPath = os.path.join(current_dir, "Frontend", "Graphics")

# Ensure directories exist
os.makedirs(TempDirPath, exist_ok=True)
os.makedirs(GraphicsDirPath, exist_ok=True)

# Helper Functions
def AppIcon():
    """Return path to application icon"""
    icon_path = os.path.join(GraphicsDirPath, "Jarvis.png")
    return icon_path

def RefreshAssistantName():
    """Reload assistant name from .env file"""
    env_vars = dotenv_values(".env")
    return env_vars.get("Assistantname", "Assistant")

def AnswerModifier(Answer):
    """Clean up answer text by removing empty lines"""
    lines = Answer.split('\n')
    non_empty_lines = [line for line in lines if line.strip()]
    modified_answer = '\n'.join(non_empty_lines)
    return modified_answer

def QueryModifier(Query):
    """Format query with proper punctuation"""
    new_query = Query.lower().strip()
    query_words = new_query.split()
    question_words = ["how", "what", "who", "where", "when", "why", "which", "whose", "whom", "can you", "what's", "where's", "how's"]

    if any(word + " " in new_query for word in question_words):
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "?"
        else:
            new_query += "?"
    else:
        if query_words[-1][-1] in ['.', '?', '!']:
            new_query = new_query[:-1] + "."
        else:
            new_query += "."

    return new_query.capitalize()

def SetMicrophoneStatus(Command):
    """Write microphone status to file"""
    with open(os.path.join(TempDirPath, "Mic.data"), "w", encoding='utf-8') as file:
        file.write(Command) 

def GetMicrophoneStatus():
    """Read microphone status from file"""
    try:
        with open(os.path.join(TempDirPath, "Mic.data"), "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return "False"

def SetAssistantStatus(Status):
    """Write assistant status to file"""
    with open(os.path.join(TempDirPath, "Status.data"), "w", encoding='utf-8') as file:
        file.write(Status)

def GetAssistantStatus():
    """Read assistant status from file"""
    try:
        with open(os.path.join(TempDirPath, "Status.data"), "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return "Status: Unknown"

def MicButtonInitialed():
    """Set microphone status to False (initiated)"""
    SetMicrophoneStatus("False")

def MicButtonClosed():
    """Set microphone status to True (closed)"""
    SetMicrophoneStatus("True")

def GraphicsDirectoryPath(Filename):
    """Get full path to file in Graphics directory"""
    Path = os.path.join(GraphicsDirPath, Filename)
    return Path

def TempDirectoryPath(Filename):
    """Get full path to file in Temp directory"""
    Path = os.path.join(TempDirPath, Filename)
    return Path

def ShowTextToScreen(Text):
    """Write text to responses file"""
    with open(os.path.join(TempDirPath, "Responses.data"), "w", encoding='utf-8') as file:
        file.write(Text)
        
def SaveSettings(settings_data):
    """Save settings to .env file"""
    env_path = ".env"

    # Read existing variables
    existing_env = dotenv_values(env_path)

    # Update only changed values
    new_env = {
        **existing_env,
        "Assistantname": settings_data.get("assistant_name", existing_env.get("Assistantname", "")),
        "Username": settings_data.get("username", existing_env.get("Username", "")),
        "GroqAPIKey": settings_data.get("groq_api_key", existing_env.get("GroqAPIKey", "")),
        "ModelName": settings_data.get("model_name", existing_env.get("ModelName", "gemma2-9b-it")),
        "Theme": settings_data.get("theme", existing_env.get("Theme", "Dark Blue")),
        "FontSize": settings_data.get("font_size", existing_env.get("FontSize", "Medium")),
        "SoundNotifications": "On" if settings_data.get("sound_notifications", True) else "Off",
    }

    # Write updated values to .env
    with open(env_path, "w", encoding="utf-8") as file:
        for key, value in new_env.items():
            file.write(f"{key}={value}\n")
    
    return True

def LoadMessages():
    """Load conversation messages from file"""
    try:
        with open(TempDirectoryPath('Responses.data'), "r", encoding="utf-8") as file:
            content = file.read()
            
            if content and content.strip():
                # Parse the conversation
                username = dotenv_values(".env").get("Username", "User")
                assistantname = RefreshAssistantName()
                
                # Parse messages from the content
                lines = content.split('\n')
                new_messages = []
                
                current_speaker = None
                current_message = []
                
                # Process all lines to extract messages
                for line in lines:
                    line = line.strip()
                    if not line:
                        # Add a blank line to the current message if we're in the middle of one
                        if current_speaker and current_message:
                            current_message.append("")
                        continue
                        
                    # More flexible check for user messages with different formats and spacings
                    if (line.startswith(f"{username} :") or 
                        line.startswith(f"{username}:") or 
                        line.startswith(f"{username.strip()} :") or
                        line.startswith(f"{username.strip()}:") or
                        line.startswith("User :") or 
                        line.startswith("User:")):
                        
                        # If we had a previous message, add it
                        if current_speaker and current_message:
                            new_messages.append((current_speaker, '\n'.join(current_message)))
                            
                        # Start new user message
                        current_speaker = "User"
                        # Handle different colon formats
                        if ":" in line:
                            # Get everything after the first colon
                            current_message = [line.split(":", 1)[1].strip()]
                        else:
                            current_message = [line.strip()]
                    
                    # More flexible check for assistant messages with different formats and spacings
                    elif (line.startswith(f"{assistantname} :") or 
                          line.startswith(f"{assistantname}:") or
                          line.startswith(f"{assistantname.strip()} :") or
                          line.startswith(f"{assistantname.strip()}:") or
                          line.startswith("Assistant :") or
                          line.startswith("Assistant:")):
                          
                        # If we had a previous message, add it
                        if current_speaker and current_message:
                            new_messages.append((current_speaker, '\n'.join(current_message)))
                            
                        # Start new assistant message
                        current_speaker = "Assistant"
                        # Handle different colon formats
                        if ":" in line:
                            # Get everything after the first colon
                            current_message = [line.split(":", 1)[1].strip()]
                        else:
                            current_message = [line.strip()]
                    
                    else:
                        # Continue previous message
                        if current_speaker:
                            current_message.append(line)
                
                # Add the last message if any
                if current_speaker and current_message:
                    new_messages.append((current_speaker, '\n'.join(current_message)))
                
                return new_messages
                
    except FileNotFoundError:
        logging.error("Responses.data file not found. Please ensure the file exists at the specified path.")
    except json.JSONDecodeError:
        logging.error("Error decoding JSON from Responses.data. Please check the file format.")
    except Exception as e:
        logging.error(f"Unexpected error loading messages: {e}")
    
    return []

def GetCPUUsage():
    """Get CPU usage percentage"""
    return psutil.cpu_percent()

def GetRAMUsage():
    """Get RAM usage details"""
    memory = psutil.virtual_memory()
    return {
        "percent": memory.percent,
        "used": memory.used,
        "total": memory.total
    }

def GetNetworkUsage():
    """Get current network stats"""
    return psutil.net_io_counters()

def GraphicalUserInterface():
    """Main entry point for the GUI application"""
    app = QApplication(sys.argv)
    
    # Create directories if they don't exist
    os.makedirs(TempDirPath, exist_ok=True)
    os.makedirs(GraphicsDirPath, exist_ok=True)

    # Create and show the main window
    window = GUI.MainWindow()
    window.show()

    # Start the event loop
    app.exec_()

if __name__ == "__main__":
    GraphicalUserInterface() 