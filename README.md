# PixelForge — Python Edition

A desktop image converter and optimizer built with Python, PySide6 and Pillow.

## Features
- Batch conversion to WebP
- JPG, JPEG, PNG, BMP, TIFF and WebP input
- WebP quality control (1–100)
- Optional resizing
- Preserve aspect ratio by fitting the image inside the requested dimensions
- Drag and drop images into the queue
- Original and converted image previews
- Output folder selection
- Progress bar and before/after file-size reporting
- Preserves transparency where the source image has an alpha channel

## Requirements
- Python 3.10+
- pip

## Setup on Windows (PowerShell)

Open a terminal in this project folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, you can run the environment's Python directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
python main.py
```

## Build a Windows EXE

```powershell
pip install pyinstaller
pyinstaller --noconfirm --windowed --onefile --name PixelForge main.py
```

The executable will be created in `dist\PixelForge.exe`.

## Notes
- WebP quality is a lossy quality setting. Higher values usually preserve more detail and create larger files.
- With aspect ratio enabled, the image is fitted inside the requested box and is not cropped or enlarged beyond its original dimensions.
- With aspect ratio disabled, the image is resized to the exact width and height, which can distort it.
- The application processes images on a background thread so the interface remains responsive.
- Animated GIF input is not included in the supported input list in this version.
