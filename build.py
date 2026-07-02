"""
Build a standalone Windows app folder that users can zip and share.

Usage:
    python build.py
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

ROOT = Path(__file__).resolve().parent
RESOURCES = ROOT / "resources"
FFMPEG_DIR = RESOURCES / "ffmpeg"
WHISPER_DIR = RESOURCES / "whisper-models"
DIST_DIR = ROOT / "dist" / "WordCut"
BUILD_DIR = ROOT / "build"
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
APP_NAME = "WordCut"


def run(command: list[str]) -> None:
    print("+", " ".join(command))
    subprocess.run(command, check=True, cwd=ROOT)


def ensure_ffmpeg() -> None:
    if (FFMPEG_DIR / "ffmpeg.exe").exists() and (FFMPEG_DIR / "ffprobe.exe").exists():
        print("FFmpeg already present.")
        return

    print("Downloading FFmpeg...")
    FFMPEG_DIR.mkdir(parents=True, exist_ok=True)
    archive_path = RESOURCES / "ffmpeg-essentials.zip"
    RESOURCES.mkdir(parents=True, exist_ok=True)
    urlretrieve(FFMPEG_URL, archive_path)

    with zipfile.ZipFile(archive_path, "r") as archive:
        for member in archive.namelist():
            name = Path(member)
            if name.name in {"ffmpeg.exe", "ffprobe.exe"}:
                target = FFMPEG_DIR / name.name
                with archive.open(member) as source, target.open("wb") as target_file:
                    shutil.copyfileobj(source, target_file)

    archive_path.unlink(missing_ok=True)

    if not (FFMPEG_DIR / "ffmpeg.exe").exists():
        raise RuntimeError("Failed to extract ffmpeg.exe from the downloaded archive.")


def ensure_whisper_model() -> None:
    if any(WHISPER_DIR.glob("**/*")):
        print("Whisper model already present.")
        return

    print("Downloading Whisper base model...")
    WHISPER_DIR.mkdir(parents=True, exist_ok=True)
    from faster_whisper import WhisperModel

    WhisperModel("base", device="cpu", compute_type="int8", download_root=str(WHISPER_DIR))


def write_spec() -> Path:
    spec_path = ROOT / f"{APP_NAME}.spec"
    spec_path.write_text(
        f"""# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['app.py'],
    pathex=[r'{ROOT.as_posix()}'],
    binaries=[],
    datas=[
        (r'{(ROOT / "ui").as_posix()}', 'ui'),
        (r'{(RESOURCES / "ffmpeg").as_posix()}', 'resources/ffmpeg'),
        (r'{(RESOURCES / "whisper-models").as_posix()}', 'resources/whisper-models'),
    ],
    hiddenimports=[
        'webview',
        'pythonnet',
        'clr_loader',
        'faster_whisper',
        'ctranslate2',
        'onnxruntime',
        'tokenizers',
        'huggingface_hub',
        'yt_dlp',
        'bottle',
        'proxy_tools',
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='{APP_NAME}',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='{APP_NAME}',
)
""",
        encoding="utf-8",
    )
    return spec_path


def package_zip() -> Path:
    folder = ROOT / "dist" / APP_NAME
    zip_path = ROOT / "dist" / f"{APP_NAME}-Windows.zip"
    if zip_path.exists():
        zip_path.unlink()
    shutil.make_archive(str(zip_path.with_suffix("")), "zip", folder.parent, APP_NAME)
    return zip_path


def main() -> None:
    print("Building standalone WordCut app...")
    ensure_ffmpeg()
    ensure_whisper_model()

    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)

    spec_path = write_spec()
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", str(spec_path)])

    zip_path = package_zip()
    print()
    print("Build complete.")
    print(f"App folder: {DIST_DIR}")
    print(f"Zip file:   {zip_path}")
    print()
    print("Share the zip. Users unzip it and run WordCut.exe.")


if __name__ == "__main__":
    main()