# -*- coding: utf-8 -*-
"""DiphoneUnitSelector, DiphonePitchmarkGenerator, UnitConcatenator and the LPC synthesizer
(port of freetts.diphone.* and freetts.relp.*)."""
from array import array

from .core import Relation

_EXP_LUT = (0, 132, 396, 924, 1980, 4092, 8316, 16764)


def _ulaw_to_short(u):
    u = ~u
    sign = u & 0x80
    exponent = (u >> 4) & 0x07
    mantissa = u & 0x0F
    s = _EXP_LUT[exponent] + (mantissa << (exponent + 3))
    return -s if sign else s


RESIDUAL_LUT = [float(_ulaw_to_short(i)) for i in range(256)]
RESIDUAL_LUT[128] = float(_ulaw_to_short(255))
_PAD = bytes([128])


class DiphoneUnitSelector(object):
    def __init__(self, db):
        self.db = db

    def process(self, utt):
        db = self.db
        utt.features["sample_info"] = db
        seg_rel = utt.get_relation(Relation.SEGMENT)
        unit_rel = utt.create_relation(Relation.UNIT)
        rate = db.sample_rate
        s0 = seg_rel.head
        while s0 is not None and s0.next is not None:
            s1 = s0.next
            name = "%s-%s" % (s0.features["name"], s1.features["name"])
            end0 = float(s0.features["end"])
            u0 = self._unit(unit_rel, name, int(end0 * rate), 1)
            s0.add_daughter(u0)
            end1 = float(s1.features["end"])
            u1 = self._unit(unit_rel, name, int(((end0 + end1) / 2.0) * rate), 2)
            s1.add_daughter(u1)
            s0 = s1

    def _unit(self, unit_rel, name, target_end, part):
        d = self.db.get(name)
        item = unit_rel.append_item()
        item.features["name"] = name
        item.features["target_end"] = target_end
        item.features["unit"] = (d, part)
        return item


class PitchmarkGenerator(object):
    def process(self, utt):
        target = utt.get_relation(Relation.TARGET)
        if target is None:
            raise RuntimeError("PitchmarkGenerator: Target relation does not exist")
        rate = utt.features["sample_info"].sample_rate
        lf0 = float(utt.voice.pitch)
        time = 0.0
        times = []
        item = target.head
        while item is not None:
            pos = float(item.features["pos"])
            f0 = float(item.features["f0"])
            if time == pos:
                lf0 = f0
                item = item.next
                continue
            m = (f0 - lf0) / pos
            while time < pos:
                time += 1.0 / (lf0 + (time * m))
                times.append(int(time * rate))
            lf0 = f0
            item = item.next
        utt.features["target_times"] = times


def _lpc_filter(coeffs, residual, hist, out):
    """All-pole filter, 16 coefficients, unrolled for speed."""
    c0, c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12, c13, c14, c15 = coeffs
    y1, y2, y3, y4, y5, y6, y7, y8, y9, y10, y11, y12, y13, y14, y15, y16 = hist
    lut = RESIDUAL_LUT
    ap = out.append
    for b in residual:
        ob = (lut[b] + c0 * y1 + c1 * y2 + c2 * y3 + c3 * y4 + c4 * y5 + c5 * y6
              + c6 * y7 + c7 * y8 + c8 * y9 + c9 * y10 + c10 * y11 + c11 * y12
              + c12 * y13 + c13 * y14 + c14 * y15 + c15 * y16)
        ap(int(ob))
        y16, y15, y14, y13, y12, y11, y10, y9, y8, y7, y6, y5, y4, y3, y2, y1 = (
            y15, y14, y13, y12, y11, y10, y9, y8, y7, y6, y5, y4, y3, y2, y1, ob)
    return (y1, y2, y3, y4, y5, y6, y7, y8, y9, y10, y11, y12, y13, y14, y15, y16)


def _lpc_filter10(coeffs, residual, hist, out):
    """All-pole filter with 10 coefficients (the 8 kHz voice), unrolled for speed."""
    c0, c1, c2, c3, c4, c5, c6, c7, c8, c9 = coeffs
    y1, y2, y3, y4, y5, y6, y7, y8, y9, y10 = hist
    lut = RESIDUAL_LUT
    ap = out.append
    for b in residual:
        ob = (lut[b] + c0 * y1 + c1 * y2 + c2 * y3 + c3 * y4 + c4 * y5 + c5 * y6
              + c6 * y7 + c7 * y8 + c8 * y9 + c9 * y10)
        ap(int(ob))
        y10, y9, y8, y7, y6, y5, y4, y3, y2, y1 = y9, y8, y7, y6, y5, y4, y3, y2, y1, ob
    return (y1, y2, y3, y4, y5, y6, y7, y8, y9, y10)


class UnitConcatenator(object):
    def process(self, utt):
        db = utt.features["sample_info"]
        times = utt.features["target_times"]
        n_frames = len(times)
        unit_rel = utt.get_relation(Relation.UNIT)
        mult = db.coeff_range / 65535.0
        cmin = db.coeff_min
        channels = db.channels
        filt = _lpc_filter if channels == 16 else _lpc_filter10
        hist = (0.0,) * channels
        pm_i = 0
        target_start = 0
        pcm = []
        unit = unit_rel.head
        inf = float("inf")
        while unit is not None:
            target_end = unit.features["target_end"]
            diphone, part = unit.features["unit"]
            unit_size = diphone.unit_size(part)
            span = target_end - target_start
            m = (float(unit_size) / float(span)) if span != 0 else inf
            u_index = 0.0
            while pm_i < n_frames and times[pm_i] <= target_end:
                si = diphone.nearest_sample(u_index, part)
                coeffs = [(v * mult) + cmin for v in diphone.frames[si]]
                shift = times[pm_i] - (times[pm_i - 1] if pm_i > 0 else 0)
                src = diphone.residuals[si]
                usize = len(src)
                if usize < shift:
                    pad = (shift - usize) // 2
                    res = _PAD * pad + src + _PAD * (shift - usize - pad)
                else:
                    start = (usize - shift) // 2
                    res = src[start:start + shift]
                hist = filt(coeffs, res, hist, pcm)
                u_index += shift * m if m != inf else 0.0
                pm_i += 1
            target_start = target_end
            unit = unit.next
        out = array("h")
        for v in pcm:
            out.append(32767 if v > 32767 else (-32768 if v < -32768 else v))
        utt.features["pcm"] = out
