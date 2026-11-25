#!/usr/bin/env python3
import argparse
import math

import sounddevice as sd
import soundfile as sf

def parse_time(value):
	"""Accept seconds (80.5) or minutes:seconds (1:20.5)."""
	try:
		if ":" in value:
			parts = value.split(":")
			if len(parts) != 2:
				raise ValueError

			minutes = int(parts[0])
			seconds = float(parts[1])

			if minutes < 0 or not 0 <= seconds < 60:
				raise ValueError

			result = minutes * 60 + seconds
		else:
			result = float(value)

		if not math.isfinite(result) or result < 0:
			raise ValueError

		return result

	except ValueError:
		raise argparse.ArgumentTypeError("Use non-negative seconds (80.5) or minutes:seconds (1:20.5)")

parser = argparse.ArgumentParser(
	description="Play a selected section of an audio file."
)
parser.add_argument("file", help="audio file to play")
parser.add_argument("--start", required=True, type=parse_time)
parser.add_argument("--end", required=True, type=parse_time)
args = parser.parse_args()

audio, sample_rate = sf.read(
	args.file,
	dtype="float32",
	always_2d=True,
)

# Convert seconds to frame indices. The end index is exclusive.
start_frame = round(args.start * sample_rate)
end_frame = round(args.end * sample_rate)

if start_frame >= end_frame:
	parser.error("--end must be later than --start")

if end_frame > len(audio):
	duration = len(audio) / sample_rate
	parser.error(f"--end is past the track duration ({duration:.3f} seconds)")

section = audio[start_frame:end_frame]

print(
	f"Playing frames {start_frame}-{end_frame} "
	f"({args.start:.3f}s-{args.end:.3f}s)"
)

# Loop

try:
	if start_frame > 0:
		print("Playing from the beginning to the loop start...")
		sd.play(audio[:start_frame], sample_rate, blocking=True)

	print("Looping the selected section. Press Ctrl+C to stop the playback.")
	sd.play(section, sample_rate, loop=True)
	sd.wait()

except KeyboardInterrupt:
	sd.stop()
	print("\nPlayback stopped.")
