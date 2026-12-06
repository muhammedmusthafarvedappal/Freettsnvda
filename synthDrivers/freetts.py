# -*- coding: utf-8 -*-
"""NVDA synthesizer based on FreeTTS, rewritten in pure Python."""
import array
import heapq
import math
import os
import queue
import random
import threading
import time
from collections import OrderedDict

import config
import nvwave
from autoSettingsUtils.driverSetting import NumericDriverSetting
from logHandler import log
from speech.commands import BreakCommand, CharacterModeCommand, IndexCommand, LangChangeCommand
from synthDriverHandler import SynthDriver, VoiceInfo, synthDoneSpeaking, synthIndexReached

from ._freetts.freetts_py.voice import Kevin16

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_freetts", "data")
# voice id -> (name shown in NVDA, sample rate, data file)
_VOICES = OrderedDict([
    ("kevin16", ("Kevin", 16000, "cmu_us_kal16.bin")),
    ("kevin", ("Kevin (low quality)", 8000, "cmu_us_kal.bin")),
])


def _numeric(id_, label, default, ring=True):
    try:
        return NumericDriverSetting(id_, label, availableInSettingsRing=ring, defaultVal=default,
                                    minVal=0, maxVal=100, minStep=1, normalStep=5, largeStep=10)
    except TypeError:
        return NumericDriverSetting(id_, label, ring, default)


class _Notifier(object):
    """Calls NVDA's index / done notifications on time, using our own clock.

    The sound card callbacks are not reliable for this, and NVDA waits for these notifications
    before it sends the next part of a long announcement."""

    def __init__(self):
        self._heap = []
        self._seq = 0
        self._cond = threading.Condition()
        self._alive = True
        threading.Thread(target=self._run, daemon=True, name="freetts-notify").start()

    def schedule(self, due, fn):
        with self._cond:
            self._seq += 1
            heapq.heappush(self._heap, (due, self._seq, fn))
            self._cond.notify()

    def clear(self):
        with self._cond:
            del self._heap[:]

    def stop(self):
        with self._cond:
            self._alive = False
            self._cond.notify()

    def _run(self):
        while True:
            with self._cond:
                while self._alive and not self._heap:
                    self._cond.wait()
                if not self._alive:
                    return
                due, _, fn = self._heap[0]
                delay = due - time.time()
                if delay > 0:
                    self._cond.wait(delay)
                    continue
                heapq.heappop(self._heap)
            try:
                fn()
            except Exception:
                log.error("FreeTTS: notification failed", exc_info=True)


