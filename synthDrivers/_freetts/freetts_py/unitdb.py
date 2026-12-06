# -*- coding: utf-8 -*-
"""Diphone unit database (port of diphone.DiphoneUnitDatabase / Diphone / Sample).

Two on-disk forms are supported: the original text dump (cmu_us_kal16.txt) and a
compact binary form (see write_binary) that loads about 20x faster."""
import struct
import sys

_MAGIC = b"FTPYDB01"


class Diphone(object):
    __slots__ = ("name", "mid", "frames", "residuals", "size1", "size2")

    def __init__(self, name, mid, frames, residuals):
        self.name = name
        self.mid = mid
        self.frames = frames
        self.residuals = residuals
        sizes = [len(r) for r in residuals]
        self.size1 = sum(sizes[:mid])
        self.size2 = sum(sizes[mid:])

    def unit_size(self, part):
        return self.size1 if part == 1 else self.size2

    def nearest_sample(self, u_index, part):
        start = 0 if part == 1 else self.mid
        end = self.mid if part == 1 else len(self.residuals)
        i_size = 0
        res = self.residuals
        for i in range(start, end):
            n_size = i_size + len(res[i])
            if abs(u_index - i_size) < abs(u_index - n_size):
                return i
            i_size = n_size
        return end - 1


class UnitDatabase(object):
    def __init__(self):
        self.sample_rate = 16000
        self.channels = 16
        self.coeff_min = 0.0
        self.coeff_range = 0.0
        self.diphones = {}
        self.default = None
        self.aliases = []

    def get(self, name):
        d = self.diphones.get(name)
        if d is None:
            d = self.default
        return d

    @classmethod
    def load_text(cls, path):
        db = cls()
        with open(path, "r", encoding="ascii", errors="replace") as f:
            lines = f.read().split("\n")
        i, n = 0, len(lines)
        while i < n:
            line = lines[i]
            i += 1
            if not line or line.startswith("***"):
                continue
            t = line.split()
            tag = t[0]
            if tag == "SAMPLE_RATE":
                db.sample_rate = int(t[1])
            elif tag == "NUM_CHANNELS":
                db.channels = int(t[1])
            elif tag in ("COEFF_MIN", "LPC_MIN"):
                db.coeff_min = float(t[1])
            elif tag in ("COEFF_RANGE", "LPC_RANGE"):
                db.coeff_range = float(t[1])
            elif tag == "ALIAS":
                db.aliases.append((t[1], t[2]))
            elif tag == "DIPHONE":
                name, start, mid, end = t[1], int(t[2]), int(t[3]), int(t[4])
                frames, residuals = [], []
                for _ in range(end - start):
                    ft = lines[i].split()
                    i += 1
                    rt = lines[i].split()
                    i += 1
                    frames.append(tuple(int(x) for x in ft[1:1 + db.channels]))
                    size = int(rt[1])
                    residuals.append(bytes(int(x) for x in rt[2:2 + size]))
                dp = Diphone(name, mid - start, frames, residuals)
                db.diphones[name] = dp
                if db.default is None:
                    db.default = dp
        for name, orig in db.aliases:
            o = db.diphones.get(orig)
            if o is not None:
                db.diphones[name] = o
        return db

    def write_binary(self, path):
        with open(path, "wb") as f:
            f.write(_MAGIC)
            names = list(self.diphones)
            f.write(struct.pack("<iiffi", self.sample_rate, self.channels, self.coeff_min,
                                self.coeff_range, len(names)))
            b = (self.default.name if self.default else "").encode()
            f.write(struct.pack("<H", len(b)) + b)
            written = {}
            for name in names:
                d = self.diphones[name]
                nb = name.encode()
                f.write(struct.pack("<H", len(nb)) + nb)
                if id(d) in written:
                    f.write(struct.pack("<i", -1))
                    ob = written[id(d)].encode()
                    f.write(struct.pack("<H", len(ob)) + ob)
                    continue
                written[id(d)] = name
                f.write(struct.pack("<ii", d.mid, len(d.residuals)))
                for fr, res in zip(d.frames, d.residuals):
                    f.write(struct.pack("<%dH" % len(fr), *fr))
                    f.write(struct.pack("<H", len(res)))
                    f.write(res)

    @classmethod
    def load_binary(cls, path):
        with open(path, "rb") as f:
            data = f.read()
        mv = memoryview(data)
        if bytes(mv[:8]) != _MAGIC:
            raise ValueError("bad unit database")
        db = cls()
        p = 8
        db.sample_rate, db.channels, db.coeff_min, db.coeff_range, count = struct.unpack_from("<iiffi", data, p)
        p += 20
        ln, = struct.unpack_from("<H", data, p)
        p += 2
        default_name = data[p:p + ln].decode()
        p += ln
        ch = db.channels
        fmt = "<%dH" % ch
        fsz = 2 * ch
        for _ in range(count):
            ln, = struct.unpack_from("<H", data, p)
            p += 2
            name = data[p:p + ln].decode()
            p += ln
            mid, = struct.unpack_from("<i", data, p)
            if mid == -1:
                p += 4
                ln, = struct.unpack_from("<H", data, p)
                p += 2
                orig = data[p:p + ln].decode()
                p += ln
                db.diphones[name] = db.diphones.get(orig)
                continue
            nsamp, = struct.unpack_from("<i", data, p + 4)
            p += 8
            frames, residuals = [], []
            for _ in range(nsamp):
                frames.append(struct.unpack_from(fmt, data, p))
                p += fsz
                rl, = struct.unpack_from("<H", data, p)
                p += 2
                residuals.append(bytes(mv[p:p + rl]))
                p += rl
            db.diphones[name] = Diphone(name, mid, frames, residuals)
        db.default = db.diphones.get(default_name) or next(iter(db.diphones.values()))
        return db


if __name__ == "__main__":
    d = UnitDatabase.load_text(sys.argv[1])
    d.write_binary(sys.argv[2])
    print("diphones", len(d.diphones))
