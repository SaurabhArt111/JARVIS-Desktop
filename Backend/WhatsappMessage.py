import subprocess
import pyautogui
import time
import re

def send_whatsapp_message(contact_name, message):
    try:
        if not contact_name or not message:
            raise ValueError("Both contact name and message are required.")

        # Open WhatsApp
        subprocess.Popen(["cmd", "/c", "start whatsapp://"], shell=True)
        time.sleep(2.5)  # Wait for WhatsApp to open

        # Search for contact
        pyautogui.hotkey("ctrl", "f")
        time.sleep(1)
        # Type contact name & prevent special characters
        pyautogui.typewrite(contact_name)

        time.sleep(1)
        pyautogui.press("down")  # Select first contact
        pyautogui.press("enter")  # Open chat

        # Send message
        time.sleep(1)
        pyautogui.typewrite(message)
        pyautogui.press("enter")

        print(f"✅ Message sent to {contact_name}: {message}")

    except Exception as e:
        print(f"❌ Fail to send message {e}")
        
# send_whatsapp_message("Null", "Hello, how are you?")