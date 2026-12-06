# -*- coding: utf-8 -*-
"""The kevin16 voice: text -> utterances -> processors -> 16 kHz PCM (port of CMUDiphoneVoice)."""
import os
import unicodedata

from .basic import Durator, Intonator, PartOfSpeech, PhoneDurations, PhoneSet, Phraser
from .cart import CART
from .core import Relation, Utterance
from .features import make_processors
from .lexicon import Lexicon
from .prosody import (ContourGenerator, PartOfSpeechTagger, PauseGenerator,
                      PostLexicalAnalyzer, Segmenter)
from .synth import DiphoneUnitSelector, PitchmarkGenerator, UnitConcatenator
from .tokentowords import PronounceableFSM, TokenToWords
from .tokenizer import split_utterances
from .unitdb import UnitDatabase


_PUNCT_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": ",", "\u201b": "'", "\u201c": '"', "\u201d": '"',
    "\u201e": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2026": "...",
    "\u00a0": " ", "\u2022": " ", "\u00b7": " ", "\u00ab": '"', "\u00bb": '"',
}


def clean_text(text):
    """Reduce arbitrary Unicode text to what the English front end understands."""
    out = []
    for ch in text:
        if ch in _PUNCT_MAP:
            out.append(_PUNCT_MAP[ch])
        elif ord(ch) < 128:
            out.append(ch if (ch >= " " or ch in "\n\t\r") else " ")
        else:
            base = "".join(c for c in unicodedata.normalize("NFKD", ch) if ord(c) < 128
                           and not unicodedata.combining(c))
            out.append(base if base else " ")
    return "".join(out)


class _DiphonePostLex(object):
    """CMUDiphoneVoicePostLexicalAnalyzer: ah -> aa, then the English fixes."""

    def __init__(self):
        self.english = PostLexicalAnalyzer()

    def process(self, utt):
        item = utt.get_relation(Relation.SEGMENT).head
        while item is not None:
            if item.features.get("name") == "ah":
                item.features["name"] = "aa"
            item = item.next
        self.english.process(utt)


class Kevin16(object):
    sample_rate = 16000

    def __init__(self, data_dir, db_path=None):
        r = lambda n: os.path.join(data_dir, n)
        self.features = {"silence": "pau"}
        self.pitch = 100.0
        self.pitch_range = 11.0
        self.pitch_shift = 1.0
        self.duration_stretch = 1.0
        self.lexicon = Lexicon(r("cmulex_compiled.txt"), r("cmulex_addenda.txt"), r("cmulex_lts.txt"))
        self.phone_set = PhoneSet(r("phoneset.txt"))
        pos = PartOfSpeech(r("part_of_speech.txt"))
        self._fp = make_processors(pos)
        db_path = db_path or r("cmu_us_kal16.bin")
        if db_path.endswith(".bin"):
            self.db = UnitDatabase.load_binary(db_path)
        else:
            self.db = UnitDatabase.load_text(db_path)
        self.processors = [
            TokenToWords(CART.from_file(r("nums_cart.txt")),
                         PronounceableFSM(r("prefix_fsm.txt"), True),
                         PronounceableFSM(r("suffix_fsm.txt"), False)),
            PartOfSpeechTagger(),
            Phraser(CART.from_file(r("phrasing_cart.txt"))),
            Segmenter(),
            PauseGenerator(),
            Intonator(CART.from_file(r("int_accent_cart.txt")), CART.from_file(r("int_tone_cart.txt"))),
            _DiphonePostLex(),
            Durator(CART.from_file(r("durz_cart.txt")), PhoneDurations(r("dur_stat.txt"))),
            ContourGenerator(r("f0_lr_terms.txt"), 170.0, 34.0),
            DiphoneUnitSelector(self.db),
            PitchmarkGenerator(),
            UnitConcatenator(),
        ]

    def get_feature_processor(self, name):
        return self._fp.get(name)

    def get_phone_feature(self, phone, feature):
        return self.phone_set.get_phone_feature(phone, feature)

    def set_rate(self, wpm):
        if 0 < wpm < 1000:
            self.duration_stretch = 150.0 / wpm

    def _utterance(self, tokens):
        utt = Utterance(self)
        rel = utt.create_relation(Relation.TOKEN)
        for tok in tokens:
            if len(tok.word) > 0:
                item = rel.append_item()
                f = item.features
                f["name"] = tok.word
                f["whitespace"] = tok.whitespace
                f["prepunctuation"] = tok.prepunctuation
                f["punc"] = tok.postpunctuation
                f["file_pos"] = tok.position
                f["line_number"] = tok.line
        return utt

    def synthesize_utterance(self, tokens):
        utt = self._utterance(tokens)
        for p in self.processors:
            p.process(utt)
        return utt.features.get("pcm")

    def speak(self, text):
        """Generator of array('h') chunks, one per sentence."""
        text = clean_text(text)
        if not any(c.isalnum() for c in text):
            return
        for tokens, first, last in split_utterances(text):
            if not tokens:
                continue
            try:
                pcm = self.synthesize_utterance(tokens)
            except Exception:
                pcm = None
                for tok in tokens:           # try the pieces one by one, skip what fails
                    try:
                        part = self.synthesize_utterance([tok])
                    except Exception:
                        continue
                    if part:
                        yield part
                continue
            if pcm:
                yield pcm
