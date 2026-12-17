
import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import edge_tts
from faster_whisper import WhisperModel
from pydub import AudioSegment

VOICE = "en-US-AriaNeural"
TTS_CONCURRENCY = 3

def run_command(command):
    subprocess.run(command, check=True)

def write_json_atomic(path, data):
    """Save JSON, with a fallback for Windows/OneDrive file locks."""
    path = Path(path)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    content = json.dumps(data, ensure_ascii=False, indent=2)

    try:
        temp_path.write_text(content, encoding="utf-8")
        try:
            temp_path.replace(path)
        except PermissionError:
            path.write_text(content, encoding="utf-8")
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
    except PermissionError:
        path.write_text(content, encoding="utf-8")

def download_video(url, workdir):
    video = workdir / "source.mp4"

    if video.exists() and video.stat().st_size > 1_000_000:
        print("[1/6] Reusing downloaded video.")
        return video

    print("[1/6] Downloading video...")
    run_command([
        sys.executable, "-m", "yt_dlp",
        "-f", "best[height<=480]/best",
        "--merge-output-format", "mp4",
        "--retries", "5",
        "-o", str(workdir / "source.%(ext)s"),
        url
    ])

    if not video.exists():
        raise FileNotFoundError("source.mp4 was not created.")

    return video

def extract_audio(video, workdir):
    audio = workdir / "source_audio.wav"

    if audio.exists() and audio.stat().st_size > 1_000_000:
        print("[2/6] Reusing extracted audio.")
        return audio

    print("[2/6] Extracting audio...")
    run_command([
        "ffmpeg", "-y", "-i", str(video),
        "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "pcm_s16le", str(audio)
    ])

    return audio

def separate_audio(audio, workdir, fast_mode):
    if fast_mode:
        print("[3/6] FAST MODE: Skipping Demucs.")
        print("       Original audio will be replaced by English speech.")
        return audio, None

    print("[3/6] Separating vocals and background using Demucs...")

    stereo = workdir / "source_audio_stereo.wav"

    if not stereo.exists():
        run_command([
            "ffmpeg", "-y", "-i", str(audio),
            "-ac", "2", "-ar", "44100",
            "-c:a", "pcm_s16le", str(stereo)
        ])

    output_dir = workdir / "separated"
    stem_dir = output_dir / "htdemucs" / "source_audio_stereo"

    vocals = stem_dir / "vocals.wav"
    background = stem_dir / "no_vocals.wav"

    if not vocals.exists() or not background.exists():
        run_command([
            sys.executable, "-m", "demucs",
            "-n", "htdemucs",
            "--two-stems", "vocals",
            "-d", "cpu",
            "--shifts", "1",
            "-o", str(output_dir),
            str(stereo)
        ])

    if not vocals.exists() or not background.exists():
        raise FileNotFoundError("Demucs output files are missing.")

    return vocals, background

def load_best_transcription_progress(workdir):
    """Load the valid progress file containing the most segments."""

    candidates = [
        workdir / "transcription_recovered.json",
        workdir / "transcription_progress.json.tmp",
        workdir / "transcription_progress.json"
    ]

    best_segments = []
    best_language = None

    for candidate in candidates:
        if not candidate.exists():
            continue

        try:
            saved = json.loads(candidate.read_text(encoding="utf-8"))

            segments = saved.get("segments", [])
            language = saved.get("language")

            if (
                isinstance(segments, list)
                and len(segments) > len(best_segments)
            ):
                best_segments = segments
                best_language = language
                print(
                    f"Found recovery file: {candidate.name} "
                    f"({len(segments)} segments)"
                )

        except (json.JSONDecodeError, OSError, AttributeError):
            print(f"Skipping invalid recovery file: {candidate.name}")

    return best_segments, best_language

