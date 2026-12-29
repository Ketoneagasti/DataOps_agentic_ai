import os
import base64
import requests

from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

owner = os.environ["GITHUB_OWNER"]
repo = os.environ["GITHUB_REPO"]
token = os.environ["GITHUB_TOKEN"]
branch = os.getenv("GITHUB_BRANCH", "main")

file_path = "dags/inventory_pipeline.py"

repo_url = f"https://api.github.com/repos/{owner}/{repo}"
url = f"{repo_url}/contents/{file_path}"

headers = {
    "Authorization": f"Bearer {token}",
    "Accept": "application/vnd.github+json"
}

response = requests.get(
    url,
    headers=headers,
    params={"ref": branch},
    timeout=30
)

print("Status Code:", response.status_code)

if response.status_code == 200:

    data = response.json()

    source_code = base64.b64decode(
        data["content"]
    ).decode("utf-8")

    print("\nGitHub integration successful!")
    print("File:", data["path"])
    print("File SHA:", data["sha"])
    print("Source URL:", data["html_url"])

    print("\nSOURCE CODE:\n")
    print(source_code)

else:

    print("Failed to retrieve source code")
    print(response.text)

    if response.status_code == 401:
        print("GitHub rejected GITHUB_TOKEN. Check the token used by the process and replace it if it has expired or been revoked.")
    elif response.status_code == 404:
        print(f"Requested {owner}/{repo}:{file_path} at ref {branch}")
        try:
            repo_response = requests.get(repo_url, headers=headers, timeout=30)
        except requests.RequestException as exc:
            print(f"Repository access check failed ({type(exc).__name__}).")
        else:
            if repo_response.status_code == 404:
                print("Check GITHUB_OWNER, GITHUB_REPO, and the token's repository access.")
            elif repo_response.ok:
                print("Check GITHUB_BRANCH, GITHUB_FILE_PATH, and Contents read access.")
            else:
                print(f"Repository access check returned HTTP {repo_response.status_code}.")

    raise SystemExit(1)
