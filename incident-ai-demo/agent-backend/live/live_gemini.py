import os

from google import genai
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

client = genai.Client(
    api_key=os.environ["GOOGLE_API_KEY"]
)

print("Available Gemini Models:\n")

for model in client.models.list():
    if "generateContent" in (model.supported_actions or []):
        print(model.name)
