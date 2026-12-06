# -*- coding: utf-8 -*-
"""Feature processors (port of en.us.FeatureProcessors). Each takes an Item and returns a value."""
import re

from .core import Relation

_DOUBLE = re.compile(r"-?(([0-9]+\.[0-9]*)|([0-9]+)|(\.[0-9]+))([eE][-+]?[0-9]+)?")
_DIGITS = re.compile(r"[0-9][0-9]*")
_MONTHS = set("jan january feb february mar march apr april may jun june jul july aug august "
              "sep september oct october nov november dec december".split())
_DAYS = set("sun sunday mon monday tue tuesday wed wednesday thu thursday fri friday sat "
            "saturday".split())

FIRST_SYLLABLE = "R:SylStructure.parent.R:Phrase.parent.daughter.R:SylStructure.daughter"
LAST_SYLLABLE = "R:SylStructure.parent.R:Phrase.parent.daughtern.R:SylStructure.daughter"
LAST_LAST_SYLLABLE = "R:SylStructure.parent.R:Phrase.parent.daughtern.R:SylStructure.daughtern"
SUB_PHRASE = "R:SylStructure.parent.R:Phrase.parent.p"


def _rail(v):
    return 19 if v > 19 else v


def _is_accented(item):
    f = item.features
    return "accent" in f or "endtone" in f


def phone_feature(item, name):
    return item.get_utterance().voice.get_phone_feature(str(item), name)


def word_break(item):
    ww = item.get_item_as(Relation.PHRASE)
    if ww is None or ww.next is not None:
        return "1"
    p = str(ww.get_parent())
    if p == "BB":
        return "4"
    if p == "B":
        return "3"
    return "1"


def word_punc(item):
    ww = item.get_item_as(Relation.TOKEN)
    if ww is not None and ww.next is not None:
        return ""
    if ww is not None and ww.get_parent() is not None:
        return ww.get_parent().features.get("punc")
    return ""


def _coda_ctype(seg, ctype):
    d = seg.get_item_as(Relation.SYLLABLE_STRUCTURE).get_parent().get_last_daughter()
    while d is not None:
        if phone_feature(d, "vc") == "+":
            return "0"
        if phone_feature(d, "ctype") == ctype:
            return "1"
        d = d.prev
    return "0"


def _onset_ctype(seg, ctype):
    d = seg.get_item_as(Relation.SYLLABLE_STRUCTURE).get_parent().daughter
    while d is not None:
        if phone_feature(d, "vc") == "+":
            return "0"
        if phone_feature(d, "ctype") == ctype:
            return "1"
        d = d.next
    return "0"


