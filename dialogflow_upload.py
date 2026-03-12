#!/usr/bin/env python3
"""
Upload a Dialogflow ES agent folder to a project.

Usage:
    python dialogflow_upload.py --folder ./my-agent --project my-gcp-project --credentials service-account.json

Requirements:
    pip install google-auth requests
"""

import argparse
import base64
import io
import json
import sys
import zipfile
from pathlib import Path

import requests
import google.auth.transport.requests
from google.oauth2 import service_account

SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]
DIALOGFLOW_API = "https://dialogflow.googleapis.com/v2"


def zip_folder(folder_path: Path) -> bytes:
    """Zip the agent folder in memory and return bytes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in folder_path.rglob("*"):
            if file.is_file():
                zf.write(file, file.relative_to(folder_path))
    return buffer.getvalue()


def get_access_token(credentials_path: Path) -> str:
    """Obtain a short-lived OAuth2 access token from a service account key."""
    creds = service_account.Credentials.from_service_account_file(
        str(credentials_path), scopes=SCOPES
    )
    auth_req = google.auth.transport.requests.Request()
    creds.refresh(auth_req)
    return creds.token


def restore_agent(project_id: str, token: str, zip_bytes: bytes) -> None:
    """Call the Dialogflow ES agent:restore endpoint."""
    url = f"{DIALOGFLOW_API}/projects/{project_id}/agent:restore"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    body = {"agentContent": base64.b64encode(zip_bytes).decode("utf-8")}

    print(f"Uploading to project '{project_id}'...")
    response = requests.post(url, headers=headers, json=body)

    if response.status_code == 200:
        print("Upload successful. Operation:", response.json())
    else:
        print(f"Upload failed [{response.status_code}]: {response.text}", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Upload a Dialogflow ES agent folder.")
    parser.add_argument("--folder",      required=True, help="Path to the agent folder")
    parser.add_argument("--project",     required=True, help="GCP project ID")
    parser.add_argument("--credentials", required=True, help="Path to service account JSON key")
    args = parser.parse_args()

    folder = Path(args.folder).resolve()
    credentials = Path(args.credentials).resolve()

    if not folder.is_dir():
        print(f"Error: folder not found: {folder}", file=sys.stderr)
        sys.exit(1)

    if not credentials.is_file():
        print(f"Error: credentials file not found: {credentials}", file=sys.stderr)
        sys.exit(1)

    print(f"Zipping folder: {folder}")
    zip_bytes = zip_folder(folder)
    print(f"Zip size: {len(zip_bytes):,} bytes")

    token = get_access_token(credentials)
    restore_agent(args.project, token, zip_bytes)


if __name__ == "__main__":
    main()
