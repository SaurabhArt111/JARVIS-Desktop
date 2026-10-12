# -*- coding: utf-8 -*-
import os
import sys

# Fix Windows console encoding for emoji support
if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from Frontend.GUI.GUI_main import (GraphicalUserInterface, SetAssistantStatus, ShowTextToScreen, TempDirectoryPath, 
                          SetMicrophoneStatus, AnswerModifier, QueryModifier, GetMicrophoneStatus, GetAssistantStatus)
from Backend.Model import FirstLayerDMM
from Backend.WhatsappMessage import send_whatsapp_message
from Backend.TelegramMessage import send_telegram_message
from Backend.RealtimeSearchEngine import RealtimeSearchEngine
from Backend.Automation import Automation
from Backend.SpeechToText import SpeechToText
from Backend.Chatbot import ChatBot
from Backend.TextToSpeech import TextTOSpeech as TextToSpeech
from Backend.Emoji import EmojiManager
from dotenv import dotenv_values
from asyncio import run
from time import sleep
import subprocess
import threading
import asyncio
import time
import json
import os

env_vars = dotenv_values(".env")
Username = env_vars.get("Username")
Assistantname = env_vars.get("Assistantname")

# Defaut Message in chat section.
DefaultMessage = f'''
{Assistantname} : Welcome {Username}. I'm {Assistantname}?
{Username} : Hello {Assistantname}, Tell me about you?'''
subprocesses = []

# Functions for Automation.
Functions = ["open", "close", "play", "system", "content", "extract text", 
             "google search", "reminder", "youtube search", 
             "send message to", "telegram to", "whatsapp to"]

# Function to show default chat if no chats are available.
def ShowDefaultChatIfNoChats():
    File = open(r'Data\ChatLog\ChatLog.json', "r", encoding='utf-8')
    if len(File.read()) < 5:
        with open(TempDirectoryPath('Database.data'), 'w', encoding='utf-8') as file:
            file.write("")
        with open(TempDirectoryPath('Responses.data'), 'w', encoding='utf-8') as file:
            file.write(DefaultMessage)

