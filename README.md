:::writing{variant="document" id="73182"}
# Automated Video Dubbing System

## 1. Project Overview

The Automated Video Dubbing System converts videos from different languages into English-dubbed videos using AI-powered speech recognition, translation, and text-to-speech technology.

The system accepts a YouTube video URL, downloads the video, processes the speech, generates English audio, and combines the generated audio with the original video.

## 2. Technologies Used

- Python
- yt-dlp – Video downloading
- Faster-Whisper – Speech recognition and transcription
- Edge TTS – English speech generation
- Pydub – Audio processing
- FFmpeg – Audio extraction, conversion, and video processing
- tqdm – Progress display

## 3. System Workflow

1. User provides a YouTube video URL.
2. yt-dlp downloads the video.
3. FFmpeg extracts the audio.
4. Faster-Whisper detects the spoken language and transcribes speech into timestamped segments.
5. The text is translated into English.
6. Edge TTS generates English speech.
7. Generated audio segments are adjusted to match their original timings.
8. FFmpeg combines the English audio with the original video.
9. The system generates the final dubbed video.

## 4. Installation

Clone or download the project and open its folder.

Create and activate a virtual environment:

```bash
python -m venv .venv
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Install FFmpeg and ensure it is available in the system PATH.

## 5. Running the Project

Basic command:

```bash
python main.py "YOUTUBE_VIDEO_URL"
```

CPU-based execution:

```bash
python main.py "YOUTUBE_VIDEO_URL" --model base --device cpu --compute-type int8
```

Fast mode:

```bash
python main.py "YOUTUBE_VIDEO_URL" --model base --device cpu --compute-type int8 --fast-mode
```

## 6. Output

The generated English-dubbed video is saved as:

```text
runs/<test_folder>/dubbed_english.mp4
```

The processing folder may also contain:
- Downloaded source video
- Extracted audio
- Transcription JSON
- Generated TTS audio segments
- Timing-adjusted audio segments
- Run report

## 7. Features

- YouTube video URL input
- Automatic language detection
- Speech transcription
- English speech generation
- Timestamp-based audio synchronization
- Video and audio merging
- Processing progress display
- Fast mode for reduced processing steps

## 8. Project Objective

The objective is to simplify multilingual video accessibility by automatically converting spoken content into English audio while retaining the original video.

---

**Project:** Automated Video Dubbing System  
**Language:** Python
:::