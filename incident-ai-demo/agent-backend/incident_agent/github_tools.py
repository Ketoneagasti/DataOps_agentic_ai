import os
import base64
import requests

from pathlib import Path
from urllib.parse import quote
from dotenv import load_dotenv

load_dotenv(
    Path(__file__).resolve().parent.parent / ".env"
)


def get_pipeline_source(dag_id: str) -> dict:
    """
    Retrieve source code from GitHub
    for the specified Airflow DAG.
    """

    pipeline_mapping = {
        "inventory_pipeline_demo":
            "dags/inventory_pipeline.py"
    }

    file_path = pipeline_mapping.get(dag_id)

    if not file_path:
        return {
            "error": "DAG source mapping not found"
        }

    owner = os.environ["GITHUB_OWNER"]
    repo = os.environ["GITHUB_REPO"]
    token = os.environ["GITHUB_TOKEN"]
    branch = os.getenv("GITHUB_BRANCH", "main")

    url = (
        f"https://api.github.com/repos/"
        f"{owner}/{repo}/contents/"
        f"{quote(file_path, safe='/')}"
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }

    try:

        response = requests.get(
            url,
            headers=headers,
            params={"ref": branch},
            timeout=30
        )

        response.raise_for_status()

        data = response.json()

        source_code = base64.b64decode(
            data["content"]
        ).decode("utf-8")

        numbered_code = "\n".join(
            f"{index}: {line}"
            for index, line in enumerate(
                source_code.splitlines(),
                start=1
            )
        )

        return {
            "status": "success",
            "repository": repo,
            "branch": branch,
            "file_path": file_path,
            "file_sha": data["sha"],
            "source_url": data["html_url"],
            "source_code": numbered_code[:20000],
            "truncated": len(numbered_code) > 20000
        }

    except requests.RequestException as exc:

        return {
            "status": "error",
            "error_type": type(exc).__name__,
            "status_code": (
                exc.response.status_code
                if exc.response is not None
                else None
            )
        }
