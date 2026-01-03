from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Slice:
    start_line_inclusive: int
    end_line_inclusive: int

    def to_indices(self) -> range:
        # Convert 1-based inclusive line numbers to 0-based half-open indices.
        start_idx = self.start_line_inclusive - 1
        end_idx_exclusive = self.end_line_inclusive
        return range(start_idx, end_idx_exclusive)


@dataclass(frozen=True)
class OutputDoc:
    filename: str
    slices: tuple[Slice, ...]


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


def _write_lines(path: Path, lines: list[str]) -> None:
    path.write_text("".join(lines), encoding="utf-8")


def _build_outputs(total_lines: int) -> list[OutputDoc]:
    # IMPORTANT:
    # - We do NOT modify the original file.
    # - We do NOT paraphrase or edit any lines.
    # - Every original line must be assigned to exactly one output doc (no deletions).
    return [
        OutputDoc(
            filename="00_этапы_0-8_карта_внедрения.md",
            slices=(Slice(1, 283),),
        ),
        OutputDoc(
            filename="01_decision-flow_naum.md",
            slices=(Slice(284, 523),),
        ),
        OutputDoc(
            filename="02_market_regime.md",
            # First spec block + repeated spec block later in the document.
            slices=(Slice(524, 661), Slice(2032, 2169)),
        ),
        OutputDoc(
            filename="03_whale_context.md",
            # First spec block + repeated spec block later in the document.
            slices=(Slice(662, 762), Slice(2170, 2270)),
        ),
        OutputDoc(
            filename="04_ux_уровни_подписки_telegram_ux.md",
            slices=(Slice(763, 1748),),
        ),
        OutputDoc(
            filename="05_юридика.md",
            slices=(Slice(1749, 2031),),
        ),
        OutputDoc(
            filename="06_почему_сильно_и_что_дальше.md",
            slices=(Slice(2271, 2331),),
        ),
        OutputDoc(
            filename="07_signal_models.md",
            slices=(Slice(2332, 2498),),
        ),
        OutputDoc(
            filename="08_маркетинг.md",
            slices=(Slice(2499, total_lines),),
        ),
    ]


def _validate_full_coverage(total_lines: int, outputs: list[OutputDoc]) -> None:
    covered: list[int] = []
    for out in outputs:
        for sl in out.slices:
            covered.extend(list(sl.to_indices()))

    if len(covered) != total_lines:
        raise RuntimeError(
            f"Coverage size mismatch: covered={len(covered)} total={total_lines}"
        )

    covered_sorted = sorted(covered)
    expected = list(range(total_lines))
    if covered_sorted != expected:
        # Find first mismatch for a precise error.
        for i, (a, b) in enumerate(zip(covered_sorted, expected, strict=False)):
            if a != b:
                raise RuntimeError(
                    f"Coverage mismatch at position {i}: got={a} expected={b}"
                )
        raise RuntimeError("Coverage mismatch: unknown")


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    source = repo_root / "переход на новый уровень" / "изменения.md"
    out_dir = repo_root / "переход на новый уровень"

    lines = _read_lines(source)
    outputs = _build_outputs(total_lines=len(lines))
    _validate_full_coverage(total_lines=len(lines), outputs=outputs)

    for out in outputs:
        out_lines: list[str] = []
        for sl in out.slices:
            idx = sl.to_indices()
            out_lines.extend(lines[idx.start : idx.stop])
        _write_lines(out_dir / out.filename, out_lines)


if __name__ == "__main__":
    main()


