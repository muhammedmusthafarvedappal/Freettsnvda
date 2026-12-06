# -*- coding: utf-8 -*-
"""Utterance / Relation / Item data model (port of com.sun.speech.freetts)."""


class FeatureSet(dict):
    pass


class ItemContents(object):
    __slots__ = ("features", "relations")

    def __init__(self):
        self.features = FeatureSet()
        self.relations = {}


class Item(object):
    __slots__ = ("owner", "contents", "parent", "daughter", "next", "prev")

    def __init__(self, relation, shared=None):
        self.owner = relation
        self.contents = shared if shared is not None else ItemContents()
        self.parent = None
        self.daughter = None
        self.next = None
        self.prev = None
        self.contents.relations[relation.name] = self

    @property
    def features(self):
        return self.contents.features

    def get_item_as(self, relation_name):
        return self.contents.relations.get(relation_name)

    def has_daughters(self):
        return self.daughter is not None

    def get_last_daughter(self):
        d = self.daughter
        if d is None:
            return None
        while d.next is not None:
            d = d.next
        return d

    def get_parent(self):
        n = self
        while n.prev is not None:
            n = n.prev
        return n.parent

    def get_utterance(self):
        return self.owner.utterance

    def add_daughter(self, item=None):
        p = self.get_last_daughter()
        if p is not None:
            return p.append_item(item)
        contents = item.contents if item is not None else None
        new = Item(self.owner, contents)
        new.parent = self
        self.daughter = new
        return new

    def create_daughter(self):
        return self.add_daughter(None)

    def append_item(self, original=None):
        contents = original.contents if original is not None else None
        new = Item(self.owner, contents)
        new.next = self.next
        if self.next is not None:
            self.next.prev = new
        self.next = new
        new.prev = self
        if self.owner.tail is self:
            self.owner.tail = new
        return new

    def prepend_item(self, original=None):
        contents = original.contents if original is not None else None
        new = Item(self.owner, contents)
        new.prev = self.prev
        if self.prev is not None:
            self.prev.next = new
        new.next = self
        self.prev = new
        if self.parent is not None:
            self.parent.daughter = new
            new.parent = self.parent
            self.parent = None
        if self.owner.head is self:
            self.owner.head = new
        return new

    def equals_shared(self, other):
        return other is not None and self.contents is other.contents

    def find_item(self, path):
        pitem = self
        if path is None:
            return self
        toks = path.replace(":", ".").split(".")
        i = 0
        while pitem is not None and i < len(toks):
            t = toks[i]
            i += 1
            if t == "n":
                pitem = pitem.next
            elif t == "p":
                pitem = pitem.prev
            elif t == "nn":
                pitem = pitem.next
                if pitem is not None:
                    pitem = pitem.next
            elif t == "pp":
                pitem = pitem.prev
                if pitem is not None:
                    pitem = pitem.prev
            elif t == "parent":
                pitem = pitem.get_parent()
            elif t in ("daughter", "daughter1"):
                pitem = pitem.daughter
            elif t == "daughtern":
                pitem = pitem.get_last_daughter()
            elif t == "R":
                name = toks[i]
                i += 1
                pitem = pitem.contents.relations.get(name)
            else:
                raise ValueError("findItem: bad feature %s in %s" % (t, path))
        return pitem

    def find_feature(self, path_and_feature):
        cached = _PATHS.get(path_and_feature)
        if cached is None:
            last = path_and_feature.rfind(".")
            if last == -1:
                cached = (None, path_and_feature)
            else:
                cached = (path_and_feature[:last], path_and_feature[last + 1:])
            _PATHS[path_and_feature] = cached
        path, feature = cached
        item = self.find_item(path)
        result = None
        if item is not None:
            fp = item.owner.utterance.voice.get_feature_processor(feature)
            if fp is not None:
                result = fp(item)
            else:
                result = item.features.get(feature)
        return "0" if result is None else result

    def __str__(self):
        n = self.features.get("name")
        return "" if n is None else str(n)

    __repr__ = __str__


_PATHS = {}


class Relation(object):
    TOKEN = "Token"
    WORD = "Word"
    PHRASE = "Phrase"
    SEGMENT = "Segment"
    SYLLABLE = "Syllable"
    SYLLABLE_STRUCTURE = "SylStructure"
    TARGET = "Target"
    UNIT = "Unit"

    def __init__(self, name, utterance):
        self.name = name
        self.utterance = utterance
        self.head = None
        self.tail = None

    def append_item(self, original=None):
        contents = original.contents if original is not None else None
        new = Item(self, contents)
        if self.head is None:
            self.head = new
        if self.tail is not None:
            self.tail.next = new
            new.prev = self.tail
        self.tail = new
        return new


class Utterance(object):
    def __init__(self, voice):
        self.voice = voice
        self.features = FeatureSet()
        self.relations = {}

    def create_relation(self, name):
        r = Relation(name, self)
        self.relations[name] = r
        return r

    def get_relation(self, name):
        return self.relations.get(name)