# Function to read chatlog.json file.
def ReadChatLogJson():
    try:
        with open(os.path.join("Data", "ChatLog", "ChatLog.json"), "r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

# Function to write chatlog.json file.
def ChatLogIntegration():
    json_data = ReadChatLogJson()
    formatted_chatlog = ""
    for entry in json_data:
        if entry["role"] == "user":
            formatted_chatlog += f"User: {entry['content']}\n"
        elif entry["role"] == "assistant":
            formatted_chatlog += f"Assistant: {entry['content']}\n"
    formatted_chatlog = formatted_chatlog.replace("User", Username + " ")
    formatted_chatlog = formatted_chatlog.replace("Assistant", Assistantname + " ")

    with open(TempDirectoryPath('Database.data'), 'w', encoding='utf-8') as file:
        file.write(AnswerModifier(formatted_chatlog))

# Function to Show chat on GUI.
def ShowChatsOnGUI():
    File = open(TempDirectoryPath('Database.data'),"r", encoding='utf-8')
    Data = File.read()
    if len(str(Data)) > 0:
        lines = Data.split('\n')
        result = '\n'.join(lines)
        File.close()
        File = open(TempDirectoryPath('Responses.data'),"w", encoding='utf-8')
        File.write(result)
        File.close()

# Function to run chatbot.
async def optimized_decision(query):
    try:
        SetAssistantStatus("Thinking...")
        query_final = QueryModifier(query.replace("general ", ""))
        
        try:
            # Process response in background without blocking
            response_task = asyncio.create_task(asyncio.to_thread(ChatBot, query_final))
            result = await response_task
            ShowTextToScreen(f"{Assistantname} : {result}")
            speech_text = result.split(" ", 1)[1] if " " in result else result
            asyncio.create_task(asyncio.to_thread(TextToSpeech, speech_text))
            
            return result  # Ensure the result is returned for GUI display
            
        except Exception as e:
            error_message = f"{EmojiManager.get_emoji('error')} Error processing request: {str(e)}"
            ShowTextToScreen(f"{Assistantname} : {error_message}")
            # Run speech in background
            asyncio.create_task(asyncio.to_thread(TextToSpeech, error_message))
            return error_message  # Return error message for GUI display
            
    except Exception as e:
        error_message = f"{EmojiManager.get_emoji('error')} Error in optimized_decision: {str(e)}"
        ShowTextToScreen(f"{Assistantname} : {error_message}")
        # Run speech in background
        asyncio.create_task(asyncio.to_thread(TextToSpeech, error_message))
        return error_message  # Return error message for GUI display

# Function to run Realtime Search Engine.
async def optimized_execution(query):
    try:
        SetAssistantStatus("Searching ... ")

        query_final = QueryModifier(query.replace("realtime ", ""))
        
        try:
            # Process search in background without blocking
            search_task = asyncio.create_task(asyncio.to_thread(RealtimeSearchEngine, query_final))
            result = await search_task
            ShowTextToScreen(f"{Assistantname} : {result}")
            speech_text = result.split(" ", 1)[1] if " " in result else result
            asyncio.create_task(asyncio.to_thread(TextToSpeech, speech_text))
            
            return result
            
        except Exception as e:
            error_message = f"{EmojiManager.get_emoji('error')} Error getting search results: {str(e)}"
            ShowTextToScreen(f"{Assistantname} : {error_message}")
            # Run speech in background
            asyncio.create_task(asyncio.to_thread(TextToSpeech, error_message))
            return error_message
            
    except Exception as e:
        error_message = f"{EmojiManager.get_emoji('error')} Error in optimized_execution: {str(e)}"
        ShowTextToScreen(f"{Assistantname} : {error_message}")
        # Run speech in background
        asyncio.create_task(asyncio.to_thread(TextToSpeech, error_message))
        return error_message

# Function to run automation.
def InitialExecution():
    SetMicrophoneStatus("False")
    ShowTextToScreen("")
    ShowDefaultChatIfNoChats()
    ChatLogIntegration()
    ShowChatsOnGUI()

InitialExecution()

# Function for Automation & Image generation or Other.
def MainExecution():
    TaskExecution = False
    ImageExecution = False
    ImageGenerationQuery = ""

    try:
        SetAssistantStatus("Listening ...")
        Query = SpeechToText()
        
        # Validate that query was captured successfully
        if not Query or not Query.strip():
            SetAssistantStatus("Ready")
            ShowTextToScreen(f"{Assistantname} : I didn't catch that. say again, Sir.")
            return
        
        ShowTextToScreen(f"{Username} : {Query}")
        SetAssistantStatus("Thinking ...")
        
        # Run decision model in a separate thread to avoid blocking
        with threading.RLock():
            Decision = FirstLayerDMM(Query)

        print("")
        print(f"Decision : {Decision}")
        print("")

        G = any([i for i in Decision if i.startswith("general")])
        R = any([i for i in Decision if i.startswith("realtime")])

        # More efficient query merging
        general_queries = [" ".join(i.split()[1:]) for i in Decision if i.startswith("general")]
        realtime_queries = [" ".join(i.split()[1:]) for i in Decision if i.startswith("realtime")]
        Merged_query = " and ".join(general_queries + realtime_queries)

        # Handle image generation queries first (faster path)
        image_queries = [q for q in Decision if "generate " in q]
        if image_queries:
            ImageGenerationQuery = image_queries[0]
            ImageExecution = True

        # Handle automation tasks with early returns for efficiency
        if not TaskExecution:
            for queries in Decision:
                for func in Functions:
                    if queries.startswith(func):
                        # Assistant Response - moved to a dict lookup for better performance
                        AssistantResponse = {
                            "open": f"✅ Opening {queries.split(' ', 1)[1]} Sir.",
                            "close": f"✅ Closing {queries.split(' ', 1)[1]} Sir." if "chrome" not in queries else "❌ Can't close Chrome Sir due to dependencies.",
                            "play": f"▶️ Playing {queries.split(' ', 1)[1]} Sir.",
                            "extract text": f"✍️ Extracting text from Sir.",
                            "system": f"✅ {queries.split(' ', 1)[1]} Sir.",
                            "content": f"✍️ Writing content {queries.split(' ', 1)[1]} Sir.",
                            "reminder": f"⏰ Setting reminder for {queries.split(' ', 1)[1]} Sir.",
                            "google search": f"🔎 Searching on Google for {queries.split(' ', 1)[1]} Sir.",
                            "youtube search": f"🔍 Searching on YouTube for {queries.split(' ', 1)[1]} Sir.",
                            "send message to": "📱 Sending message on WhatsApp Sir.",
                            "whatsapp to": "📱 Sending message on WhatsApp Sir.",
                            "telegram to": "📨 Sending message on Telegram Sir.",
                        }
                        ResponseText = AssistantResponse.get(func, "Executing it Sir.")
                        
                        # First display the response
                        ShowTextToScreen(f"{Assistantname} : {ResponseText}")
                        
                        # Start text-to-speech in separate thread to avoid blocking
                        threading.Thread(target=TextToSpeech, args=(ResponseText,), daemon=True).start()

                        # Whatsapp/Telegram message automation.
                        if func in ["send message to", "whatsapp to", "telegram to"]:
                            query_parts = queries.split(" ", 3)  # More efficient splitting
                            if len(query_parts) >= 4:
                                contact_name = query_parts[2]
                                message = query_parts[3]
                                try:
                                    # Run messaging in a separate thread to avoid blocking
                                    if "whatsapp" in func or func == "send message to":
                                        threading.Thread(target=send_whatsapp_message, 
                                                        args=(contact_name, message), 
                                                        daemon=True).start()
                                    else:
                                        threading.Thread(target=send_telegram_message, 
                                                        args=(contact_name, message), 
                                                        daemon=True).start()
                                        
                                    success_message = f"✅ Message sent to {contact_name} successfully!"
                                    ShowTextToScreen(f"{Assistantname} : {success_message}")
                                except Exception as e:
                                    error_message = f"❌ Error sending message: {str(e)}"
                                    ShowTextToScreen(f"{Assistantname} : {error_message}")
                                    TextToSpeech(error_message)
                            else:
                                error_message = "❓ Sir, please specify a contact and message."
                                ShowTextToScreen(f"{Assistantname} : {error_message}")
                                TextToSpeech(error_message)
                        else:
                            try:
                                # Run automation in a separate thread
                                threading.Thread(target=lambda: asyncio.run(Automation(list(Decision))), 
                                               daemon=True).start()
                            except Exception as e:
                                error_message = f"❌ Error in automation: {str(e)}"
                                ShowTextToScreen(f"{Assistantname} : {error_message}")
                                TextToSpeech(error_message)
                        
                        TaskExecution = True
                        break

        # Image Generation.
        if ImageExecution:
            with open(r"Frontend\Files\ImageGeneration.data", "w") as file:
                file.write(f"{ImageGenerationQuery},True")

            try:
                subprocess.Popen(['python', r'Backend\ImageGeneration.py'], shell=True, start_new_session=True)
                ShowTextToScreen(f"{Assistantname} : 🔄Generating {queries.split(' ', 1)[1]} Sir. Wait for a moment Sir")
                TextToSpeech(f"🔄Generating {queries.split(' ', 1)[1]} Sir. Wait for a moment Sir")

            except Exception as e:
                print(f"❌ Can't generate images: {e}")
                ShowTextToScreen(f"{Assistantname} : ❌Can't generate images Sir.")
                TextToSpeech("❌Can't generate images Sir.")

        # Handle search and chatbot responses
        if not TaskExecution and not ImageExecution:
            if G and R or R:
                try:
                    # Run in event loop
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    loop.run_until_complete(optimized_execution(Merged_query))
                    loop.close()
                except Exception as e:
                    error_message = f"❌ Error in realtime search: {str(e)}"
                    ShowTextToScreen(f"{Assistantname} : {error_message}")
                    TextToSpeech(error_message)
            else:
                for Queries in Decision:
                    # General Chatbot.
                    if "general" in Queries and not TaskExecution:
                        try:
                            # Run in event loop
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)
                            loop.run_until_complete(optimized_decision(Queries))
                            loop.close()
                            TaskExecution = True
                        except Exception as e:
                            error_message = f"❌ Error in chatbot: {str(e)}"
                            ShowTextToScreen(f"{Assistantname} : {error_message}")
                            TextToSpeech(error_message)
                    
                    # Realtime Search Engine.
                    elif "realtime" in Queries and not TaskExecution:
                        try:
                            # Run in event loop
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)
                            loop.run_until_complete(optimized_execution(Queries))
                            loop.close()
                            TaskExecution = True
                        except Exception as e:
                            error_message = f"❌ Error in realtime search: {str(e)}"
                            ShowTextToScreen(f"{Assistantname} : {error_message}")
                            TextToSpeech(error_message)
                    
                    # Exit command - handle faster
                    elif "exit" in Queries:
                        QueryFinal = "Okay, Bye!"
                        try:
                            Answer = ChatBot(QueryModifier(QueryFinal))
                            final_message = f"👋 {Answer}"
                            ShowTextToScreen(f"{Assistantname} : {final_message}")
                            SetAssistantStatus("Answering...")
                            TextToSpeech(Answer)
                            SetAssistantStatus("Answering...")
                            os._exit(1)
                        except Exception as e:
                            error_message = f"❌ Error while exiting: {str(e)}"
                            ShowTextToScreen(f"{Assistantname} : {error_message}")
                            TextToSpeech(error_message)
                            os._exit(1)

    except Exception as e:
        error_message = f"❌ Error in MainExecution: {str(e)}"
        ShowTextToScreen(f"{Assistantname} : {error_message}")
        TextToSpeech(error_message)
        SetAssistantStatus("Error occurred")

# Function to run threads.
def FirstThread():

    while True:
        CurrentStatus = GetMicrophoneStatus()
        if CurrentStatus == "True":
            MainExecution()
        else:
            AIStatus = GetAssistantStatus()
            last_update = time.time()

            while True:
                CurrentStatus = GetMicrophoneStatus()
                if CurrentStatus == "True":
                    MainExecution()
                else:
                    AIStatus = GetAssistantStatus()
                    if "Available..." in AIStatus:
                        if time.time() - last_update > 1:
                            SetAssistantStatus("Available...")
                            last_update = time.time()

# Function to run GUI.
def SecondThread():
    GraphicalUserInterface()

if __name__ == "__main__":
    thread2 = threading.Thread(target=FirstThread, daemon=True)
    thread2.start()
    SecondThread()
