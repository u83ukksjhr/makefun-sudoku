"""Benchmark and validate main.py on a Sudoku batch."""

import sys
import time
from pathlib import Path

from main import solve_batch


def validate(puzzle: bytes, solution: bytes) -> None:
    assert len(puzzle) == 81
    assert len(solution) == 81
    assert b"." not in solution
    assert solution.isdigit()

    for i, clue in enumerate(puzzle):
        assert clue == 46 or clue == solution[i]

    expected = b"123456789"
    for r in range(9):
        assert bytes(sorted(solution[r * 9 : r * 9 + 9])) == expected
    for c in range(9):
        assert bytes(sorted(solution[c::9])) == expected
    for br in (0, 3, 6):
        for bc in (0, 3, 6):
            block = bytes(
                sorted(
                    solution[(br + dr) * 9 + bc + dc]
                    for dr in range(3)
                    for dc in range(3)
                )
            )
            assert block == expected


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 bench.py <puzzles.in>")

    data = Path(sys.argv[1]).read_bytes()
    lines = data.splitlines()
    total = int(lines[0])
    puzzles = lines[1 : total + 1]
    assert len(puzzles) == total

    start = time.process_time()
    output = solve_batch(data)
    elapsed = time.process_time() - start

    solutions = output.splitlines()
    assert len(solutions) == total
    for puzzle, solution in zip(puzzles, solutions):
        validate(puzzle, solution)

    print(
        f"{total} puzzles in {elapsed:.6f} s CPU "
        f"({total / elapsed:.1f} puzzles/sec)"
    )


if __name__ == "__main__":
    main()