def transcribe_audio(audio, workdir, model_name, device, compute_type):
    cache = workdir / "transcription.json"
    progress_cache = workdir / "transcription_progress.json"
    temp_audio = workdir / "resume_audio.wav"

    # Reuse only a genuinely completed transcription.
    if cache.exists():
        try:
            saved = json.loads(cache.read_text(encoding="utf-8"))

            if saved.get("complete") and saved.get("segments"):
                print("[4/6] Reusing completed transcription.")
                return saved

        except (json.JSONDecodeError, OSError):
            print("Existing transcription cache is invalid.")

    # Recover the most advanced valid partial transcript.
    results, source_language = load_best_transcription_progress(workdir)

    resume_from = 0.0

    if results:
        resume_from = float(results[-1]["end"])

        print("\n========== TRANSCRIPTION RECOVERY ==========")
        print("Recovered segments:", len(results))
        print(f"Resume timestamp: {resume_from:.2f} seconds")
        print("============================================\n")

    # Prepare only the audio that has not yet been transcribed.
    audio_data = AudioSegment.from_file(str(audio))
    duration_seconds = len(audio_data) / 1000

    if resume_from >= duration_seconds:
        raise RuntimeError(
            "Recovered timestamp is beyond the audio duration."
        )

    if resume_from > 0:
        remaining_audio = audio_data[int(resume_from * 1000):]

        if len(remaining_audio) < 1000:
            raise RuntimeError("Remaining audio is too short to transcribe.")

        remaining_audio.export(str(temp_audio), format="wav")
        transcription_input = temp_audio

    else:
        transcription_input = audio

    print("[4/6] Loading Whisper model...")

    model = WhisperModel(
        model_name,
        device=device,
        compute_type=compute_type,
        cpu_threads=4,
        num_workers=1
    )

    print("Transcribing and translating into English...")

    segments, info = model.transcribe(
        str(transcription_input),
        task="translate",
        beam_size=1,
        vad_filter=True,
        condition_on_previous_text=False
    )

    if not source_language:
        source_language = info.language

    new_count = 0

    for segment in segments:
        text_value = segment.text.strip()

        if not text_value:
            continue

        results.append({
            "start": float(segment.start + resume_from),
            "end": float(segment.end + resume_from),
            "text": text_value
        })

        new_count += 1

        if new_count % 10 == 0:
            snapshot = {
                "complete": False,
                "language": source_language,
                "segments": results
            }

            write_json_atomic(progress_cache, snapshot)

            print(
                f"Transcribed {len(results)} total segments..."
            )

    if not results:
        raise RuntimeError("No speech was detected in the audio.")

    # Save the completed transcription.
    data = {
        "complete": True,
        "language": source_language,
        "segments": results
    }

    write_json_atomic(cache, data)

    # Remove temporary progress files only after completion.
    for file_path in [
        progress_cache,
        progress_cache.with_suffix(".json.tmp"),
        temp_audio
    ]:
        try:
            file_path.unlink(missing_ok=True)
        except OSError:
            pass

    print("Detected source language:", source_language)
    print("Total translated segments:", len(results))

    return data

async def generate_tts(text_value, output_path, semaphore):
    last_error = None

    async with semaphore:
        for attempt in range(3):
            try:
                if output_path.exists():
                    output_path.unlink()

                communicate = edge_tts.Communicate(
                    text_value,
                    VOICE
                )

                await communicate.save(str(output_path))

                if (
                    output_path.exists()
                    and output_path.stat().st_size > 500
                ):
                    return

                raise RuntimeError(
                    "TTS returned an empty or incomplete audio file."
                )

            except Exception as error:
                last_error = error

                print(
                    f"\nTTS retry {attempt + 1}/3: {error}"
                )

                await asyncio.sleep(2 * (attempt + 1))

    raise RuntimeError(
        f"TTS failed for a segment: {last_error}"
    )

def atempo_filter(speed):
    filters = []

    while speed > 2:
        filters.append("atempo=2.0")
        speed /= 2

    while speed < 0.5:
        filters.append("atempo=0.5")
        speed /= 0.5

    filters.append(f"atempo={speed:.6f}")

    return ",".join(filters)

def fit_audio(input_path, output_path, target_seconds):
    clip = AudioSegment.from_file(input_path)
    original_seconds = len(clip) / 1000

    if original_seconds <= 0 or target_seconds <= 0:
        return False

    speed = original_seconds / target_seconds

    run_command([
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-filter:a", atempo_filter(speed),
        "-ar", "24000",
        "-ac", "1",
        "-c:a", "pcm_s16le",
        str(output_path)
    ])

    return output_path.exists()

