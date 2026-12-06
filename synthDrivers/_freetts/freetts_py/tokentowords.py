# -*- coding: utf-8 -*-
"""TokenToWords (port of en.us.TokenToWords) and PronounceableFSM."""
import re

from .core import Relation
from . import numbers as nx
from .numbers import WordRelation, is_digit
from .us_states import US_STATES


class PronounceableFSM(object):
    def __init__(self, path, scan_from_front):
        self.scan_from_front = scan_from_front
        self.vocab = 0
        self.transitions = []
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f.read().split("\n"):
                if line.startswith("***"):
                    continue
                if line.startswith("VOCAB_SIZE"):
                    self.vocab = int(line.split()[-1])
                elif line.startswith("TRANSITIONS"):
                    self.transitions = [int(x) for x in line.split()[1:]]

    def _transition(self, state, symbol):
        tr, v = self.transitions, self.vocab
        for i in range(state, len(tr)):
            if tr[i] % v == symbol:
                return tr[i] // v
        return -1

    def accept(self, s):
        state = self._transition(0, ord("#"))
        left_end = len(s) - 1
        i = 0 if self.scan_from_front else left_end
        while 0 <= i <= left_end:
            c = s[i]
            if c == "n" or c == "m":
                symbol = ord("N")
            elif c in "aeiouy":
                symbol = ord("V")
            else:
                symbol = ord(c)
            state = self._transition(state, symbol)
            if state == -1:
                return False
            if symbol == ord("V"):
                return True
            i += 1 if self.scan_from_front else -1
        return False


ALPHABET = re.compile(r"[A-Za-z]+")
COMMAINT = re.compile(r"[0-9][0-9]?[0-9]?,([0-9][0-9][0-9],)*[0-9][0-9][0-9](\.[0-9]+)?")
DIGITS2DASH = re.compile(r"[0-9]+(-[0-9]+)(-[0-9]+)+")
DIGITS = re.compile(r"[0-9][0-9]*")
DIGITSSLASH = re.compile(r"[0-9]+/[0-9]+")
DOTTED = re.compile(r"([A-Za-z]\.)*[A-Za-z]")
DOUBLE = re.compile(r"-?(([0-9]+\.[0-9]*)|([0-9]+)|(\.[0-9]+))([eE][-+]?[0-9]+)?")
DRST = re.compile(r"([dD][Rr]|[Ss][Tt])")
FOURD = re.compile(r"[0-9][0-9][0-9][0-9]")
ILLION = re.compile(r".*illion")
NUMTIME = re.compile(r"((0[0-2])|(1[0-9])):([0-5][0-9])")
NUMESS = re.compile(r"[0-9]+s")
ORDINAL = re.compile(r"[0-9][0-9,]*(th|TH|st|ST|nd|ND|rd|RD)")
ROMAN = re.compile(r"(II?I?|IV|VI?I?I?|IX|X[VIX]*)")
SEVEN = re.compile(r"[0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]")
THREED = re.compile(r"[0-9][0-9][0-9]")
USMONEY = re.compile(r"\$[0-9,]+(\.[0-9]+)?")


def _m(p, s):
    return p.fullmatch(s) is not None


KING_NAMES = set("louis henry charles philip george edward pius william richard ptolemy john paul peter "
                 "nicholas frederick james alfonso ivan napoleon leo gregory catherine alexandria pierre "
                 "elizabeth mary".split())
KING_TITLES = set("king queen pope duke tsar emperor shah caesar duchess tsarina empress baron baroness "
                  "sultan count countess".split())
SECTION_TYPES = set("section chapter part phrase verse scene act book volume chap war apollo trek "
                    "fortran".split())
POSTROPHES = ("'s", "'ll", "'ve", "'d")


def _upper(c):
    return "A" <= c <= "Z"


def _lower(c):
    return "a" <= c <= "z"


def _letter(c):
    return _upper(c) or _lower(c)


