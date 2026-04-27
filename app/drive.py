from __future__ import annotations

import io
from pathlib import Path
from typing import Iterable

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload


SCOPES = ["https://www.googleapis.com/auth/drive"]
FOLDER_MIME = "application/vnd.google-apps.folder"


class DriveAuthError(RuntimeError):
    pass


class DriveClient:
    def __init__(self, client_secret_path: Path, token_path: Path):
        self.client_secret_path = Path(client_secret_path)
        self.token_path = Path(token_path)
        self._service = None

    def _load_creds(self) -> Credentials | None:
        if self.token_path.is_file():
            try:
                return Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
            except Exception:
                return None
        return None

    def _save_creds(self, creds: Credentials) -> None:
        self.token_path.write_text(creds.to_json(), encoding="utf-8")

    def authenticate(self) -> None:
        if not self.client_secret_path.is_file():
            raise DriveAuthError(
                f"client_secret.json not found at {self.client_secret_path}. "
                "Create a Desktop OAuth client in Google Cloud Console and place the JSON there."
            )
        creds = self._load_creds()
        if creds and creds.valid:
            self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
            return
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
                self._save_creds(creds)
                self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
                return
            except Exception:
                pass
        flow = InstalledAppFlow.from_client_secrets_file(str(self.client_secret_path), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True, prompt="consent")
        self._save_creds(creds)
        self._service = build("drive", "v3", credentials=creds, cache_discovery=False)

    @property
    def service(self):
        if self._service is None:
            self.authenticate()
        return self._service

    def list_folders(self, parent_id: str = "root") -> list[dict]:
        q = f"'{parent_id}' in parents and mimeType = '{FOLDER_MIME}' and trashed = false"
        results: list[dict] = []
        page_token = None
        while True:
            resp = (
                self.service.files()
                .list(
                    q=q,
                    fields="nextPageToken, files(id, name)",
                    pageSize=200,
                    pageToken=page_token,
                    orderBy="name",
                )
                .execute()
            )
            results.extend(resp.get("files", []))
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return results

    def create_folder(self, name: str, parent_id: str = "root") -> dict:
        body = {
            "name": name,
            "mimeType": FOLDER_MIME,
            "parents": [parent_id],
        }
        return self.service.files().create(body=body, fields="id, name, parents").execute()

    def get_folder(self, folder_id: str) -> dict:
        return (
            self.service.files()
            .get(fileId=folder_id, fields="id, name, parents")
            .execute()
        )

    def get_path(self, folder_id: str) -> str:
        if folder_id in (None, "", "root"):
            return "My Drive"
        parts: list[str] = []
        current = folder_id
        for _ in range(20):
            try:
                meta = self.get_folder(current)
            except Exception:
                break
            parts.append(meta.get("name", "?"))
            parents = meta.get("parents") or []
            if not parents:
                break
            current = parents[0]
            if current == "root":
                break
        return "My Drive / " + " / ".join(reversed(parts)) if parts else "My Drive"

    def upload(
        self,
        file_path: str | Path,
        folder_id: str | None = None,
        mime_type: str = "image/png",
    ) -> dict:
        file_path = Path(file_path)
        body = {"name": file_path.name}
        if folder_id:
            body["parents"] = [folder_id]
        media = MediaFileUpload(str(file_path), mimetype=mime_type, resumable=True)
        return (
            self.service.files()
            .create(body=body, media_body=media, fields="id, name, webViewLink, webContentLink")
            .execute()
        )

    def get_share_link(self, file_id: str, role: str = "reader") -> str:
        try:
            self.service.permissions().create(
                fileId=file_id,
                body={"type": "anyone", "role": role},
                fields="id",
            ).execute()
        except Exception:
            pass
        meta = (
            self.service.files()
            .get(fileId=file_id, fields="webViewLink")
            .execute()
        )
        return meta.get("webViewLink", "")

    def download(self, file_id: str, dest_path: str | Path) -> Path:
        dest_path = Path(dest_path)
        request = self.service.files().get_media(fileId=file_id)
        with io.FileIO(str(dest_path), "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        return dest_path

    def list_files_in_folder(self, folder_id: str, page_size: int = 50) -> list[dict]:
        q = f"'{folder_id}' in parents and trashed = false"
        resp = (
            self.service.files()
            .list(
                q=q,
                fields="files(id, name, mimeType, modifiedTime)",
                pageSize=page_size,
                orderBy="modifiedTime desc",
            )
            .execute()
        )
        return resp.get("files", [])

    def get_user_email(self) -> str:
        """Return the email address of the currently authenticated user."""
        try:
            about = self.service.about().get(fields="user").execute()
        except Exception:
            return ""
        return (about.get("user") or {}).get("emailAddress", "") or ""

    def sign_out(self) -> None:
        """Forget the current credentials. Next call will trigger a fresh OAuth flow."""
        try:
            if self.token_path.is_file():
                self.token_path.unlink()
        except Exception:
            pass
        self._service = None

    def switch_account(self) -> None:
        """Force the OAuth picker to ask which Google account to use."""
        self.sign_out()
        if not self.client_secret_path.is_file():
            raise DriveAuthError(
                f"client_secret.json not found at {self.client_secret_path}."
            )
        flow = InstalledAppFlow.from_client_secrets_file(
            str(self.client_secret_path), SCOPES
        )
        creds = flow.run_local_server(
            port=0, open_browser=True, prompt="select_account"
        )
        self._save_creds(creds)
        self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
