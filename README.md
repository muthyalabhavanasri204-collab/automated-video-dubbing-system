# Automated Video Dubbing System

An AI-powered Python application that converts videos into English-dubbed videos using speech recognition, translation, text-to-speech, and audio-video processing.

## 1. Project Overview

The Automated Video Dubbing System takes a YouTube video URL, downloads the video, extracts speech, converts spoken content into English, generates English audio, and combines it with the original video.

It supports multilingual speech processing and long-video processing.

## 2. Technologies Used

- **Python** – Main application and workflow orchestration
- **yt-dlp** – YouTube video downloading
- **Faster-Whisper** – Speech recognition and language detection
- **Edge TTS** – English speech generation
- **Pydub** – Audio processing
- **FFmpeg** – Audio extraction and video processing
- **tqdm** – Progress display
- **Demucs** – Audio separation in non-fast mode

## 3. System Workflow

1. User provides a YouTube video URL.
2. yt-dlp downloads the video.
3. FFmpeg extracts the audio.
4. Faster-Whisper detects the spoken language and transcribes speech into timestamped segments.
5. Speech content is translated into English when necessary.
6. Edge TTS generates English speech.
7. Generated audio segments are adjusted to match the original timestamps.
8. FFmpeg combines the generated audio with the original video.
9. The final English-dubbed MP4 video is generated.

## 4. Features

- YouTube URL input
- Automatic language detection
- Speech transcription
- English translation
- AI-generated English voice
- Timestamp-based audio synchronization
- Progress tracking
- Fast processing mode
- Long-video processing support
- Processing reports

## 5. Installation

Clone the repository:

```bash
git clone https://github.com/muthyalabhavanasri204-collab/automated-video-dubbing-system.git
cd automated-video-dubbing-system
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Install FFmpeg separately and ensure it is available in the system PATH.

## 6. Running the Project

Basic execution:

```bash
python main.py "YOUTUBE_VIDEO_URL"
```

CPU execution:

```bash
python main.py "YOUTUBE_VIDEO_URL" --model small --device cpu --compute-type int8
```

Fast mode:

```bash
python main.py "YOUTUBE_VIDEO_URL" --model small --device cpu --compute-type int8 --fast-mode
```

Fast mode skips audio separation and replaces the original audio with generated speech.

## 7. Testing Results

| Test | Input language | Processing time |
|---|---|---:|
| 30-minute video | Telugu | 25.73 minutes |
| 2-hour video | English | 46.12 minutes |

- 30-minute test: 903 translated segments.
- 2-hour test: 1,485 processed segments.

Both test videos were successfully generated.

## 8. Output

The final video is saved as:

```text
runs/<test_folder>/dubbed_english.mp4
```

The processing folder may also contain transcription data, generated audio segments, and a `run_report.json` file.

## 9. Project Objective

The objective is to improve multilingual video accessibility by automatically converting spoken content into English audio while retaining the original video.

---

**Project:** Automated Video Dubbing System  
**Programming Language:** Python  
**Developer:** Bhavana Sri
