import pyautogui
import time
from AppOpener import open as appopen

def send_telegram_message(contact_name, message):
    try:
        if not contact_name or not message:
            raise ValueError("Both contact name and message are required.")

        # Open Telegram
        try:
            appopen("telegram", match_closest=True, output=True, throw_error=True)
        except:
            print("❌ Failed to open Telegram")
            return False  # Stop execution if Telegram fails to open

        time.sleep(3.5)  # Wait for Telegram to load

        # Search for contact
        pyautogui.hotkey("ctrl", "f")
        time.sleep(1)
        pyautogui.typewrite(contact_name)
        time.sleep(1)
        pyautogui.press("down")  # Select first contact
        time.sleep(1)
        pyautogui.press("enter")  # Open chat

        # Send message
        time.sleep(1)
        pyautogui.typewrite(message)
        pyautogui.press("enter")

        print(f"✅ Message sent to {contact_name}: {message}")
        return True

    except Exception as e:
        print(f"❌ Fail to send message {e}")