def make_processors(pos):
    P = {}
    P["word_break"] = word_break
    P["word_punc"] = word_punc
    P["gpos"] = lambda item: pos.get(str(item))

    def word_numsyls(item):
        c = 0
        d = item.get_item_as(Relation.SYLLABLE_STRUCTURE).daughter
        while d is not None:
            c += 1
            d = d.next
        return str(_rail(c))
    P["word_numsyls"] = word_numsyls

    def stressed_syl_in(item):
        c = 0
        ss = item.get_item_as(Relation.SYLLABLE)
        first = item.find_item(FIRST_SYLLABLE)
        p = ss.prev
        while p is not None and not p.equals_shared(first):
            if p.features.get("stress") == "1":
                c += 1
            p = p.prev
        return str(_rail(c))
    P["ssyl_in"] = stressed_syl_in

    def syl_in(item):
        c = 0
        ss = item.get_item_as(Relation.SYLLABLE)
        first = item.find_item(FIRST_SYLLABLE)
        p = ss
        while p is not None:
            if p.equals_shared(first):
                break
            p = p.prev
            c += 1
        return str(_rail(c))
    P["syl_in"] = syl_in

    def syl_out(item):
        c = 0
        ss = item.get_item_as(Relation.SYLLABLE)
        last = item.find_item(LAST_LAST_SYLLABLE)
        p = ss
        while p is not None:
            if p.equals_shared(last):
                break
            c += 1
            p = p.next
        return str(_rail(c))
    P["syl_out"] = syl_out

    def stressed_syl_out(item):
        c = 0
        ss = item.get_item_as(Relation.SYLLABLE)
        last = item.find_item(LAST_SYLLABLE)
        p = ss.next
        while p is not None:
            if p.features.get("stress") == "1":
                c += 1
            if p.equals_shared(last):
                break
            p = p.next
        return str(_rail(c))
    P["ssyl_out"] = stressed_syl_out

    def syl_break(syl):
        ss = syl.get_item_as(Relation.SYLLABLE_STRUCTURE)
        if ss is None:
            return "1"
        if ss.next is not None:
            return "0"
        if ss.get_parent() is None:
            return "1"
        return word_break(ss.get_parent())
    P["syl_break"] = syl_break
    P["old_syl_break"] = syl_break

    P["num_digits"] = lambda item: str(_rail(len(item.features.get("name"))))

    def month_range(item):
        v = int(item.features.get("name"))
        return "1" if 0 < v < 32 else "0"
    P["month_range"] = month_range

    def token_pos_guess(item):
        dc = item.features.get("name").lower()
        if _DIGITS.fullmatch(dc):
            return "numeric"
        if _DOUBLE.fullmatch(dc):
            return "number"
        if dc in _MONTHS:
            return "month"
        if dc in _DAYS:
            return "day"
        if dc == "a":
            return "a"
        if dc == "flight":
            return "flight"
        if dc == "to":
            return "to"
        return "_other_"
    P["token_pos_guess"] = token_pos_guess

    def segment_duration(seg):
        if seg is None:
            return "0"
        if seg.prev is None:
            return str(seg.features.get("end"))
        return str(float(seg.features["end"]) - float(seg.prev.features["end"]))
    P["segment_duration"] = segment_duration

    def sub_phrases(item):
        c = 0
        p = item.find_item(SUB_PHRASE)
        while p is not None:
            c += 1
            p = p.prev
        return str(_rail(c))
    P["sub_phrases"] = sub_phrases

    def asyl_in(item):
        c = 0
        ss = item.get_item_as(Relation.SYLLABLE)
        first = item.find_item(FIRST_SYLLABLE)
        p = ss
        while p is not None:
            if _is_accented(p):
                c += 1
            if p.equals_shared(first):
                break
            p = p.prev
        return str(_rail(c))
    P["asyl_in"] = asyl_in

    def last_accent(item):
        c = 0
        p = item.get_item_as(Relation.SYLLABLE)
        while p is not None:
            if _is_accented(p):
                break
            p = p.prev
            c += 1
        return str(_rail(c))
    P["last_accent"] = last_accent

    def pos_in_syl(item):
        c = -1
        p = item.get_item_as(Relation.SYLLABLE_STRUCTURE)
        while p is not None:
            c += 1
            p = p.prev
        return str(_rail(c))
    P["pos_in_syl"] = pos_in_syl

    def position_type(item):
        s = item.get_item_as(Relation.SYLLABLE_STRUCTURE)
        if s is None:
            return "single"
        if s.next is None:
            return "single" if s.prev is None else "final"
        if s.prev is None:
            return "initial"
        return "mid"
    P["position_type"] = position_type

    for name, feat in (("ph_cplace", "cplace"), ("ph_ctype", "ctype"), ("ph_cvox", "cvox"),
                       ("ph_vc", "vc"), ("ph_vfront", "vfront"), ("ph_vheight", "vheight"),
                       ("ph_vlng", "vlng"), ("ph_vrnd", "vrnd")):
        P[name] = (lambda f: (lambda item: phone_feature(item, f)))(feat)

    P["seg_coda_fric"] = lambda seg: _coda_ctype(seg, "f")
    P["seg_onset_fric"] = lambda seg: _onset_ctype(seg, "f")
    P["seg_coda_stop"] = lambda seg: _coda_ctype(seg, "s")
    P["seg_onset_stop"] = lambda seg: _onset_ctype(seg, "s")
    P["seg_coda_nasal"] = lambda seg: _coda_ctype(seg, "n")
    P["seg_onset_nasal"] = lambda seg: _onset_ctype(seg, "n")
    P["seg_coda_glide"] = lambda seg: _coda_ctype(seg, "l") if _coda_ctype(seg, "r") == "0" else "1"
    P["seg_onset_glide"] = lambda seg: _onset_ctype(seg, "l") if _onset_ctype(seg, "r") == "0" else "1"

    def seg_onsetcoda(seg):
        s = seg.get_item_as(Relation.SYLLABLE_STRUCTURE)
        if s is None:
            return "coda"
        s = s.next
        while s is not None:
            if phone_feature(s, "vc") == "+":
                return "onset"
            s = s.next
        return "coda"
    P["seg_onsetcoda"] = seg_onsetcoda

    def syl_onsetsize(syl):
        c = 0
        d = syl.get_item_as(Relation.SYLLABLE_STRUCTURE).daughter
        while d is not None:
            if phone_feature(d, "vc") == "+":
                break
            c += 1
            d = d.next
        return str(_rail(c))
    P["syl_onsetsize"] = syl_onsetsize

    def syl_codasize(syl):
        c = 0
        d = syl.get_item_as(Relation.SYLLABLE_STRUCTURE).get_last_daughter()
        while d is not None:
            if phone_feature(d, "vc") == "+":
                break
            d = d.prev
            c += 1
        return str(_rail(c))
    P["syl_codasize"] = syl_codasize

    P["accented"] = lambda item: "1" if _is_accented(item) else "0"
    return P
