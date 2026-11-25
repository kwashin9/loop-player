#!/usr/bin/env python3

import soundfile as sf
import sounddevice as sd

audio, sample_rate = sf.read("tada.wav", dtype="float32")
sd.play(audio, sample_rate, blocking=True)

