#!/usr/bin/env python3
"""
Download the piper voice into brain/voices/ (once, ~60 MB) and say a test sentence.

  python3 speaker_setup.py            # download if needed + test
  python3 speaker_setup.py "Hello"    # test with your own sentence
"""
import sys
import time
import urllib.request

import config
from devices.speaker import Speaker


def download_voice():
    model = config.PIPER_VOICE
    for url, dest in ((config.PIPER_VOICE_URL, model),
                      (config.PIPER_VOICE_URL + ".json", model.with_name(model.name + ".json"))):
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {dest.name} ...")
        tmp = dest.with_name(dest.name + ".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.rename(dest)


if __name__ == "__main__":
    download_voice()
    s = Speaker(print, config.TTS_ENGINE, config.PIPER_VOICE, config.AUDIO_DEVICE, config.SPEECH_SPEED)
    s.chime()
    s.say(sys.argv[1] if len(sys.argv) > 1 else "Hi Gabriela, time for your Vitamin D. Please look at the camera.")
    time.sleep(0.5)
    s.close()
