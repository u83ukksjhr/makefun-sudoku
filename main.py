"""Fast batch Sudoku solver for make.fun's Sudoku Blitz."""

import os


FULL = 0x1FF
BITS = tuple(1 << d for d in range(9))

_bit_to_digit = [0] * 512
for _d, _bit in enumerate(BITS):
    _bit_to_digit[_bit] = _d
BIT_TO_DIGIT = tuple(_bit_to_digit)
del _bit_to_digit, _d, _bit

CHAR_DIGIT = tuple((ch - 49) if 49 <= ch <= 57 else -1 for ch in range(256))

ROWS = tuple(tuple(range(r * 9, r * 9 + 9)) for r in range(9))
COLS = tuple(tuple(range(c, 81, 9)) for c in range(9))
BOXES = tuple(
    tuple(br * 9 + bc + dr * 9 + dc for dr in range(3) for dc in range(3))
    for br in (0, 3, 6)
    for bc in (0, 3, 6)
)
UNITS = ROWS + COLS + BOXES
UNIT_OFFSETS = tuple(u * 9 for u in range(27))
ROW_OF = tuple(idx // 9 for idx in range(81))
COL_OF = tuple(idx % 9 for idx in range(81))
BOX_OF = tuple((idx // 27) * 3 + (idx % 9) // 3 for idx in range(81))
CELL_UNIT_IDS = tuple(
    (ROW_OF[idx], 9 + COL_OF[idx], 18 + BOX_OF[idx]) for idx in range(81)
)


def _cell_units() -> tuple[tuple[tuple[int, int], ...], ...]:
    result = []
    for idx in range(81):
        r = ROW_OF[idx]
        c = COL_OF[idx]
        b = BOX_OF[idx]
        result.append(
            (
                (r, 1 << c),
                (9 + c, 1 << r),
                (18 + b, 1 << ((r % 3) * 3 + c % 3)),
            )
        )
    return tuple(result)


def _cell_peers() -> tuple[tuple[int, ...], ...]:
    result = []
    for idx in range(81):
        r = ROW_OF[idx]
        c = COL_OF[idx]
        b = BOX_OF[idx]
        peers = set(ROWS[r]) | set(COLS[c]) | set(BOXES[b])
        peers.discard(idx)
        result.append(tuple(peers))
    return tuple(result)


CELL_UNITS = _cell_units()
CELL_PEERS = _cell_peers()


class _Solver:
    __slots__ = (
        "grid",
        "cand",
        "ncount",
        "unit_used",
        "cnt",
        "pos",
        "empty",
        "trail_i",
        "trail_c",
        "assigned",
        "q_cells",
        "q_hidden",
    )

    def __init__(self, line: bytes) -> None:
        grid = [-1] * 81
        unit_used = [0] * 27
        char_digit = CHAR_DIGIT
        bits = BITS
        cell_unit_ids = CELL_UNIT_IDS
        for idx, ch in enumerate(line):
            d = char_digit[ch]
            if d < 0:
                continue
            bit = bits[d]
            grid[idx] = d
            u0, u1, u2 = cell_unit_ids[idx]
            unit_used[u0] |= bit
            unit_used[u1] |= bit
            unit_used[u2] |= bit

        cand = [0] * 81
        ncount = [0] * 81
        empty = 0
        for idx in range(81):
            if grid[idx] < 0:
                u0, u1, u2 = cell_unit_ids[idx]
                mask = FULL & ~(
                    unit_used[u0] | unit_used[u1] | unit_used[u2]
                )
                cand[idx] = mask
                ncount[idx] = mask.bit_count()
                empty += 1

        self.grid = grid
        self.cand = cand
        self.ncount = ncount
        self.unit_used = unit_used
        self.empty = empty
        self.cnt = None
        self.pos = None
        self.trail_i = None
        self.trail_c = None
        self.assigned = None
        self.q_cells = None
        self.q_hidden = None

    def _build_counts(self) -> None:
        cnt = [0] * 243
        pos = [0] * 243
        bit_to_digit = BIT_TO_DIGIT
        cell_units = CELL_UNITS
        unit_offsets = UNIT_OFFSETS
        for idx, mask in enumerate(self.cand):
            if not mask:
                continue
            bits = mask
            while bits:
                bit = bits & -bits
                bits ^= bit
                d = bit_to_digit[bit]
                for u, pbit in cell_units[idx]:
                    k = unit_offsets[u] + d
                    cnt[k] += 1
                    pos[k] |= pbit

        self.cnt = cnt
        self.pos = pos
        self.trail_i = []
        self.trail_c = []
        self.assigned = []
        self.q_cells = []
        self.q_hidden = []

    def _singles(self) -> int:
        grid = self.grid
        cand = self.cand
        ncount = self.ncount
        unit_used = self.unit_used
        empty = self.empty
        cell_unit_ids = CELL_UNIT_IDS
        cell_peers = CELL_PEERS
        units = UNITS
        bits = BITS
        bit_to_digit = BIT_TO_DIGIT

        q = []
        append = q.append
        for idx in range(81):
            if grid[idx] < 0 and ncount[idx] == 1:
                append((bit_to_digit[cand[idx]] << 7) | idx)
        qi = 0

        while empty:
            while qi < len(q):
                code = q[qi]
                qi += 1
                idx = code & 127
                d = code >> 7
                bit = bits[d]
                if grid[idx] >= 0 or not (cand[idx] & bit):
                    continue

                grid[idx] = d
                cand[idx] = 0
                ncount[idx] = 0
                empty -= 1
                u0, u1, u2 = cell_unit_ids[idx]
                unit_used[u0] |= bit
                unit_used[u1] |= bit
                unit_used[u2] |= bit

                for p in cell_peers[idx]:
                    if grid[p] >= 0:
                        continue
                    c = cand[p]
                    if c & bit:
                        c ^= bit
                        cand[p] = c
                        n = ncount[p] - 1
                        ncount[p] = n
                        if n == 0:
                            self.empty = empty
                            return -1
                        if n == 1:
                            append((bit_to_digit[c] << 7) | p)

            if not empty:
                break

            found = False
            for u in range(27):
                once = 0
                more = 0
                for p in units[u]:
                    if grid[p] < 0:
                        c = cand[p]
                        if c:
                            more |= once & c
                            once |= c
                unique = once & ~more
                if unique:
                    while unique:
                        bit = unique & -unique
                        unique ^= bit
                        d = bit_to_digit[bit]
                        for p in units[u]:
                            if grid[p] < 0 and cand[p] & bit:
                                append((d << 7) | p)
                                found = True
                                break
            if not found:
                break

        self.empty = empty
        return 1 if empty == 0 else 0

    def _undo(self, trail_len: int, assigned_len: int) -> None:
        self.q_cells.clear()
        self.q_hidden.clear()

        trail_i = self.trail_i
        trail_c = self.trail_c
        cand = self.cand
        ncount = self.ncount
        cnt = self.cnt
        pos = self.pos
        bit_to_digit = BIT_TO_DIGIT
        bits_table = BITS
        cell_units = CELL_UNITS
        unit_offsets = UNIT_OFFSETS

        while len(trail_i) > trail_len:
            idx = trail_i.pop()
            old = trail_c.pop()
            removed = old & ~cand[idx]
            if removed:
                cand[idx] = old
                ncount[idx] += removed.bit_count()
                bits = removed
                while bits:
                    bit = bits & -bits
                    bits ^= bit
                    d = bit_to_digit[bit]
                    for u, pbit in cell_units[idx]:
                        k = unit_offsets[u] + d
                        cnt[k] += 1
                        pos[k] |= pbit

        assigned = self.assigned
        grid = self.grid
        unit_used = self.unit_used
        while len(assigned) > assigned_len:
            code = assigned.pop()
            idx = code & 127
            d = code >> 7
            grid[idx] = -1
            bit = bits_table[d]
            for u, _ in cell_units[idx]:
                unit_used[u] &= ~bit
            self.empty += 1

    def _place(self, idx: int, d: int) -> bool:
        grid = self.grid
        cand = self.cand
        ncount = self.ncount
        cnt = self.cnt
        pos = self.pos
        unit_used = self.unit_used
        q_cells = self.q_cells
        q_hidden = self.q_hidden
        bit_to_digit = BIT_TO_DIGIT
        bits_table = BITS
        unit_offsets = UNIT_OFFSETS

        old = cand[idx]
        bit = bits_table[d]
        if grid[idx] >= 0 or not (old & bit):
            return False
        units = CELL_UNITS[idx]
        for u, _ in units:
            if unit_used[u] & bit:
                return False

        self.trail_i.append(idx)
        self.trail_c.append(old)
        self.assigned.append((d << 7) | idx)
        grid[idx] = d
        self.empty -= 1

        for u, _ in units:
            unit_used[u] |= bit

        cand[idx] = 0
        ncount[idx] = 0
        bits = old
        while bits:
            b = bits & -bits
            bits ^= b
            dd = bit_to_digit[b]
            for u, pbit in units:
                k = unit_offsets[u] + dd
                n = cnt[k] - 1
                cnt[k] = n
                pos[k] &= ~pbit
                if n == 1:
                    if not (unit_used[u] & b):
                        q_hidden.append(k)
                elif n == 0 and not (unit_used[u] & b):
                    return False

        for p in CELL_PEERS[idx]:
            if grid[p] >= 0:
                continue
            c = cand[p]
            if not (c & bit):
                continue

            self.trail_i.append(p)
            self.trail_c.append(c)
            cand[p] = c ^ bit
            n = ncount[p] - 1
            ncount[p] = n
            if n == 1:
                q_cells.append(p)
            elif n == 0:
                return False

            for u, pbit in CELL_UNITS[p]:
                k = unit_offsets[u] + d
                n = cnt[k] - 1
                cnt[k] = n
                pos[k] &= ~pbit
                if n == 1:
                    if not (unit_used[u] & bit):
                        q_hidden.append(k)
                elif n == 0 and not (unit_used[u] & bit):
                    return False

        return True

    def _propagate(self) -> bool:
        q_cells = self.q_cells
        q_hidden = self.q_hidden
        grid = self.grid
        cand = self.cand
        ncount = self.ncount
        cnt = self.cnt
        pos = self.pos
        unit_used = self.unit_used
        bit_to_digit = BIT_TO_DIGIT
        unit_offsets = UNIT_OFFSETS
        ci = 0
        hi = 0

        while True:
            while ci < len(q_cells):
                idx = q_cells[ci]
                ci += 1
                if grid[idx] < 0 and ncount[idx] == 1:
                    c = cand[idx]
                    bit = c & -c
                    if not self._place(idx, bit_to_digit[bit]):
                        q_cells.clear()
                        q_hidden.clear()
                        return False

            if hi < len(q_hidden):
                while hi < len(q_hidden):
                    k = q_hidden[hi]
                    hi += 1
                    if cnt[k] != 1:
                        continue
                    u = k // 9
                    d = k - unit_offsets[u]
                    bit = BITS[d]
                    if unit_used[u] & bit:
                        continue
                    pbits = pos[k]
                    if not pbits:
                        continue
                    p = bit_to_digit[pbits & -pbits]
                    idx = UNITS[u][p]
                    if grid[idx] < 0 and cand[idx] & bit:
                        if not self._place(idx, d):
                            q_cells.clear()
                            q_hidden.clear()
                            return False
                if ci < len(q_cells):
                    continue

            if ci >= len(q_cells) and hi >= len(q_hidden):
                break

        q_cells.clear()
        q_hidden.clear()
        return True

    def solve(self) -> bytes | None:
        if self.empty == 0:
            return bytes(v + 49 for v in self.grid)

        status = self._singles()
        if status < 0:
            return None
        if status:
            return bytes(v + 49 for v in self.grid)

        self._build_counts()

        grid = self.grid
        cand = self.cand
        ncount = self.ncount
        bit_to_digit = BIT_TO_DIGIT
        trail_i = self.trail_i
        trail_c = self.trail_c
        assigned = self.assigned
        stack = []

        while True:
            if self.empty == 0:
                return bytes(v + 49 for v in grid)

            best = -1
            best_n = 10
            for idx in range(81):
                if grid[idx] < 0:
                    n = ncount[idx]
                    if n < best_n:
                        best_n = n
                        best = idx
                        if n == 2:
                            break

            if best >= 0 and best_n > 1:
                c = cand[best]
                bit = c & -c
                trail_len = len(trail_i)
                assigned_len = len(assigned)
                stack.append((best, c ^ bit, trail_len, assigned_len))
                if self._place(best, bit_to_digit[bit]) and self._propagate():
                    continue

            advanced = False
            while stack:
                best, remaining, trail_len, assigned_len = stack.pop()
                self._undo(trail_len, assigned_len)
                if remaining:
                    bit = remaining & -remaining
                    stack.append((best, remaining ^ bit, trail_len, assigned_len))
                    if self._place(best, bit_to_digit[bit]) and self._propagate():
                        advanced = True
                        break

            if not advanced:
                return None


def solve_line(line: bytes) -> bytes | None:
    if line.find(b".") < 0:
        return line
    return _Solver(line).solve()


def solve_batch(data: bytes) -> bytes:
    lines = data.splitlines()
    if not lines:
        return b""
    total = int(lines[0])
    answers = []
    cache: dict[bytes, bytes] = {}
    for line in lines[1 : total + 1]:
        answer = cache.get(line)
        if answer is None:
            answer = solve_line(line)
            if answer is None:
                raise ValueError("unsolvable puzzle")
            cache[line] = answer
        answers.append(answer)
    return b"\n".join(answers) + b"\n"


def main() -> None:
    entries = [name for name in os.listdir("/input") if name.endswith(".in")]
    if len(entries) != 1:
        raise RuntimeError("/input must contain exactly one .in file")
    name = entries[0]
    with open("/input/" + name, "rb") as handle:
        data = handle.read()
    output = solve_batch(data)
    with open("/output/" + name[:-3] + ".out", "wb") as handle:
        handle.write(output)


if __name__ == "__main__":
    main()
