import os
import requests

from pathlib import Path
from dotenv import load_dotenv
from bs4 import BeautifulSoup

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

base_url = os.environ["CONFLUENCE_URL"].rstrip("/")
email = os.environ["CONFLUENCE_EMAIL"]
api_token = os.environ["CONFLUENCE_API_TOKEN"]
page_id = os.environ["CONFLUENCE_PAGE_ID"]

url = f"{base_url}/wiki/api/v2/pages/{page_id}"

response = requests.get(
    url,
    auth=(email, api_token),
    headers={"Accept": "application/json"},
    params={"body-format": "storage"},
    timeout=30
)

print("Status Code:", response.status_code)

if response.status_code == 200:

    data = response.json()

    title = data["title"]
    html_content = data["body"]["storage"]["value"]

    text_content = BeautifulSoup(
        html_content,
        "html.parser"
    ).get_text(separator="\n", strip=True)

    print("\nDOCUMENT TITLE:")
    print(title)

    print("\nDOCUMENT CONTENT:")
    print(text_content)

else:
    print("Failed to retrieve Confluence document.")
    print(response.text[:500])
