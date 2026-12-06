# -*- coding: utf-8 -*-
"""Segmenter, PauseGenerator, PostLexicalAnalyzer and ContourGenerator."""
from .core import Relation
from .basic import _lines


class PartOfSpeechTagger(object):
    def process(self, utt):
        pass


class Segmenter(object):
    def process(self, utt):
        syl = utt.create_relation(Relation.SYLLABLE)
        sylstructure = utt.create_relation(Relation.SYLLABLE_STRUCTURE)
        seg = utt.create_relation(Relation.SEGMENT)
        lex = utt.voice.lexicon
        word = utt.get_relation(Relation.WORD).head
        while word is not None:
            ssword = sylstructure.append_item(word)
            sylitem = None
            sssyl = None
            stress = "0"
            syllable_list = None
            token = word.get_item_as("Token")
            phones = None
            if token is not None:
                parent = token.get_parent()
                if parent is not None and "phones" in parent.features:
                    phones = list(parent.features["phones"])
            if phones is None:
                phones = lex.get_phones(str(word), None)
            for j in range(len(phones)):
                if sylitem is None:
                    sylitem = syl.append_item()
                    sssyl = ssword.add_daughter(sylitem)
                    stress = "0"
                    syllable_list = []
                segitem = seg.append_item()
                p = phones[j]
                if p.endswith("1"):
                    stress = "1"
                    p = p[:-1]
                    phones[j] = p
                segitem.features["name"] = p
                sssyl.add_daughter(segitem)
                syllable_list.append(p)
                if lex.is_syllable_boundary(syllable_list, phones, j + 1):
                    sylitem = None
                    if sssyl is not None:
                        sssyl.features["stress"] = stress
            word = word.next


class PauseGenerator(object):
    SEG_PATH = "R:SylStructure.daughtern.daughtern.R:Segment"

    def process(self, utt):
        silence = utt.voice.features.get("silence")
        phrase_head = utt.get_relation(Relation.PHRASE).head
        if phrase_head is None:
            return
        segment = utt.get_relation(Relation.SEGMENT)
        s = segment.head
        if s is None:
            s = segment.append_item(None)
        else:
            s = s.prepend_item(None)
        s.features["name"] = silence
        phrase = phrase_head
        while phrase is not None:
            word = phrase.get_last_daughter()
            while word is not None:
                seg = word.find_item(self.SEG_PATH)
                if seg is not None:
                    pause = seg.append_item(None)
                    pause.features["name"] = silence
                    break
                word = word.prev
            phrase = phrase.next


class PostLexicalAnalyzer(object):
    WORD_PATH = "R:SylStructure.parent.parent.name"

    def process(self, utt):
        self._fix_apostrophe(utt)
        self._fix_the_iy(utt)

    def _fix_apostrophe(self, utt):
        voice = utt.voice
        item = utt.get_relation(Relation.SEGMENT).head
        while item is not None:
            word = str(item.find_feature(self.WORD_PATH))
            if word == "'s":
                pname = str(item.prev)
                ctype = voice.get_phone_feature(pname, "ctype") or ""
                cplace = voice.get_phone_feature(pname, "cplace") or ""
                if ctype != "" and ctype in "fa" and not (cplace != "" and cplace in "dbg"):
                    self._prepend_schwa(item)
                elif voice.get_phone_feature(pname, "cvox") == "-":
                    item.features["name"] = "s"
            elif word in ("'ve", "'ll", "'d"):
                if item.find_feature("p.ph_vc") == "-":
                    self._prepend_schwa(item)
            item = item.next

    @staticmethod
    def _prepend_schwa(item):
        schwa = item.prepend_item(None)
        schwa.features["name"] = "ax"
        item.get_item_as(Relation.SYLLABLE_STRUCTURE).prepend_item(schwa)

    def _fix_the_iy(self, utt):
        item = utt.get_relation(Relation.SEGMENT).head
        while item is not None:
            if str(item) == "ax":
                word = str(item.find_feature(self.WORD_PATH))
                if word == "the" and item.find_feature("n.ph_vc") == "+":
                    item.features["name"] = "iy"
            item = item.next


class _Term(object):
    def __init__(self, feature, start, mid, end, typ):
        self.feature = feature
        self.start = start
        self.mid = mid
        self.end = end
        self.type = typ


