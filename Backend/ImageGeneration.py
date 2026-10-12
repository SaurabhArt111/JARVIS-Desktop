import asyncio
from random import randint
from PIL import Image
import requests
from dotenv import dotenv_values
import os

# Load environment variables securely
env_vars = dotenv_values(".env")
HuggingFaceAPIKey = env_vars.get("HuggingFaceAPIKey")

# Ensure API key is available
if not HuggingFaceAPIKey:
    raise ValueError("❌ HuggingFaceAPIKey is missing from .env file.")

# API details for Hugging Face Stable Diffusion model
API_URL = "https://api-inference.huggingface.co/models/stabilityai/stable-diffusion-xl-base-1.0"
headers = {"Authorization": f"Bearer {HuggingFaceAPIKey}"}

# Define image storage folder
IMAGE_FOLDER = os.path.join("Data", "Images")
os.makedirs(IMAGE_FOLDER, exist_ok=True)  # Ensure folder exists

# Function to open and display images
def open_images(prompt):
    prompt = prompt.replace(" ", "_")
    files = [os.path.join(IMAGE_FOLDER, f"{prompt}{i}.jpg") for i in range(1, 5)]

    for image_path in files:
        if os.path.exists(image_path):
            try:
                img = Image.open(image_path)
                print(f"✅ Opening image: {image_path}")
                img.show()
            except IOError:
                print(f"❌ Unable to open {image_path}")
        else:
            print(f"❌ Image not found: {image_path}")

# Async function to send query to Hugging Face API
async def query(payload):
    try:
        response = await asyncio.to_thread(requests.post, API_URL, headers=headers, json=payload)
        response.raise_for_status()  # Raise error if API call fails
        return response.content
    except requests.exceptions.RequestException as e:
        print(f"❌ API Error: {e}")
        return None

# Async function to generate images
async def generate_images(prompt: str):
    tasks = []
    prompt_formatted = f"{prompt}, quality=4K, sharpness=maximum, Ultra High details, high resolution"

    for _ in range(4):  # Generate 4 images
        payload = {"inputs": f"{prompt_formatted}, seed={randint(0, 1000000)}"}
        tasks.append(asyncio.create_task(query(payload)))

    image_bytes_list = await asyncio.gather(*tasks)

    for i, image_bytes in enumerate(image_bytes_list):
        if image_bytes:
            file_path = os.path.join(IMAGE_FOLDER, f"{prompt.replace(' ', '_')}{i + 1}.jpg")
            with open(file_path, "wb") as f:
                f.write(image_bytes)
        else:
            print(f"❌ Image {i + 1} generation failed.")

# Function to generate images
def GenerateImages(prompt: str):
    asyncio.run(generate_images(prompt))
    open_images(prompt)  # Display generated images

# Main loop to check for image generation requests
while True:
    try:
        data_file = os.path.join("Frontend", "Files", "ImageGeneration.data")

        # Read the status from the file
        with open(data_file, "r") as f:
            data = f.read()

        prompt, status = data.split(",")

        if status.strip() == "True":
            print("🔄 Generating Images...")
            GenerateImages(prompt=prompt)

            # Reset status after generating images
            with open(data_file, "w") as f:
                f.write("False,False")

        else:
            asyncio.sleep(1)  # Wait for 1 second before checking again

    except Exception as e:
        print(f"⚠️ Error: {e}")
