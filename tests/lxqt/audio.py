#!/usr/bin/env python3
"""Play a synthetic tone on the default sink and record its PipeWire monitor."""

import array
import math
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import wave

RATE = 48000
TONE_HZ = 997
WINDOW = RATE // 10


def pack_samples(samples):
    if sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


def write_tone(path):
    samples = array.array("h", (
        int(7200 * math.sin(math.tau * TONE_HZ * index / RATE))
        for index in range(RATE * 2)
    ))
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes(pack_samples(samples))


def record_tone(sink, monitor, tone, recording):
    with recording.open("wb") as output:
        capture = subprocess.Popen(
            ["parecord", "--raw", "--format=s16le", f"--rate={RATE}", "--channels=1",
             "--latency-msec=35", f"--device={monitor}"],
            stdout=output,
        )
        try:
            time.sleep(0.35)
            if capture.poll() is not None:
                raise RuntimeError("The recorder exited before playback started.")
            subprocess.run(["paplay", f"--device={sink}", str(tone)], check=True, timeout=12)
            time.sleep(0.25)
        finally:
            if capture.poll() is None:
                capture.send_signal(signal.SIGINT)
                try:
                    capture.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    capture.kill()
                    capture.wait()


def measure(recording):
    samples = array.array("h", recording.read_bytes())
    if sys.byteorder != "little":
        samples.byteswap()
    cosine = [math.cos(math.tau * TONE_HZ * index / RATE) for index in range(WINDOW)]
    sine = [math.sin(math.tau * TONE_HZ * index / RATE) for index in range(WINDOW)]
    matching = 0
    peak = 0.0
    for start in range(0, len(samples) - WINDOW + 1, WINDOW):
        chunk = samples[start:start + WINDOW]
        rms = math.sqrt(sum(sample * sample for sample in chunk) / WINDOW)
        tone_amplitude = 2 * math.hypot(
            sum(sample * factor for sample, factor in zip(chunk, cosine)),
            sum(sample * factor for sample, factor in zip(chunk, sine)),
        ) / WINDOW
        peak = max(peak, tone_amplitude)
        if rms >= 100 and tone_amplitude >= 1.2 * rms:
            matching += 1
    print(f"Recorded {len(samples)} samples, {matching} tone windows, peak amplitude {peak:.0f}")
    return len(samples) >= RATE and matching >= 5


def main():
    sink = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
    if not sink:
        raise RuntimeError("No default playback device.")
    monitor = sink + ".monitor"
    print(f"Playback device: {sink}\nRecording source: {monitor}", flush=True)
    with tempfile.TemporaryDirectory(prefix="gentoo-audio-probe-") as directory:
        tone = Path(directory) / "tone.wav"
        recording = Path(directory) / "capture.pcm"
        write_tone(tone)
        record_tone(sink, monitor, tone, recording)
        passed = measure(recording)
    print("PASS audio playback and recording" if passed else "FAIL test tone was not recovered")
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"FAIL {error}", file=sys.stderr)
        sys.exit(1)
