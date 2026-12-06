# -*- coding: utf-8 -*-
"""Small processors and resource readers (Phraser, Intonator, Durator, PartOfSpeech,
PhoneSet, PhoneDurations)."""
from .core import Relation


def _lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f.read().split("\n"):
            line = line.rstrip("\r")
            if line and not line.startswith("***"):
                yield line


class PartOfSpeech(object):
    def __init__(self, path, default="content"):
        self.map = {}
        self.default = default
        for line in _lines(path):
            t = line.split()
            if len(t) >= 2:
                self.map[t[0]] = t[1]

    def get(self, word):
        return self.map.get(word, self.default)


class PhoneSet(object):
    def __init__(self, path):
        self.map = {}
        for line in _lines(path):
            t = line.split()
            if len(t) >= 3:
                self.map[t[0] + t[1]] = t[2]

    def get_phone_feature(self, phone, feature):
        return self.map.get(phone + feature)


class PhoneDurations(object):
    def __init__(self, path):
        self.map = {}
        for line in _lines(path):
            t = line.split()
            self.map[t[0]] = (float(t[1]), float(t[2]))

    def get(self, phone):
        return self.map.get(phone)


class Phraser(object):
    def __init__(self, cart):
        self.cart = cart

    def process(self, utt):
        rel = utt.create_relation(Relation.PHRASE)
        p = None
        w = utt.get_relation(Relation.WORD).head
        while w is not None:
            if p is None:
                p = rel.append_item()
                p.features["name"] = "BB"
            p.add_daughter(w)
            if self.cart.interpret(w) == "BB":
                p = None
            w = w.next


class Intonator(object):
    def __init__(self, accent_cart, tone_cart):
        self.accent = accent_cart
        self.tone = tone_cart

    def process(self, utt):
        syl = utt.get_relation(Relation.SYLLABLE).head
        while syl is not None:
            r = self.accent.interpret(syl)
            if r != "NONE":
                syl.features["accent"] = r
            r = self.tone.interpret(syl)
            if r != "NONE":
                syl.features["endtone"] = r
            syl = syl.next


class Durator(object):
    PATH = "R:SylStructure.parent.parent.R:Token.parent.local_duration_stretch"

    def __init__(self, cart, durations):
        self.cart = cart
        self.durations = durations

    def process(self, utt):
        stretch = utt.voice.duration_stretch
        end = 0.0
        seg = utt.get_relation(Relation.SEGMENT).head
        while seg is not None:
            zdur = float(self.cart.interpret(seg))
            mean, std = self.durations.get(seg.features["name"])
            tval = seg.find_feature(self.PATH)
            local = float(str(tval))
            local = stretch if local == 0.0 else local * stretch
            dur = local * ((zdur * std) + mean)
            end += dur
            seg.features["end"] = end
            seg = seg.next
