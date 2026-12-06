# -*- coding: utf-8 -*-
"""Alan: FreeTTS's time-announcing voice (cmu_time_awb), a limited domain voice made of recorded words.

Every unit of the database is a piece of a recorded sentence (a number of LPC frames); consecutive
units are linked, so a whole recorded word can be copied out and words can be joined, choosing the
recordings whose neighbours fit best."""
import pickle
from array import array

from .synth import RESIDUAL_LUT, _lpc_filter

_NUMBERS = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
_MARK = {0: [], 5: ["five", "past"], 10: ["ten", "past"], 15: ["a", "quarter", "past"], 20: ["twenty", "past"],
         25: ["twenty", "five", "past"], 30: ["half", "past"], 35: ["twenty", "five", "to"], 40: ["twenty", "to"],
         45: ["a", "quarter", "to"], 50: ["ten", "to"], 55: ["five", "to"]}


def time_words(hour, minute):
    """'The time is now just after a quarter past three in the afternoon.' as a list of words."""
    near = int(round(minute / 5.0)) * 5
    diff = minute - near
    if near == 60:
        near = 0
        hour = (hour + 1) % 24
    if diff == 0:
        qual = ["exactly"]
    elif diff == 1:
        qual = ["just", "after"]
    elif diff == 2:
        qual = ["a", "little", "after"]
    else:
        qual = ["almost"]
    h = hour
    if near > 30:                                   # "...to <next hour>"
        h = (hour + 1) % 24
    period = "morning" if h < 12 else ("afternoon" if h < 18 else "evening")
    words = ["the", "time", "is", "now"] + qual + _MARK[near]
    if h == 0 and near in (0, 35, 40, 45, 50, 55) and near == 0:
        return words + ["midnight"]
    words.append(_NUMBERS[h % 12 or 12])
    return words + ["in", "the", period]


class Alan(object):
    def __init__(self, path):
        with open(path, "rb") as f:
            d = pickle.load(f)
        self.units = d["units"]
        self.frames = d["frames"]
        self.res = d["res"]
        self.rate = d["rate"]
        self.cmin = d["cmin"]
        self.mult = d["crange"] / 65535.0
        n = len(self.units)
        word = [None] * n
        for name, start, count in d["types"]:
            w = name.split("_", 1)[1] if not name.startswith("pau") else "pau"
            for u in range(start, start + count):
                word[u] = w
        self.word = word
        self.starts = {}
        for u, unit in enumerate(self.units):
            w = word[u]
            if w == "pau":
                continue
            p = unit[4]
            if p < 0 or p >= n or word[p] != w or p == u:
                self.starts.setdefault(w, []).append(u)

    def _chain(self, first):
        w = self.word[first]
        chain, u = [first], first
        while True:
            nx = self.units[u][5]
            if nx < 0 or nx >= len(self.units) or nx == u or self.word[nx] != w or nx in chain:
                break
            chain.append(nx)
            u = nx
        return chain

    def _neighbours(self, chain):
        p = self.units[chain[0]][4]
        nx = self.units[chain[-1]][5]
        n = len(self.units)
        prev = self.word[p] if 0 <= p < n else "pau"
        nxt = self.word[nx] if 0 <= nx < n else "pau"
        return prev, nxt

    def choose(self, words):
        """One recorded instance (a list of units) for every word."""
        chosen = []
        for i, w in enumerate(words):
            cands = self.starts.get(w)
            if not cands:
                continue
            want_prev = words[i - 1] if i > 0 else "pau"
            want_next = words[i + 1] if i + 1 < len(words) else "pau"
            continuing = self.units[chosen[-1][-1]][5] if chosen else -2
            best, best_score = None, -1
            for s in cands:
                chain = self._chain(s)
                prev, nxt = self._neighbours(chain)
                score = (prev == want_prev) + (nxt == want_next) + (2 if s == continuing else 0)
                if score > best_score:
                    best, best_score = chain, score
            chosen.append(best)
        return chosen

    def synthesize(self, words):
        """16 kHz mono array('h') for the words."""
        pcm = []
        hist = (0.0,) * 16
        for chain in self.choose(words):
            for u in chain:
                _, _, start, end, _, _ = self.units[u]
                for fi in range(start, end):
                    coeffs = [v * self.mult + self.cmin for v in self.frames[fi]]
                    hist = _lpc_filter(coeffs, self.res[fi], hist, pcm)
        # a steady loudness (the recorded words differ), no low rumble, soft start and end
        peak = max((abs(v) for v in pcm), default=1) or 1
        gain = 22000.0 / peak
        out = array("h", [0]) * int(self.rate * 0.12)                 # a little silence first
        prev_in, prev_out = 0.0, 0.0
        n = len(pcm)
        fade = int(self.rate * 0.02)
        for i, v in enumerate(pcm):
            x = v * gain
            y = x - prev_in + 0.995 * prev_out                         # removes the very low sounds (clicks at joins)
            prev_in, prev_out = x, y
            if i < fade:
                y *= i / float(fade)
            elif i > n - fade:
                y *= (n - i) / float(fade)
            out.append(32767 if y > 32767 else (-32768 if y < -32768 else int(y)))
        out.extend(array("h", [0]) * int(self.rate * 0.1))
        return out

    def say_time(self, hour, minute):
        return self.synthesize(time_words(hour, minute))
