# -*- coding: utf-8 -*-
"""CMU lexicon, letter-to-sound rules and syllabification (port of
freetts.lexicon.LexiconImpl, LetterToSoundImpl and en.us.CMULexicon)."""

_WINDOW = 4


class LetterToSound(object):
    def __init__(self, path):
        self.index = {}
        self.kind = []
        self.fidx = []
        self.fchar = []
        self.qtrue = []
        self.qfalse = []
        self.phones = []
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f.read().split("\n"):
                if not line or line.startswith("***"):
                    continue
                t = line.split()
                k = t[0]
                if k == "STATE":
                    self.kind.append("S")
                    self.fidx.append(int(t[1]))
                    self.fchar.append(t[2])
                    self.qtrue.append(int(t[3]))
                    self.qfalse.append(int(t[4]))
                    self.phones.append(None)
                elif k == "PHONE":
                    self.kind.append("P")
                    self.fidx.append(0)
                    self.fchar.append("")
                    self.qtrue.append(0)
                    self.qfalse.append(0)
                    p = t[1]
                    if p == "epsilon":
                        self.phones.append(())
                    elif "-" in p:
                        i = p.index("-")
                        self.phones.append((p[:i], p[i + 1:]))
                    else:
                        self.phones.append((p,))
                elif k == "INDEX":
                    self.index[t[2]] = int(t[1])

    def get_phones(self, word, pos=None):
        out = []
        full = ["0"] * (len(word) + 2 * _WINDOW)
        full[_WINDOW - 1] = "#"
        for i, ch in enumerate(word):
            full[_WINDOW + i] = ch
        for i in range(_WINDOW - 1):
            full[len(full) - i - 1] = "0"
        full[len(full) - _WINDOW] = "#"
        kind, fidx, fchar, qt, qf, ph = self.kind, self.fidx, self.fchar, self.qtrue, self.qfalse, self.phones
        buff = [""] * (_WINDOW * 2)
        for pos_ in range(len(word)):
            for i in range(_WINDOW):
                buff[i] = full[pos_ + i]
                buff[i + _WINDOW] = full[i + pos_ + 1 + _WINDOW]
            start = self.index.get(word[pos_])
            if start is None:
                continue
            s = start
            while kind[s] == "S":
                s = qt[s] if buff[fidx[s]] == fchar[s] else qf[s]
            out.extend(ph[s])
        return out


_VOWELS = "aeiou"
_GLIDES_LIQUIDS = "wylr"
_NASALS = "nm"
_VOICED_OBSTRUENTS = "bdgjlmnnnrvwyz"


def _is_vowel(p):
    return p[0] in _VOWELS


def _sonority(p):
    c = p[0]
    if _is_vowel(p) or p == "pau":
        return 5
    if c in _GLIDES_LIQUIDS:
        return 4
    if c in _NASALS:
        return 3
    if c in _VOICED_OBSTRUENTS:
        return 2
    return 1


class Lexicon(object):
    def __init__(self, compiled_path, addenda_path, lts_path):
        self.parts_of_speech = []
        self.compiled = self._load(compiled_path)
        self.addenda = self._load(addenda_path)
        self.lts = LetterToSound(lts_path)

    def _load(self, path):
        d = {}
        pos_list = self.parts_of_speech
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f.read().split("\n"):
                if not line or line.startswith("***"):
                    continue
                t = line.split("\t")
                wp = t[0]
                pos = wp[-1]
                if pos not in pos_list:
                    pos_list.append(pos)
                d[wp] = tuple(t[1].split()) if len(t) > 1 else ()
        return d

    def _lookup(self, d, word, pos):
        pos = "0" if pos is None else pos
        v = d.get(word + pos)
        if v is None:
            for p in self.parts_of_speech:
                if p != pos:
                    v = d.get(word + p)
                    if v is not None:
                        break
        return v

    def get_phones(self, word, pos=None, use_lts=True):
        v = self._lookup(self.addenda, word, pos)
        if v is None:
            v = self._lookup(self.compiled, word, pos)
        if v is None and use_lts:
            v = self.lts.get_phones(word, pos)
        return list(v) if v is not None else None

    def is_syllable_boundary(self, syllable_phones, word_phones, current):
        if current >= len(word_phones):
            return True
        if word_phones[current] == "pau":
            return True
        if not any(_is_vowel(p) for p in word_phones[current:]):
            return False
        if not any(_is_vowel(p) for p in syllable_phones):
            return False
        if _is_vowel(word_phones[current]):
            return True
        if current == len(word_phones) - 1:
            return False
        p = _sonority(syllable_phones[-1])
        n = _sonority(word_phones[current])
        nn = _sonority(word_phones[current + 1])
        return p <= n <= nn
