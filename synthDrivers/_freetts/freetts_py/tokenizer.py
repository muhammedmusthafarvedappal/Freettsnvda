# -*- coding: utf-8 -*-
"""Tokenizer (port of en.TokenizerImpl) and utterance splitting (Voice.FreeTTSSpeakableTokenizer)."""

WHITESPACE = " \t\n\r"
SINGLE_CHAR = "(){}[]"
PREPUNCT = "\"'`({["
POSTPUNCT = "\"'`.,:;!?(){}[]"


class Token(object):
    __slots__ = ("word", "whitespace", "prepunctuation", "postpunctuation", "position", "line")

    def __init__(self):
        self.word = ""
        self.whitespace = ""
        self.prepunctuation = ""
        self.postpunctuation = ""
        self.position = 0
        self.line = 0


class Tokenizer(object):
    def __init__(self, text):
        self.text = text
        self.pos = 0
        self.n = len(text)
        self.line = 0
        self.token = None
        self.last_token = None

    def has_more_tokens(self):
        return self.pos < self.n

    def _of_class(self, cls):
        s = self.pos
        t, n = self.text, self.n
        i = s
        while i < n and t[i] in cls and t[i] not in SINGLE_CHAR:
            i += 1
        self.line += t.count("\n", s, i)
        self.pos = i
        return t[s:i]

    def _not_of_class(self, cls):
        s = self.pos
        t, n = self.text, self.n
        i = s
        while i < n and t[i] not in cls and t[i] not in SINGLE_CHAR:
            i += 1
        self.pos = i
        return t[s:i]

    def get_next_token(self):
        self.last_token = self.token
        tok = Token()
        self.token = tok
        tok.whitespace = self._of_class(WHITESPACE)
        tok.prepunctuation = self._of_class(PREPUNCT)
        if self.pos < self.n and self.text[self.pos] in SINGLE_CHAR:
            tok.word = self.text[self.pos]
            self.pos += 1
        else:
            tok.word = self._not_of_class(WHITESPACE)
        tok.position = self.pos
        tok.line = self.line
        word = tok.word
        length = len(word)
        position = length - 1
        while position > 0 and word[position] in POSTPUNCT:
            position -= 1
        if length - 1 != position:
            tok.postpunctuation = word[position + 1:]
            tok.word = word[:position + 1]
        else:
            tok.postpunctuation = ""
        return tok

    def is_break(self):
        tok, last = self.token, self.last_token
        if last is None or tok is None:
            return False
        ws = tok.whitespace
        lpp = last.postpunctuation
        if ws.find("\n") != ws.rfind("\n"):
            return True
        if ":" in lpp or "?" in lpp or "!" in lpp:
            return True
        first_upper = tok.word[:1].isupper()
        if "." in lpp and len(ws) > 1 and first_upper:
            return True
        lw = last.word
        if "." in lpp and first_upper and not (
                (lw[-1:].isupper()) or (len(lw) < 4 and lw[:1].isupper())):
            return True
        return False


def split_utterances(text):
    """Yield (tokens, is_first, is_last) like Voice.FreeTTSSpeakableTokenizer."""
    tk = Tokenizer(text)
    first = True
    saved = None
    while saved is not None or tk.has_more_tokens():
        tokens = []
        if saved is not None:
            tokens.append(saved)
            saved = None
        while tk.has_more_tokens():
            tok = tk.get_next_token()
            if len(tok.word) == 0 or len(tokens) > 500 or tk.is_break():
                saved = tok
                break
            tokens.append(tok)
        last = (not tk.has_more_tokens()) and (saved is None or len(saved.word) == 0)
        yield tokens, first, last
        first = False
