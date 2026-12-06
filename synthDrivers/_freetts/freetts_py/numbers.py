# -*- coding: utf-8 -*-
"""Number expansion (port of en.us.NumberExpander) and the word relation builder."""

DIGIT2NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
DIGIT2TEEN = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
              "seventeen", "eighteen", "nineteen"]
DIGIT2ENTY = ["zero", "ten", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
              "eighty", "ninety"]
ORD2NUM = ["zeroth", "first", "second", "third", "fourth", "fifth", "sixth", "seventh",
           "eighth", "ninth"]
ORD2TEEN = ["tenth", "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth",
            "sixteenth", "seventeenth", "eighteenth", "nineteenth"]
ORD2ENTY = ["zeroth", "tenth", "twentieth", "thirtieth", "fortieth", "fiftieth", "sixtieth",
            "seventieth", "eightieth", "ninetieth"]


def is_digit(ch):
    return "0" <= ch <= "9"


class WordRelation(object):
    def __init__(self, relation, token_to_words):
        self.relation = relation
        self.ttw = token_to_words

    def add_break(self):
        w = self.relation.tail
        if w is not None:
            w.features["break"] = "1"

    def add_word(self, word):
        token_item = self.ttw.token_item
        word_item = token_item.create_daughter()
        word_item.features["name"] = word
        self.relation.append_item(word_item)

    def set_last_word(self, word):
        self.relation.tail.features["name"] = word

    @property
    def tail(self):
        return self.relation.tail


def expand_number(s, wr):
    n = len(s)
    if n == 0:
        return
    if n == 1:
        expand_digits(s, wr)
    elif n == 2:
        _expand2(s, wr)
    elif n == 3:
        _expand3(s, wr)
    elif n < 7:
        _expand_large(s, "thousand", 3, wr)
    elif n < 10:
        _expand_large(s, "million", 6, wr)
    elif n < 13:
        _expand_large(s, "billion", 9, wr)
    else:
        expand_digits(s, wr)


def _expand2(s, wr):
    if s[0] == "0":
        if s[1] != "0":
            wr.add_word(DIGIT2NUM[int(s[1])])
    elif s[1] == "0":
        wr.add_word(DIGIT2ENTY[int(s[0])])
    elif s[0] == "1":
        wr.add_word(DIGIT2TEEN[int(s[1])])
    else:
        wr.add_word(DIGIT2ENTY[int(s[0])])
        expand_digits(s[1:], wr)


def _expand3(s, wr):
    if s[0] == "0":
        expand_number(s[1:], wr)
    else:
        wr.add_word(DIGIT2NUM[int(s[0])])
        wr.add_word("hundred")
        expand_number(s[1:], wr)


def _expand_large(s, order, zeros, wr):
    i = len(s) - zeros
    part = s[:i]
    old_tail = wr.tail
    expand_number(part, wr)
    if wr.tail is old_tail:
        expand_number(s[i:], wr)
    else:
        wr.add_word(order)
        expand_number(s[i:], wr)


def expand_digits(s, wr):
    for ch in s:
        if is_digit(ch):
            wr.add_word(DIGIT2NUM[int(ch)])
        else:
            wr.add_word("umpty")


def _find(s, match, ret):
    for i, m in enumerate(match):
        if s == m:
            return ret[i] if i < len(ret) else None
    return None


def expand_ordinal(raw, wr):
    s = raw.replace(",", "")
    expand_number(s, wr)
    last = wr.tail
    if last is not None:
        ln = last.features["name"]
        o = _find(ln, DIGIT2NUM, ORD2NUM)
        if o is None:
            o = _find(ln, DIGIT2TEEN, ORD2TEEN)
        if o is None:
            o = _find(ln, DIGIT2ENTY, ORD2ENTY)
        if ln == "hundred":
            o = "hundredth"
        elif ln == "thousand":
            o = "thousandth"
        elif ln == "billion":
            o = "billionth"
        if o is not None:
            wr.set_last_word(o)


def expand_id(s, wr):
    n = len(s)
    if n == 4 and s[2] == "0" and s[3] == "0":
        if s[1] == "0":
            expand_number(s, wr)
        else:
            expand_number(s[:2], wr)
            wr.add_word("hundred")
    elif n == 2 and s[0] == "0":
        wr.add_word("oh")
        expand_digits(s[1:2], wr)
    elif (n == 4 and s[1] == "0") or n < 3:
        expand_number(s, wr)
    elif n % 2 == 1:
        wr.add_word(DIGIT2NUM[int(s[0])])
        expand_id(s[1:], wr)
    else:
        expand_number(s[:2], wr)
        expand_id(s[2:], wr)


def expand_real(s, wr):
    if s[0] == "-":
        wr.add_word("minus")
        expand_real(s[1:], wr)
        return
    if s[0] == "+":
        wr.add_word("plus")
        expand_real(s[1:], wr)
        return
    pos = s.find("e")
    if pos == -1:
        pos = s.find("E")
    if pos != -1:
        expand_real(s[:pos], wr)
        wr.add_word("e")
        expand_real(s[pos + 1:], wr)
        return
    pos = s.find(".")
    if pos != -1:
        before = s[:pos]
        if before:
            expand_real(before, wr)
        wr.add_word("point")
        after = s[pos + 1:]
        if after:
            expand_digits(after, wr)
        return
    expand_number(s, wr)


def expand_letters(letters, wr):
    letters = letters.lower()
    for c in letters:
        if is_digit(c):
            wr.add_word(DIGIT2NUM[int(c)])
        elif letters == "a":
            wr.add_word("_a")
        else:
            wr.add_word(c)


def expand_roman(roman):
    value = 0
    p = 0
    while p < len(roman):
        c = roman[p]
        if c == "X":
            value += 10
        elif c == "V":
            value += 5
        elif c == "I":
            if p + 1 < len(roman):
                p1 = roman[p + 1]
                if p1 == "V":
                    value += 4
                    p += 1
                elif p1 == "X":
                    value += 9
                    p += 1
                else:
                    value += 1
            else:
                value += 1
        p += 1
    return value
