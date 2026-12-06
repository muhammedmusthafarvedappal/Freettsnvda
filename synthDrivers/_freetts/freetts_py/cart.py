# -*- coding: utf-8 -*-
"""Classification and regression trees (port of freetts.cart.CARTImpl)."""
import re


def jstr(v):
    """Java style toString for the value types used in CART files."""
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e7:
            return "%.1f" % v
        return repr(v)
    return str(v)


def _parse_value(s):
    op = s.index("(")
    typ = s[:op]
    val = s[op + 1:-1]
    if typ == "String":
        return val
    if typ == "Float":
        return float(val)
    if typ == "Integer":
        return int(val)
    if typ == "List":
        return [int(round(float(x))) for x in val.split(",") if x != ""]
    raise ValueError("Unknown type: " + typ)


class CART(object):
    def __init__(self, lines):
        self.nodes = []
        for line in lines:
            if line.startswith("***") or not line.strip():
                continue
            t = line.split()
            kind = t[0]
            if kind == "TOTAL":
                continue
            elif kind == "LEAF":
                self.nodes.append(("L", _parse_value(t[1])))
            elif kind == "NODE":
                feature, operand, value, qfalse = t[1], t[2], _parse_value(t[3]), int(t[4])
                idx = len(self.nodes)
                if operand == "MATCHES":
                    self.nodes.append(("M", feature, re.compile(jstr(value)), idx + 1, qfalse))
                elif operand in ("<", ">", "="):
                    fv = float(value) if operand in "<>" else None
                    self.nodes.append(("C", feature, operand, value, fv, jstr(value), idx + 1, qfalse))
                else:
                    raise ValueError("Invalid comparison type: " + operand)
            else:
                raise ValueError("Invalid CART type: " + kind)

    @classmethod
    def from_file(cls, path):
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return cls(f.read().split("\n"))

    def interpret(self, item):
        nodes = self.nodes
        i = 0
        while True:
            n = nodes[i]
            k = n[0]
            if k == "L":
                return n[1]
            val = item.find_feature(n[1])
            if k == "M":
                i = n[3] if n[2].fullmatch(jstr(val)) else n[4]
            else:
                op = n[2]
                if op == "=":
                    i = n[6] if jstr(val) == n[5] else n[7]
                else:
                    try:
                        f = float(val)
                    except (TypeError, ValueError):
                        f = 0.0
                    if op == "<":
                        i = n[6] if f < n[4] else n[7]
                    else:
                        i = n[6] if f > n[4] else n[7]
