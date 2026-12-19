#!/usr/bin/env python3
"""The placement of NAM Full's modules in the tables' hole (NAM_TABLES_SDRAM: the cave range the model tables leave,
zeros): one allocator object, replayed by every step that needs an address (stage_main, part R, the lock, the FN6c ARM
step, the checks), so each computes the same places from the same sizes.

    Hole(start, end)            the room [start, end); end None: no upper bound (a placement without an image)
    take(name, size, align=None) -> the address: the lowest free address, aligned (FN's modules, from the start up, back
                                   to back); None: a word, or what ALIGN has for the name
    reserve(name, size, align=4) -> the address: room at the top, below what is reserved already (the modules stage_main
                                   places before FN's tail exists, from the end down)
    used()                      -> [(name, start, end)] in address order (end = start + size)
    next_free()                 -> the first free word after the taken modules
    free()                      -> the bytes between the taken modules and the reserved rooms (None without an end)
    top()                       -> where the reserved room starts (end without reservations): take() stays below it
    at(name)                    -> a placed module's address

A module may be placed once. fullnam_route.fn_hole gives the hole of a built image with its reservations
(fullnam_route.fn6a_place takes FN's modules from it)."""


# The metronome's module is compiled ahead of time for each address it is built at (metro_prebuilt.PLACES): on a 4 KB
# boundary, so that a module before it can change its size without moving it.
ALIGN = {"metro": 0x1000}


def r4(n):
    return (n + 3) & ~3


class Hole:
    def __init__(self, start, end=None):
        assert start % 4 == 0 and (end is None or (end % 4 == 0 and start <= end)), (start, end)
        self.start, self.end = start, end
        self._lo, self._top = start, end
        self._used = {}

    def _add(self, name, va, size):
        assert name not in self._used, f"fn_hole: {name} placed twice"
        self._used[name] = (va, va + size)

    def take(self, name, size, align=None):
        align = align or ALIGN.get(name, 4)
        va = (self._lo + align - 1) & -align
        assert self._top is None or va + size <= self._top, \
            f"fn_hole: {name} ({size} B at {va:#x}) does not fit below {self._top:#x}, where the rooms reserved from " \
            f"the top start ({max(self._top - va, 0)} B free between)"
        self._add(name, va, size)
        self._lo = va + size
        return va

    def reserve(self, name, size, align=4):
        assert self._top is not None, f"fn_hole: {name}: a hole without an end has no top to reserve from"
        va = (self._top - size) & -align
        assert va >= self.next_free(), (f"fn_hole: {name} ({size} B at {va:#x}) overlaps what is taken (..{self._lo:#x}; "
                                        f"{max(self._top - self.next_free(), 0)} B free between)")
        self._add(name, va, size)
        self._top = va
        return va

    def used(self):
        return sorted(((n, a, b) for n, (a, b) in self._used.items()), key=lambda x: x[1])

    def next_free(self):
        return r4(self._lo)

    def top(self):
        return self._top

    def free(self):
        return None if self._top is None else self._top - self.next_free()

    def at(self, name):
        return self._used[name][0]