class TokenToWords(object):
    def __init__(self, numbers_cart, prefix_fsm, suffix_fsm):
        self.cart = numbers_cart
        self.prefix = prefix_fsm
        self.suffix = suffix_fsm
        self.token_item = None
        self.wr = None

    def process(self, utt):
        token_rel = utt.get_relation(Relation.TOKEN)
        if token_rel is None:
            raise RuntimeError("TokenToWords: Token relation does not exist")
        self.wr = WordRelation(utt.create_relation(Relation.WORD), self)
        item = token_rel.head
        while item is not None:
            self.token_item = item
            self._token_to_words(item.features["name"])
            item = item.next

    def _ff(self, path):
        return str(self.token_item.find_feature(path))

    def _is_pronounceable(self, word):
        w = word.lower()
        return self.prefix.accept(w) and self.suffix.accept(w)

    def _matches_part_phone(self, tv):
        n_name = self._ff("n.name")
        nn_name = self._ff("n.n.name")
        p_name = self._ff("p.name")
        pp_name = self._ff("p.p.name")
        three_p = _m(THREED, p_name)
        return ((_m(THREED, tv) and
                 ((not _m(DIGITS, p_name) and _m(THREED, n_name) and _m(FOURD, nn_name)) or
                  _m(SEVEN, n_name) or
                  (not _m(DIGITS, pp_name) and three_p and _m(FOURD, n_name)))) or
                (_m(FOURD, tv) and (not _m(DIGITS, n_name) and three_p and _m(THREED, pp_name))))

    def _token_to_words(self, tv):
        wr = self.wr
        ti = self.token_item
        tf = ti.features
        item_name = tf["name"]
        n = len(tv)
        if "phones" in tf:
            wr.add_word(tv)
        elif tv in ("a", "A") and (ti.next is None or tv != item_name or self._ff("punc") != ""):
            wr.add_word("_a")
        elif _m(ALPHABET, tv):
            if _m(ROMAN, tv):
                self._roman_to_words(tv)
            elif _m(ILLION, tv) and _m(USMONEY, self._ff("p.name")):
                wr.add_word(tv)
                wr.add_word("dollars")
            elif _m(DRST, tv):
                self._drst_to_words(tv)
            elif tv == "Mr":
                tf["punc"] = ""
                wr.add_word("mister")
            elif tv == "Mrs":
                tf["punc"] = ""
                wr.add_word("missus")
            elif n == 1 and _upper(tv[0]) and self._ff("n.whitespace") == " " and \
                    _upper(self._ff("n.name")[0]):
                tf["punc"] = ""
                a = tv.lower()
                wr.add_word("_a" if a == "a" else a)
            elif self._is_state_name(tv):
                pass
            elif n > 1 and not self._is_pronounceable(tv):
                nx.expand_letters(tv, wr)
            else:
                wr.add_word(tv.lower())
        elif _m(DOTTED, tv):
            nx.expand_letters(tv.replace(".", ""), wr)
        elif _m(COMMAINT, tv):
            nx.expand_real(tv.replace(",", ""), wr)
        elif _m(SEVEN, tv):
            i = tv.index("-")
            nx.expand_digits(tv[:i], wr)
            wr.add_break()
            nx.expand_digits(tv[i + 1:], wr)
        elif self._matches_part_phone(tv):
            if self._ff("punc") == "":
                ti.features["punc"] = ","
            nx.expand_digits(tv, wr)
            wr.add_break()
        elif _m(NUMTIME, tv):
            i = tv.index(":")
            nx.expand_number(tv[:i], wr)
            if tv[i + 1:] != "00":
                nx.expand_id(tv[i + 1:], wr)
        elif _m(DIGITS2DASH, tv):
            self._digits_dash(tv)
        elif _m(DIGITS, tv):
            self._digits_to_words(tv)
        elif n == 1 and _upper(tv[0]) and self._ff("n.whitespace") == " " and \
                _upper(self._ff("n.name")[0]):
            tf["punc"] = ""
            a = tv.lower()
            wr.add_word("_a" if a == "a" else a)
        elif _m(DOUBLE, tv):
            nx.expand_real(tv, wr)
        elif _m(ORDINAL, tv):
            nx.expand_ordinal(tv[:n - 2], wr)
        elif _m(USMONEY, tv):
            self._us_money(tv)
        elif n > 0 and tv[-1] == "%":
            self._token_to_words(tv[:n - 1])
            wr.add_word("per")
            wr.add_word("cent")
        elif _m(NUMESS, tv):
            self._token_to_words(tv[:n - 1])
            wr.add_word("'s")
        elif "'" in tv:
            self._apostrophe(tv)
        elif _m(DIGITSSLASH, tv) and tv == item_name:
            self._digits_slash(tv)
        elif "-" in tv:
            self._dash(tv)
        elif n > 1 and not _m(ALPHABET, tv):
            self._not_just_alphas(tv)
        else:
            wr.add_word(tv.lower())

    def _digits_dash(self, tv):
        a = 0
        n = len(tv)
        for p in range(n + 1):
            if p == n or tv[p] == "-":
                nx.expand_digits(tv[a:p], self.wr)
                self.wr.add_break()
                a = p + 1

    def _digits_to_words(self, tv):
        fs = self.token_item.features
        nsw = fs.get("nsw", "")
        if nsw == "nide":
            nx.expand_id(tv, self.wr)
            return
        rname = fs["name"]
        if tv == rname:
            dtype = self.cart.interpret(self.token_item)
        else:
            fs["name"] = tv
            dtype = self.cart.interpret(self.token_item)
            fs["name"] = rname
        if dtype == "ordinal":
            nx.expand_ordinal(tv, self.wr)
        elif dtype == "digits":
            nx.expand_digits(tv, self.wr)
        elif dtype == "year":
            nx.expand_id(tv, self.wr)
        else:
            nx.expand_number(tv, self.wr)

    def _roman_to_words(self, roman):
        if self._ff("p.punc") == "":
            n = str(nx.expand_roman(roman))
            if self._king_like():
                self.wr.add_word("the")
                nx.expand_ordinal(n, self.wr)
            elif self._section_like():
                nx.expand_number(n, self.wr)
            else:
                nx.expand_letters(roman, self.wr)
        else:
            nx.expand_letters(roman, self.wr)

    def _king_like(self):
        if self._ff("p.name").lower() in KING_NAMES:
            return True
        return self._ff("p.p.name").lower() in KING_TITLES

    def _section_like(self):
        return self._ff("p.name").lower() in SECTION_TYPES

    def _drst_to_words(self, s):
        if s[0] in "sS":
            street, saint = "street", "saint"
        else:
            street, saint = "drive", "doctor"
        fs = self.token_item.features
        punctuation = fs.get("punc")
        feat_punc = self._ff("punc")
        if self.token_item.next is None or "," in (punctuation or ""):
            self.wr.add_word(street)
        elif feat_punc == ",":
            self.wr.add_word(saint)
        else:
            p0 = self._ff("p.name")[0]
            n0 = self._ff("n.name")[0]
            if _upper(p0) and _lower(n0):
                self.wr.add_word(street)
            elif is_digit(p0) and _lower(n0):
                self.wr.add_word(street)
            elif _lower(p0) and _upper(n0):
                self.wr.add_word(saint)
            elif self._ff("n.whitespace") == " ":
                self.wr.add_word(saint)
            else:
                self.wr.add_word(street)
        if punctuation == ".":
            fs["punc"] = ""

    def _us_money(self, tv):
        wr = self.wr
        dot = tv.find(".")
        if _m(ILLION, self._ff("n.name")):
            nx.expand_real(tv[1:], wr)
        elif dot == -1:
            a = tv[1:]
            self._token_to_words(a)
            wr.add_word("dollar" if a == "1" else "dollars")
        elif dot == len(tv) - 1 or (len(tv) - dot) > 3:
            nx.expand_real(tv[1:], wr)
            wr.add_word("dollars")
        else:
            a = tv[1:dot].replace(",", "")
            b = tv[dot + 1:]
            nx.expand_number(a, wr)
            wr.add_word("dollar" if a == "1" else "dollars")
            if b != "00":
                nx.expand_number(b, wr)
                wr.add_word("cent" if b == "01" else "cents")

    def _apostrophe(self, tv):
        i = tv.index("'")
        b = tv[i:].lower()
        if b in POSTROPHES:
            self._token_to_words(tv[:i])
            self.wr.add_word(b)
        elif b == "'tve":
            self._token_to_words(tv[:i - 2])
            self.wr.add_word("'ve")
        else:
            self._token_to_words(tv[:i] + tv[i + 1:])

    def _digits_slash(self, tv):
        i = tv.index("/")
        a, b = tv[:i], tv[i + 1:]
        wr = self.wr
        if _m(DIGITS, self._ff("p.name")) and self.token_item.prev is not None:
            wr.add_word("and")
        if a == "1" and b == "2":
            wr.add_word("a")
            wr.add_word("half")
        elif int(a) < int(b):
            nx.expand_number(a, wr)
            nx.expand_ordinal(b, wr)
            if int(a) > 1:
                wr.add_word("'s")
        else:
            nx.expand_number(a, wr)
            wr.add_word("slash")
            nx.expand_number(b, wr)

    def _dash(self, tv):
        i = tv.index("-")
        a, b = tv[:i], tv[i + 1:]
        if _m(DIGITS, a) and _m(DIGITS, b):
            fs = self.token_item.features
            fs["name"] = a
            self._token_to_words(a)
            self.wr.add_word("to")
            fs["name"] = b
            self._token_to_words(b)
            fs["name"] = ""
        else:
            self._token_to_words(a)
            self._token_to_words(b)

    @staticmethod
    def _splittable(text, i):
        c0, c1 = text[i], text[i + 1]
        if _letter(c0) and _letter(c1):
            return False
        if is_digit(c0) and is_digit(c1):
            return False
        return True

    def _not_just_alphas(self, tv):
        n = len(tv)
        index = 0
        while index < n - 1:
            if self._splittable(tv, index):
                break
            index += 1
        a = tv[:index + 1]
        b = tv[index + 1:]
        if not b:                      # cannot split any further
            self.wr.add_word(tv.lower())
            return
        self.token_item.features["nsw"] = "nide"
        self._token_to_words(a)
        self._token_to_words(b)

    def _is_state_name(self, tv):
        state = US_STATES.get(tv)
        if state is None:
            return False
        if state[1] == "ambiguous":
            previous = self._ff("p.name")
            nxt = self._ff("n.name")
            fs = self.token_item.features
            prev_city = (_upper(previous[0]) and len(previous) > 2 and _m(ALPHABET, previous)
                         and self._ff("p.punc") == ",")
            next_good = (_lower(nxt[0]) or self.token_item.next is None or fs.get("punc") == "."
                         or (len(nxt) in (5, 10) and _m(DIGITS, nxt)))
            expand = prev_city and next_good
        else:
            expand = True
        if expand:
            for w in state[2:]:
                if w:
                    self.wr.add_word(w)
            return True
        return False
