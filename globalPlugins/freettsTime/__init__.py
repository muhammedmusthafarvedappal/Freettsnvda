# -*- coding: utf-8 -*-
"""FreeTTS: press NVDA+Alt+T to hear the time in Alan's voice (works with any synthesizer)."""
import datetime
import os
import threading
import time

import config
import globalPluginHandler
import nvwave
import scriptHandler
import ui
from logHandler import log

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                     "synthDrivers", "_freetts", "data", "alan.bin")


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    scriptCategory = "FreeTTS"

    def __init__(self):
        super().__init__()
        self._alan = None
        self._lock = threading.Lock()
        self.bindGesture("kb:NVDA+alt+t", "alanTime")

    def script_alanTime(self, gesture):
        log.info("FreeTTS: time announcement requested")
        threading.Thread(target=self._say, daemon=True, name="freetts-alan").start()

    script_alanTime.__doc__ = "Announce the time with the Alan voice of FreeTTS"

    def _say(self):
        if not self._lock.acquire(False):                 # already speaking the time
            return
        try:
            if self._alan is None:
                from synthDrivers._freetts.freetts_py.alan import Alan
                self._alan = Alan(_DATA)
            now = datetime.datetime.now()
            pcm = self._alan.say_time(now.hour, now.minute)
            try:
                dev = config.conf["audio"]["outputDevice"]
            except Exception:
                dev = config.conf["speech"]["outputDevice"]
            kw = dict(channels=1, samplesPerSec=self._alan.rate, bitsPerSample=16, outputDevice=dev,
                      wantDucking=False)
            try:
                player = nvwave.WavePlayer(**kw)
            except TypeError:
                kw.pop("wantDucking", None)
                player = nvwave.WavePlayer(**kw)
            try:
                player.feed(pcm.tobytes())
                time.sleep(len(pcm) / float(self._alan.rate) + 0.4)
            finally:
                try:
                    player.stop()
                    player.close()
                except Exception:
                    pass
        except Exception:
            log.error("FreeTTS: the time announcement failed", exc_info=True)
            ui.message("The time could not be announced")
        finally:
            self._lock.release()
