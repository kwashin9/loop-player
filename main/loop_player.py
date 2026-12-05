#!/usr/bin/env python3
import argparse
import math
import threading
import queue
import json

import sounddevice as sd
import soundfile as sf

from pathlib import Path

AUDIO_EXTENSIONS = { ".wav", ".flac", ".ogg", ".aiff", ".aif", ".aifc", ".au", ".caf", ".w64", ".rf64" }

def find_tracks(current_file):
	current_file = Path(current_file).expanduser().resolve()
	# Scan the current file's folder and sort all audio tracks.
	tracks = sorted(
		(
			path.resolve()
			for path in current_file.parent.iterdir()
			if path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS
		),
		key=lambda path: path.name.casefold(),
	)

	if current_file not in tracks:
		tracks.append(current_file)
		tracks.sort(key=lambda path: path.name.casefold())

	return tracks, tracks.index(current_file)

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

tracks, track_index = find_tracks(args.file)

# Defaults for tracks without custom loop points, in seconds.
loop_points = {}

loop_file = Path(args.file).expanduser().resolve().parent / "loop_points.json"

try:
	with loop_file.open("r", encoding="utf-8") as file:
		saved_points = json.load(file)

	# Convert JSON string keys to Path keys.
	loop_points = {
		Path(filename): (float(points[0]), float(points[1]))
		for filename, points in saved_points.items()
	}
except FileNotFoundError:
	loop_points = {}
except (json.JSONDecodeError, TypeError, ValueError, IndexError) as exc:
	print(f"Could not read {loop_file}: {exc}")
	loop_points = {}

def save_loop_points():
	saved_points = {
		str(filename): [start, end]
		for filename, (start, end) in loop_points.items()
	}

	with loop_file.open("w", encoding="utf-8") as file:
		json.dump(saved_points, file, indent=2)

# Save loop points for track that is opened with the program.
launch_track = tracks[track_index]
loop_points[launch_track] = (args.start, args.end)
save_loop_points()