async def create_dub(segments, background_path, workdir, fast_mode):
    print("[5/6] Preparing English speech segments...")

    tts_dir = workdir / "tts_segments"
    fitted_dir = workdir / "fitted_segments"

    tts_dir.mkdir(exist_ok=True)
    fitted_dir.mkdir(exist_ok=True)

    if fast_mode:
        source = workdir / "source_audio.wav"
        source_audio = AudioSegment.from_wav(source)

        duration_ms = len(source_audio)
        background = None

    else:
        background = AudioSegment.from_wav(background_path)
        background = (
            background
            .set_frame_rate(24000)
            .set_channels(2)
        )

        duration_ms = len(background)

    pending = []

    for index, segment in enumerate(segments):
        text_value = segment["text"].strip()

        start_ms = max(
            0,
            int(segment["start"] * 1000)
        )

        end_ms = min(
            duration_ms,
            int(segment["end"] * 1000)
        )

        target_ms = end_ms - start_ms

        if not text_value or target_ms <= 0:
            continue

        tts_file = tts_dir / f"segment_{index:04d}.mp3"
        fitted_file = fitted_dir / f"segment_{index:04d}.wav"

        if (
            fitted_file.exists()
            and fitted_file.stat().st_size > 500
        ):
            continue

        if not (
            tts_file.exists()
            and tts_file.stat().st_size > 500
        ):
            pending.append((index, text_value, tts_file))

    print(
        f"English TTS: {len(pending)} segments remaining; "
        f"concurrency={TTS_CONCURRENCY}"
    )

    semaphore = asyncio.Semaphore(TTS_CONCURRENCY)
    completed = 0

    async def make_one(item):
        nonlocal completed

        index, text_value, tts_file = item

        await generate_tts(
            text_value,
            tts_file,
            semaphore
        )

        completed += 1

        print(
            f"\rGenerating English voice: "
            f"{completed}/{len(pending)}",
            end="",
            flush=True
        )

    batch_size = TTS_CONCURRENCY * 4

    for start in range(0, len(pending), batch_size):
        batch = pending[start:start + batch_size]

        await asyncio.gather(
            *(make_one(item) for item in batch)
        )

    if pending:
        print()

    print("Fitting speech to the original segment timings...")

    speech_track = AudioSegment.silent(
        duration=duration_ms,
        frame_rate=24000
    ).set_channels(1)

    total = len(segments)

    for index, segment in enumerate(segments):
        text_value = segment["text"].strip()

        start_ms = max(
            0,
            int(segment["start"] * 1000)
        )

        end_ms = min(
            duration_ms,
            int(segment["end"] * 1000)
        )

        target_ms = end_ms - start_ms

        if not text_value or target_ms <= 0:
            continue

        tts_file = tts_dir / f"segment_{index:04d}.mp3"
        fitted_file = fitted_dir / f"segment_{index:04d}.wav"

        if (
            not fitted_file.exists()
            or fitted_file.stat().st_size < 500
        ):
            if (
                not tts_file.exists()
                or tts_file.stat().st_size < 500
            ):
                raise FileNotFoundError(
                    f"Missing TTS audio: {tts_file}"
                )

            fit_audio(
                tts_file,
                fitted_file,
                target_ms / 1000
            )

        clip = AudioSegment.from_file(fitted_file)
        clip = clip.set_frame_rate(24000).set_channels(1)

        speech_track = speech_track.overlay(
            clip,
            position=start_ms
        )

        if (index + 1) % 20 == 0 or index + 1 == total:
            print(
                f"\rMixing segments: {index + 1}/{total}",
                end="",
                flush=True
            )

    print("\nExporting final audio...")

    speech_path = workdir / "english_speech.wav"
    final_audio = workdir / "final_audio.wav"

    speech_track.export(speech_path, format="wav")

    if fast_mode:
        speech_track.export(final_audio, format="wav")

    else:
        mixed = background.overlay(
            speech_track.set_channels(2)
        )

        mixed.export(final_audio, format="wav")

    return final_audio

def mux_video(video, audio, output):
    print("[6/6] Creating dubbed video...")

    run_command([
        "ffmpeg", "-y",
        "-i", str(video),
        "-i", str(audio),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(output)
    ])

def main():
    parser = argparse.ArgumentParser(
        description="Automated English Video Dubbing System"
    )

    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument("--model", default="base")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--output", default="runs/dubbed_video")

    parser.add_argument(
        "--fast-mode",
        action="store_true",
        help=(
            "Skip Demucs; original audio is replaced "
            "by English speech."
        )
    )

    args = parser.parse_args()

    start_time = time.time()

    workdir = Path(args.output)
    workdir.mkdir(parents=True, exist_ok=True)

    try:
        video = download_video(args.url, workdir)

        audio = extract_audio(video, workdir)

        transcription_audio, background = separate_audio(
            audio,
            workdir,
            args.fast_mode
        )

        transcription = transcribe_audio(
            transcription_audio,
            workdir,
            args.model,
            args.device,
            args.compute_type
        )

        final_audio = asyncio.run(
            create_dub(
                transcription["segments"],
                background,
                workdir,
                args.fast_mode
            )
        )

        output_video = workdir / "dubbed_english.mp4"

        mux_video(
            video,
            final_audio,
            output_video
        )

        elapsed = time.time() - start_time

        report = {
            "source_url": args.url,
            "source_video": str(video.resolve()),
            "output_video": str(output_video.resolve()),
            "source_language": transcription["language"],
            "translated_segments": len(transcription["segments"]),
            "voice": VOICE,
            "fast_mode": args.fast_mode,
            "tts_concurrency": TTS_CONCURRENCY,
            "processing_time_seconds": round(elapsed, 2),
            "processing_time_minutes": round(elapsed / 60, 2)
        }

        write_json_atomic(
            workdir / "run_report.json",
            report
        )

        print("\n========== COMPLETED ==========")
        print(json.dumps(report, indent=2))
        print("Final video:", output_video.resolve())

    except Exception as error:
        print("\nERROR:", error)
        raise

if __name__ == "__main__":
    main()