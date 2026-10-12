# Chrome Automation.
from AppOpener import open as appopen
import pyautogui
import time
import os

# Open Browser.
def open_browser():
    """Open the default browser and go to a specified website."""
    try:
        appopen("MS edge", match_closest=True, output=True, throw_error=True)
    except:
        print("❌ Failed to open Browser")
        return False

# Open a new tab in the browser
def open_new_tab():
    """Open a new tab in the browser."""
    pyautogui.hotkey("ctrl", "t")

# Close the current tab in the browser
def close_tab():
    """Close the current tab in the browser."""
    pyautogui.hotkey("ctrl", "w")

# Escape for browser
def escape_browser():
    """Escape for browser."""
    pyautogui.hotkey("esc")

def scroll_down():
    """Scroll the page Down side"""
    pyautogui.scroll(-300)

def scroll_up():
    """Scroll the page Up side"""
    pyautogui.scroll(300)

def play_pause():
    """Play and Pause the video"""
    pyautogui.hotkey("space")
    
# Navigate back to the previous page
def navigate_back():
    """Go back to the previous page."""
    pyautogui.hotkey("alt", "left")
    time.sleep(1)

# Navigate forward to the next page
def navigate_forward():
    """Go forward to the next page."""
    pyautogui.hotkey("alt", "right")
    time.sleep(1)

# Open the Downloads section in the browser
def open_downloads():
    """Open the Downloads section in the browser."""
    pyautogui.hotkey("ctrl", "j")
    time.sleep(2)

# Zoom in or out in the browser
def zoom_in():
    """Zoom in the browser."""
    pyautogui.hotkey("ctrl", "+")

# Zoom out in the browser
def zoom_out():
    """Zoom out in the browser."""
    pyautogui.hotkey("ctrl", "-")

# Open Closed Tab
def open_closed_tab():
    """Open the last closed tab in the browser."""
    pyautogui.hotkey("ctrl", "shift", "t")
    time.sleep(1)

# Switch between tabs in the browser
def switch_tab(tab_number):
    """Switch between tabs in the browser."""
    pyautogui.hotkey("ctrl", "shift", "tab")

# Open a new incognito window
def open_incognito_window():
    """Open a new incognito window in the browser."""
    pyautogui.hotkey("ctrl", "shift", "n")

# Open Settings in the browser
def open_settings():
    """Open browser setting."""
    pyautogui.hotkey("alt", "f")

def type_search(query):
    """Search using typing command"""
    pyautogui.hotkey('alt', 'd')
    pyautogui.write(query, 0.1)
    pyautogui.press('enter')

# Search on Browser using the command
def search_google(query):
    """Search on Google using the command."""
    open_new_tab()
    type_search(query)  # Use the type_search function to perform the search

def maximize_browser():
    """Maximize the browser."""
    pyautogui.press('esc')
    time.sleep(1)
    pyautogui.hotkey('alt', 'space')
    time.sleep(1)
    pyautogui.press('x')

# Minimize the browser window
def minimize_browser():
    """Minimize the browser."""
    pyautogui.hotkey("win", "down")
    time.sleep(0.5)
    pyautogui.hotkey("win", "down")

def shift_browser_left():
    """Shift the browser."""
    pyautogui.hotkey("win", "left")
    time.sleep(0.5)

def shift_browser_right():
    """Shift the browser."""
    pyautogui.hotkey("win", "right")
    time.sleep(0.5)

if __name__ == "__main__":
    # Example usage
    open_browser()
    time.sleep(3)
    search_google("youtube.com")
    time.sleep(5) 
    scroll_down()
    time.sleep(1)
    scroll_down()
    time.sleep(1)
    scroll_down()
    time.sleep(1)
    scroll_up()
    time.sleep(2)
    open_closed_tab()
    time.sleep(2)
    open_incognito_window()
    time.sleep(2)
    close_tab()
    time.sleep(2)
    shift_browser_left()
    time.sleep(2)
    maximize_browser()
    time.sleep(2)
    print("Browser automation completed.")