while True:
	current_file = tracks[track_index]
	print(f"\nTrack: {current_file.name}")

	audio, sample_rate = sf.read(
		current_file,
		dtype="float32",
		always_2d="True",
	)

	loop_start, loop_end = loop_points.get(
		current_file,
		(args.start, args.end)
	)

	duration = len(audio) / sample_rate

	# If the saved end point is past this track's duration, 
	# use the track's exact end (duration) instead.
	if loop_end > duration:
		loop_end = duration
		loop_points[current_file] = (loop_start, loop_end)
		save_loop_points()
		print(f"Adjusted loop end for {current_file.name} to {duration:3f}s.")

	# Convert seconds to frame indices.
	start_frame = round(loop_start * sample_rate)

	# Using len(audio) ensures that the end frame is exactly
	# the exclusive end boundary of the track.
	end_frame = min(round(loop_end * sample_rate), len(audio))

	if start_frame >= end_frame:
		print(
			f"Invalid loop points for {current_file.name}: "
			f"{loop_start:.3f}s-{loop_end:.3f}s "
			f"(track duration: {duration:.3f}s). Skipping."
		)
		track_index = (track_index + 1) % len(tracks)
		continue

	section = audio[start_frame:end_frame]

	print(
		f"Playing frames {start_frame}-{end_frame} "
		f"({loop_start:.3f}s-{loop_end:.3f}s)"
	)

	track_commands = queue.SimpleQueue()
	seek_requests = queue.SimpleQueue()
	paused = threading.Event()
	stop_requested = threading.Event()
	cursor = [0]
	callback_error = []

	def callback(outdata, frames, time_info, status):
		# Check for a pending track change.
		try:
			track_commands.get_nowait()
		except queue.Empty:
			pass
		else:
			outdata.fill(0)
			raise sd.CallbackStop

		# Apply the most recent pending seek, if any.
		new_position = None
		while True:
			try:
				new_position = seek_requests.get_nowait()
			except queue.Empty:
				break

		if new_position is not None:
			cursor[0] = new_position

		if stop_requested.is_set():
			outdata.fill(0)
			raise sd.CallbackStop

		if paused.is_set():
			# Outputs silence, but keeps the cursor where it is.
			outdata.fill(0)
			return

		try:
			written = 0

			while written < frames:
				pos = cursor[0]

				# The intro plays up to start_frame.
				# Then, the selected section repeats.
				if pos >= end_frame:
					pos = start_frame

				boundary = start_frame if pos < start_frame else end_frame
				count = min(frames - written, boundary - pos)

				if count <= 0:
					raise RuntimeError(
						f"Playback cursor did not advance: "
						f"position={pos}, start={start_frame}, end={end_frame}"
					)

				outdata[written:written + count] = audio[pos:pos + count]
				written += count
				pos += count

				if pos >= end_frame:
					pos = start_frame

				cursor[0] = pos

		except Exception as exc:
			callback_error.append(exc)
			outdata.fill(0)
			raise sd.CallbackAbort

	command = None

	try:
		with sd.OutputStream(
			samplerate=sample_rate,
			channels=audio.shape[1],
			dtype="float32",
			callback=callback,
		) as stream:
			print("Playing intro, then looping.")
			print("Enter 'pause', 'play', 'next', 'previous', 'seek <time>', 'loop-start <time>', 'loop-end <time>', or 'stop' and press Enter.")

			while stream.active:
				command = input("> ").strip().lower()

				if command == "pause":
					paused.set()
					print("Paused.")

				elif command == "play":
					paused.clear()
					print("Playing.")

				elif command in {"next", "previous"}:
					track_commands.put(command)
					break

				elif command.startswith("seek "):
					value = command[5:].strip()

					try:
						seconds = parse_time(value)
					except argparse.ArgumentTypeError as exc:
						print(exc)
						continue

					frame = round(seconds * sample_rate)

					if frame >= len(audio):
						print(f"Seek position must be before the track end ({len(audio) / sample_rate:.3f}s).")
						continue

					seek_requests.put(frame)
					print(f"Seeking to {seconds:.3f}s.")

				elif command.startswith("loop-start "):
					try:
						new_start = parse_time(command[len("loop-start "):].strip())
					except argparse.ArgumentTypeError as exc:
						print(exc)
						continue

					if new_start >= loop_end:
						print("Loop start must be earlier than the current loop end.")
						continue

					loop_start = new_start
					loop_points[current_file] = (loop_start, loop_end)
					save_loop_points()
					start_frame = round(loop_start * sample_rate)
					print(f"Loop start set to {loop_start:.3f}s for {current_file.name}.")

				elif command.startswith("loop-end "):
					try:
						new_end = parse_time(command[len("loop-end "):].strip())
					except argparse.ArgumentTypeError as exc:
						print(exc)
						continue

					if new_end <= loop_start or new_end > len(audio) / sample_rate:
						print("Loop end must be after the loop start and within the track.")
						continue

					loop_end = new_end
					loop_points[current_file] = (loop_start, loop_end)
					save_loop_points()
					end_frame = round(loop_end * sample_rate)
					print(f"Loop end set to {loop_end:.3f}s for {current_file.name}.")

				elif command == "stop":
					stop_requested.set()
					break

				else:
					print("Commands: play, pause, next, previous, seek <time>, loop-start <time>, loop-end <time>, stop")

	except KeyboardInterrupt:
		stop_requested.set()
		print("\nPlayback stopped.")
		break

	if callback_error:
		raise RuntimeError(
			f"Audio callback failed: {callback_error[0]}"
		) from callback_error[0]

	# Wrap around at either end of the playlist.
	if command == "next":
		track_index = (track_index + 1) % len(tracks)
	elif command == "previous":
		track_index = (track_index + 1) % len(tracks)
	else:
		break