class ContourGenerator(object):
    END_PATH = "R:SylStructure.daughter.R:Segment.p.end"
    LAST_DAUGHTER_END = "R:SylStructure.daughtern.end"
    POST_BREAK = "R:SylStructure.daughter.R:Segment.p.name"
    PRE_BREAK = "R:SylStructure.daughtern.R:Segment.n.name"
    VOWEL_MID = "R:Segment.p.end"
    LOCAL_SHIFT = "R:SylStructure.parent.R:Token.parent.local_f0_shift"
    LOCAL_RANGE = "R:SylStructure.parent.R:Token.parent.local_f0_range"

    def __init__(self, path, model_mean, model_stddev):
        self.model_mean = model_mean
        self.model_stddev = model_stddev
        self.terms = []
        for line in _lines(path):
            t = line.split()
            typ = None if t[4] == "null" else t[4]
            self.terms.append(_Term(t[0], float(t[1]), float(t[2]), float(t[3]), typ))

    def _map_f0(self, val, mean, stddev):
        return (((val - self.model_mean) / self.model_stddev) * stddev) + mean

    def _apply_lr(self, syl):
        t0 = self.terms[0]
        start, mid, end = t0.start, t0.mid, t0.end
        for term in self.terms[1:]:
            value = syl.find_feature(term.feature)
            if term.type is not None:
                fv = 1.0 if str(value) == term.type else 0.0
            else:
                fv = float(str(value))
            start += fv * term.start
            mid += fv * term.mid
            end += fv * term.end
        return start, mid, end

    def _vowel_mid(self, syl):
        voice = syl.get_utterance().voice
        first = syl.get_item_as(Relation.SYLLABLE_STRUCTURE).daughter
        seg = first
        while seg is not None:
            if voice.get_phone_feature(str(seg), "vc") == "+":
                return (float(seg.features["end"]) + float(seg.find_feature(self.VOWEL_MID))) / 2.0
            seg = seg.next
        if first is None:
            return 0.0
        return (float(first.features["end"]) + float(first.find_feature(self.VOWEL_MID))) / 2.0

    @staticmethod
    def _add_target(target, pos, f0):
        item = target.append_item()
        item.features["pos"] = float(pos)
        item.features["f0"] = 500.0 if f0 > 500.0 else (50.0 if f0 < 50.0 else float(f0))

    def process(self, utt):
        voice = utt.voice
        mean = voice.pitch * voice.pitch_shift
        stddev = voice.pitch_range
        target = utt.create_relation(Relation.TARGET)
        lend = 0.0
        syl = utt.get_relation(Relation.SYLLABLE).head
        while syl is not None:
            if syl.get_item_as(Relation.SYLLABLE_STRUCTURE).has_daughters():
                local_mean = float(str(syl.find_feature(self.LOCAL_SHIFT)))
                local_mean = mean if local_mean == 0.0 else local_mean * mean
                local_std = float(str(syl.find_feature(self.LOCAL_RANGE)))
                if local_std == 0.0:
                    local_std = stddev
                istart, imid, iend = self._apply_lr(syl)
                post_break = syl.prev is None or str(syl.find_feature(self.POST_BREAK)) == "pau"
                if post_break:
                    lend = self._map_f0(istart, local_mean, local_std)
                val = float(syl.find_feature(self.END_PATH))
                self._add_target(target, val,
                                 self._map_f0((istart + lend) / 2.0, local_mean, local_std))
                self._add_target(target, self._vowel_mid(syl),
                                 self._map_f0(imid, local_mean, local_std))
                lend = self._map_f0(iend, local_mean, local_std)
                pre_break = syl.next is None or str(syl.find_feature(self.PRE_BREAK)) == "pau"
                if pre_break:
                    ev = float(syl.find_feature(self.LAST_DAUGHTER_END))
                    self._add_target(target, ev, self._map_f0(iend, local_mean, local_std))
            syl = syl.next
        if utt.get_relation(Relation.SEGMENT).head is not None:
            first = target.head
            if first is None:
                self._add_target(target, 0, mean)
            elif first.features["pos"] > 0:
                new = first.prepend_item(None)
                new.features["pos"] = 0.0
                new.features["f0"] = first.features["f0"]
            last = target.tail
            last_seg = utt.get_relation(Relation.SEGMENT).tail
            seg_end = 0.0
            if last_seg is not None:
                seg_end = float(last_seg.features["end"])
            if last.features["pos"] < seg_end:
                self._add_target(target, seg_end, last.features["f0"])