class SynthDriver(SynthDriver):
    name = "freetts"
    description = "FreeTTS"
    supportedSettings = (
        SynthDriver.VoiceSetting(),
        SynthDriver.RateSetting(),
        SynthDriver.PitchSetting(),
        SynthDriver.InflectionSetting(),
        _numeric("volume", "&Volume", 50),
        _numeric("breath", "B&reathiness", 0),
    )
    supportedCommands = {IndexCommand, CharacterModeCommand, LangChangeCommand, BreakCommand}
    supportedNotifications = {synthIndexReached, synthDoneSpeaking}

    @classmethod
    def check(cls):
        return os.path.isfile(os.path.join(_DATA, "cmu_us_kal16.bin"))

    def __init__(self):
        super().__init__()
        self._engines = {}                   # voice id -> engine, loaded when first needed
        self._voiceId = "kevin16"
        self._engine("kevin16")
        self._rate = 50
        self._pitch = 50
        self._inflection = 50
        self._volume = 50
        self._breath = 0
        self._gen = 0
        self._synthTime = 0.3                # typical time to make one announcement
        self._playEnd = 0.0                  # when the audio fed so far will have been played
        self._notifier = _Notifier()
        self._player = None
        self._playerRate = 16000
        self._playerLock = threading.RLock()
        self._q = queue.Queue()
        self._alive = True
        self._thread = threading.Thread(target=self._worker, daemon=True, name="freetts")
        self._thread.start()
        threading.Thread(target=self._warm, daemon=True, name="freetts-warm").start()

    def _warm(self):
        """Make a short sound once so that the first real announcement is not slow."""
        try:
            v = self._engine("kevin16")
            for _ in v.speak("a"):
                pass
        except Exception:
            log.error("FreeTTS: warm-up failed", exc_info=True)

    # ------------------------------------------------------------ settings
    def _engine(self, voiceId):
        eng = self._engines.get(voiceId)
        if eng is None:
            eng = self._engines[voiceId] = Kevin16(_DATA, os.path.join(_DATA, _VOICES[voiceId][2]))
        return eng

    def _get_availableVoices(self):
        return OrderedDict((k, VoiceInfo(k, v[0], "en_US")) for k, v in _VOICES.items()
                           if os.path.isfile(os.path.join(_DATA, v[2])))

    def _get_voice(self):
        return self._voiceId

    def _set_voice(self, v):
        if v in _VOICES and os.path.isfile(os.path.join(_DATA, _VOICES[v][2])):
            self._voiceId = v

    def _get_language(self):
        return "en_US"

    def _get_rate(self):
        return self._rate

    def _set_rate(self, v):
        self._rate = int(v)

    def _get_pitch(self):
        return self._pitch

    def _set_pitch(self, v):
        self._pitch = int(v)

    def _get_inflection(self):
        return self._inflection

    def _set_inflection(self, v):
        self._inflection = int(v)

    def _get_volume(self):
        return self._volume

    def _set_volume(self, v):
        self._volume = int(v)

    def _get_breath(self):
        return self._breath

    def _set_breath(self, v):
        self._breath = int(v)

    # ---------------------------------------------------------- speaking
    def _params(self):
        return {"rate": self._rate, "pitch": self._pitch, "infl": self._inflection,
                "vol": self._volume, "breath": self._breath, "voice": self._voiceId}

    def speak(self, speechSequence):
        gen = self._gen
        P = self._params()
        buf = []

        def flush():
            text = "".join(buf).strip()
            del buf[:]
            if text:
                self._q.put((gen, "text", text, P))

        for item in speechSequence:
            if isinstance(item, str):
                buf.append(item)
            elif isinstance(item, IndexCommand):
                flush()
                self._q.put((gen, "index", item.index, P))
            elif isinstance(item, BreakCommand):
                flush()
                self._q.put((gen, "break", item.time, P))
        flush()
        self._q.put((gen, "done", None, P))

    def cancel(self):
        self._gen += 1
        self._notifier.clear()
        self._playEnd = 0.0
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass
        with self._playerLock:
            if self._player:
                try:
                    self._player.stop()
                except Exception:
                    pass

    def pause(self, switch):
        with self._playerLock:
            if self._player:
                try:
                    self._player.pause(switch)
                except Exception:
                    pass

    def terminate(self):
        self._alive = False
        self.cancel()
        self._q.put(None)
        self._notifier.stop()
        self._thread.join(3)
        with self._playerLock:
            if self._player:
                try:
                    self._player.close()
                except Exception:
                    pass
                self._player = None

    # ------------------------------------------------------------ worker
    def _ensurePlayer(self, rate=16000):
        with self._playerLock:
            if self._player is not None and self._playerRate != rate:
                try:
                    self._player.stop()
                    self._player.close()
                except Exception:
                    pass
                self._player = None
            if self._player is None:
                self._playerRate = rate
                try:
                    dev = config.conf["audio"]["outputDevice"]
                except Exception:
                    dev = config.conf["speech"]["outputDevice"]
                kw = dict(channels=1, samplesPerSec=rate, bitsPerSample=16,
                          outputDevice=dev, wantDucking=False)
                try:
                    self._player = nvwave.WavePlayer(**kw)
                except TypeError:
                    kw.pop("wantDucking", None)
                    self._player = nvwave.WavePlayer(**kw)
            return self._player

    def _feed(self, data, rate=16000):
        self._ensurePlayer(rate).feed(data)
        self._playEnd = max(self._playEnd, time.time()) + len(data) / float(2 * rate)

    @staticmethod
    def _silence(ms, rate=16000):
        return b"\0\0" * int(rate * ms / 1000.0)

    def _worker(self):
        while self._alive:
            item = self._q.get()
            if item is None:
                break
            gen, kind, arg, P = item
            if gen != self._gen:
                continue
            try:
                if kind == "text":
                    t0 = time.time()
                    self._speakText(arg, P, gen)
                    if gen == self._gen:
                        self._synthTime = 0.5 * self._synthTime + 0.5 * (time.time() - t0)
                elif kind == "index":
                    lead = min(2.5, max(0.15, self._synthTime))
                    self._notifier.schedule(
                        max(time.time(), self._playEnd - lead),
                        lambda i=arg: synthIndexReached.notify(synth=self, index=i))
                elif kind == "break":
                    self._feed(self._silence(arg, _VOICES[P["voice"]][1]), _VOICES[P["voice"]][1])
                elif kind == "done":
                    self._notifier.schedule(
                        max(time.time(), self._playEnd) + 0.02,
                        lambda: synthDoneSpeaking.notify(synth=self))
            except Exception:
                log.error("freetts worker error", exc_info=True)

    def _speakText(self, text, P, gen):
        v = self._engine(P["voice"])
        rate = _VOICES[P["voice"]][1]
        v.set_rate(150.0 * 2.0 ** ((P["rate"] - 50) / 30.0))
        v.pitch = 100.0 * 2.0 ** ((P["pitch"] - 50) / 50.0)
        v.pitch_range = 11.0 * (P["infl"] / 50.0)
        gain = (P["vol"] / 50.0) ** 2
        t0 = time.time()
        made = 0
        cache = self.__dict__.setdefault("_pcmCache", {})
        key = (text, P["voice"], P["rate"], P["pitch"], P["infl"])
        pieces = cache.get(key)
        if pieces is not None:                                  # said before with these settings: at once
            for pcm in pieces:
                if gen != self._gen:
                    break
                self._feed(self._applyGain(pcm, gain, P["breath"], rate), rate)
            return
        collected = []
        for pcm in v.speak(text):
            made += len(pcm)
            if gen != self._gen:
                return
            collected.append(pcm)
            self._feed(self._applyGain(pcm, gain, P["breath"], rate), rate)
            if made > rate / 2:
                log.info("FreeTTS: %.1f s of speech made in %.2f s" % (made / float(rate), time.time() - t0))
                made = 0
        if len(cache) >= 150:
            cache.pop(next(iter(cache)))
        cache[key] = collected

    @staticmethod
    def _applyGain(pcm, gain, breath=0, rate=16000):
        """Breathiness (noise that follows the loudness of the voice), then volume with a
        soft limiter so that loud settings never clip harshly."""
        if breath <= 0 and abs(gain - 1.0) < 0.01:
            return pcm.tobytes()
        out = array.array("h")
        ap = out.append
        knee = 22000.0
        span = 32767.0 - knee
        tanh = math.tanh
        rnd = random.random
        g = 1.1 * breath / 100.0
        coef = 1.0 / (0.006 * rate)
        env = 0.0
        prev = 0.0
        for v in pcm:
            x = float(v)
            if g:
                env += (abs(x) - env) * coef
                nz = rnd() * 2.0 - 1.0
                x += g * (nz - prev) * env
                prev = nz
            x *= gain
            if x > knee:
                x = knee + span * tanh((x - knee) / span)
            elif x < -knee:
                x = -knee - span * tanh((-x - knee) / span)
            ap(int(x))
        return out.tobytes()
