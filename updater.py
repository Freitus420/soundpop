"""Verificacao de releases e download do instalador (QtNetwork, assincrono)."""

import json
import os
import re
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

USER_AGENT = b"SoundPop"


def _parse_version(value):
    value = str(value or "").strip().lstrip("vV")
    parts = []
    for chunk in value.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:4])


def _pick_installer_asset(assets):
    for asset in assets or []:
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if re.match(r"^SoundPop-Setup-.*\.exe$", name, re.IGNORECASE) and url:
            return name, url
    return "", ""


class UpdateChecker(QObject):
    finished = Signal(dict)

    def __init__(self, owner, repo, current_version, parent=None):
        super().__init__(parent)
        self.owner = owner
        self.repo = repo
        self.current_version = current_version
        self._manager = QNetworkAccessManager(self)
        self._reply = None

    def check(self):
        if self._reply is not None:
            return
        url = QUrl(
            f"https://api.github.com/repos/{self.owner}/{self.repo}/releases/latest"
        )
        request = QNetworkRequest(url)
        request.setRawHeader(b"User-Agent", USER_AGENT)
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        self._reply = self._manager.get(request)
        self._reply.finished.connect(self._on_finished)

    def _on_finished(self):
        reply = self._reply
        self._reply = None
        if reply is None:
            return
        result = {
            "available": False,
            "latest": "",
            "url": "",
            "asset_name": "",
            "download_url": "",
            "error": "",
            "current": self.current_version,
        }
        try:
            if reply.error() != QNetworkReply.NetworkError.NoError:
                result["error"] = reply.errorString()
            else:
                payload = json.loads(bytes(reply.readAll()).decode("utf-8"))
                latest = str(payload.get("tag_name") or "").strip()
                result["latest"] = latest
                result["url"] = payload.get("html_url") or ""
                asset_name, download_url = _pick_installer_asset(
                    payload.get("assets")
                )
                result["asset_name"] = asset_name
                result["download_url"] = download_url
                result["available"] = _parse_version(latest) > _parse_version(
                    self.current_version
                )
        except Exception as exc:
            result["error"] = str(exc)
        finally:
            reply.deleteLater()
        self.finished.emit(result)


class UpdateDownloader(QObject):
    """Baixa o instalador da release para a pasta Downloads."""

    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, url, filename, parent=None):
        super().__init__(parent)
        self.url = url
        self.filename = os.path.basename(filename or "SoundPop-Setup.exe")
        self._manager = QNetworkAccessManager(self)
        self._reply = None
        self._file = None
        self._path = None
        self._done = False

    def _downloads_dir(self):
        userprofile = os.getenv("USERPROFILE")
        if userprofile:
            base = Path(userprofile) / "Downloads"
        else:
            base = Path.home() / "Downloads"
        try:
            base.mkdir(parents=True, exist_ok=True)
        except OSError:
            base = Path.home()
        return base

    def _target_path(self):
        base = self._downloads_dir()
        path = base / self.filename
        if not path.exists():
            return path
        stem, suffix = path.stem, path.suffix
        for index in range(1, 100):
            candidate = base / f"{stem} ({index}){suffix}"
            if not candidate.exists():
                return candidate
        return base / f"{stem}-{os.getpid()}{suffix}"

    def start(self):
        if self._reply is not None:
            return
        try:
            self._path = self._target_path()
            self._file = open(self._path, "wb")
        except OSError as exc:
            self.failed.emit(str(exc))
            return
        request = QNetworkRequest(QUrl(self.url))
        request.setRawHeader(b"User-Agent", USER_AGENT)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
        )
        self._reply = self._manager.get(request)
        self._reply.readyRead.connect(self._on_ready_read)
        self._reply.finished.connect(self._on_finished)

    def _on_ready_read(self):
        if self._reply is None or self._file is None:
            return
        data = bytes(self._reply.readAll())
        if data:
            try:
                self._file.write(data)
            except OSError:
                pass

    def _on_finished(self):
        reply = self._reply
        self._reply = None
        if self._file is not None:
            try:
                self._file.close()
            except OSError:
                pass
            self._file = None
        failed = False
        if reply is None:
            failed = True
        else:
            try:
                remaining = bytes(reply.readAll())
                if remaining and self._path is not None:
                    with open(self._path, "ab") as handle:
                        handle.write(remaining)
                if reply.error() != QNetworkReply.NetworkError.NoError:
                    failed = True
            except Exception:
                failed = True
            finally:
                reply.deleteLater()
        if failed:
            if self._path is not None:
                try:
                    os.remove(self._path)
                except OSError:
                    pass
            self.failed.emit("download failed")
            return
        self.finished.emit(str(self._path))
