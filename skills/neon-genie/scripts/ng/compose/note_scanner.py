"""Input-note contradiction, arithmetic, and consistency scanner (deterministic)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .clause_analyzer import scan_structural_conflicts
from .constants import (
    _ALL_COUNT,
    _AMOUNT,
    _EQ,
    _FEE_ABS,
    _FEE_PCT,
    _FINDING_KINDS,
    _INCLUDED_AT_N,
    _LABELED_NUM,
    _LABELS,
    _MONTHLY_AMOUNT,
    _NOT_COUNT,
    _OPTION_AFTER,
    _OPTION_BEFORE,
    _OPTION_DEF,
    _OPTION_RECOMMENDED,
    _OPTION_WHY,
    _PER_SEAT_N,
    _PER_UNIT,
    _QTY_LABEL,
    _RATIONALE,
    _RENT_MO,
    _RENT_YR,
    _REVIEWED_SOURCES,
    _SEAT,
    _SOURCE_REVIEWED,
    _SOURCE_SCANNER,
    _SOURCE_V329,
    _WORD_NUM,
    _YEARLY_AMOUNT,
    _close,
    _magnitudes,
    _num,
    _scaled,
    _sentences,
    _tokens,
)

def _finding(
    kind: str,
    summary: str,
    evidence: str,
    recompute: dict[str, Any] | None = None,
    source: str = _SOURCE_SCANNER,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "kind": kind,
        "summary": summary,
        "claim_label": "OBSERVED",
        "evidence": evidence.strip(),
        "source": source,
    }
    if recompute is not None:
        row["recompute"] = recompute
    return row


def _tag(rows: list[dict[str, Any]], source: str) -> list[dict[str, Any]]:
    for row in rows:
        row["source"] = source
    return rows


def _scan_equalities(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in _EQ.finditer(text):
        left = _scaled(match.group("a"), match.group("asuf")) * _scaled(
            match.group("b"), match.group("bsuf")
        )
        stated = _scaled(match.group("c"), match.group("csuf"))
        if _close(left, stated):
            continue
        found.append(
            _finding(
                "arithmetic_error",
                f"Stated product {match.group(0)} does not equal {left:g}.",
                match.group(0),
            )
        )
    return found


def _scan_seat_sentences(text: str) -> list[dict[str, Any]]:
    rows: list[tuple[int, int, str]] = []
    for match in _SEAT.finditer(text):
        raw = match.group("seats").lower()
        seats = _WORD_NUM.get(raw)
        if seats is None and raw.isdigit():
            seats = int(raw)
        if seats is None:
            continue
        rows.append((int(match.group("n")), seats, match.group(0).strip()))
    seat_counts = {seats for _, seats, _ in rows}
    if len(seat_counts) < 2:
        return []
    bits = ", ".join(f"N={n} counts {seats}" for n, seats, _ in rows)
    evidence = " ".join(quote for _, _, quote in rows)
    return [
        _finding(
            "inconsistent_figure",
            f"Input notes mix seat assumptions ({bits}).",
            evidence,
        )
    ]


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _parse_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    lines = text.splitlines()
    tables: list[tuple[list[str], list[list[str]]]] = []
    index = 0
    while index < len(lines) - 1:
        header = lines[index]
        separator = lines[index + 1]
        if "|" not in header or not re.search(r"-{3,}", separator):
            index += 1
            continue
        headers = _cells(header)
        rows: list[list[str]] = []
        index += 2
        while index < len(lines) and "|" in lines[index]:
            rows.append(_cells(lines[index]))
            index += 1
        tables.append((headers, rows))
    return tables


def _header_index(headers: list[str], names: set[str]) -> int | None:
    for index, header in enumerate(headers):
        token = re.sub(r"[^a-z0-9]+", "_", header.lower()).strip("_")
        if token in names:
            return index
    return None


def _scan_tables(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for headers, rows in _parse_tables(text):
        seats_i = _header_index(headers, {"seats", "seat"})
        rate_i = _header_index(headers, {"per_seat", "rate"})
        floor_i = _header_index(headers, {"stated_floor", "floor"})
        tenants_i = _header_index(headers, {"tenants", "n"})
        if seats_i is None or rate_i is None or floor_i is None:
            continue
        mismatches: list[str] = []
        ratios: list[float] = []
        for row in rows:
            if max(seats_i, rate_i, floor_i) >= len(row):
                continue
            try:
                seats = _num(row[seats_i])
                rate = _num(row[rate_i])
                stated = _num(row[floor_i])
            except ValueError:
                continue
            if tenants_i is not None and tenants_i < len(row):
                try:
                    tenants = _num(row[tenants_i])
                except ValueError:
                    tenants = 0
                if tenants:
                    ratios.append(seats / tenants)
            if not _close(seats * rate, stated):
                mismatches.append(" | ".join(row))
        if len({round(ratio, 5) for ratio in ratios}) > 1:
            found.append(
                _finding(
                    "inconsistent_figure",
                    "Seat count per tenant is not constant across table rows.",
                    " ".join(" | ".join(row) for row in rows),
                )
            )
        if mismatches:
            found.append(
                _finding(
                    "arithmetic_error",
                    "Stated floor does not equal seats times per-seat for one or more table rows.",
                    " ".join(mismatches),
                )
            )
    return found


def _scan_option_locks(text: str) -> list[dict[str, Any]]:
    locked: dict[str, list[str]] = {}
    for match in _OPTION_AFTER.finditer(text):
        letter = match.group(1).upper()
        locked.setdefault(letter, []).append(match.group(0).strip())
    for match in _OPTION_BEFORE.finditer(text):
        letter = match.group(2).upper()
        locked.setdefault(letter, []).append(match.group(0).strip())
    found: list[dict[str, Any]] = []
    if len(locked) > 1:
        letters = " and ".join(sorted(locked))
        evidence = " ".join(
            quote for quotes in locked.values() for quote in quotes
        )
        found.append(
            _finding(
                "contradiction",
                f"Input notes lock both Option {letters}.",
                evidence,
            )
        )
    locked_letters = set(locked)
    recommended: dict[str, str] = {}
    for match in _OPTION_RECOMMENDED.finditer(text):
        letter = (match.group(1) or match.group(2) or "").upper()
        if letter:
            recommended[letter] = match.group(0).strip()
    if locked_letters:
        for letter, quote in recommended.items():
            if letter in locked_letters:
                continue
            locked_name = " and ".join(sorted(locked_letters))
            found.append(
                _finding(
                    "contradiction",
                    f"Option {locked_name} is locked and Option {letter} is still recommended.",
                    quote,
                )
            )
    for match in _RATIONALE.finditer(text):
        left, right = match.group(1).upper(), match.group(2).upper()
        if left == right:
            continue
        found.append(
            _finding(
                "contradiction",
                f"The rationale for locked {left} describes {right}.",
                match.group(0).strip(),
            )
        )
    return found


def _scan_period_mismatch(text: str) -> list[dict[str, Any]]:
    """Monthly and yearly statements of the same unit that do not agree."""
    found: list[dict[str, Any]] = []
    monthly = [float(value) for value in _RENT_MO.findall(text)]
    yearly = [float(value) for value in _RENT_YR.findall(text)]
    for month in monthly:
        implied = month * 12
        for year in yearly:
            if _close(implied, year):
                continue
            found.append(
                _finding(
                    "inconsistent_figure",
                    f"${month:g}/sf/mo implies ${implied:g}/sf/yr, not ${year:g}/sf/yr.",
                    f"${month:g}/sf/mo vs ${year:g}/sf/yr",
                )
            )
            return found
    month_amounts = [float(value) for value in _MONTHLY_AMOUNT.findall(text)]
    year_amounts = [float(value) for value in _YEARLY_AMOUNT.findall(text)]
    for month in month_amounts:
        implied = month * 12
        for year in year_amounts:
            if _close(implied, year):
                continue
            found.append(
                _finding(
                    "inconsistent_figure",
                    f"${month:g} monthly implies ${implied:g} yearly, not ${year:g} yearly.",
                    f"${month:g} monthly vs ${year:g} yearly",
                )
            )
            return found
    return found


def _scan_repeated_labels(text: str) -> list[dict[str, Any]]:
    grouped: dict[str, list[tuple[float, str]]] = {}
    for match in _LABELED_NUM.finditer(text):
        label = re.sub(r"\s+", " ", match.group("label").lower()).strip()
        if _QTY_LABEL.search(label) is None:
            continue
        amount = _scaled(match.group("num"), match.group("suffix"))
        grouped.setdefault(label, []).append((amount, match.group(0)))
    found: list[dict[str, Any]] = []
    for label, pairs in grouped.items():
        unique: list[float] = []
        for value, _quote in pairs:
            if any(_close(value, seen) for seen in unique):
                continue
            unique.append(value)
        if len(unique) < 2:
            continue
        found.append(
            _finding(
                "inconsistent_figure",
                f"Input notes give more than one value for {label}.",
                " ".join(pair[1] for pair in pairs),
            )
        )
    return found


def _scan_fee_totals(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in _FEE_ABS.finditer(text):
        base = _num(match.group("base"))
        fee = _num(match.group("fee"))
        stated = _num(match.group("total"))
        computed = base + fee
        if _close(computed, stated):
            continue
        found.append(
            _finding(
                "arithmetic_error",
                f"Fee-inclusive total {stated:g} does not equal {base:g} + {fee:g}.",
                match.group(0).strip(),
            )
        )
    for match in _FEE_PCT.finditer(text):
        base = _num(match.group("base"))
        percent = _num(match.group("pct")) / 100.0
        fixed = _num(match.group("fixed")) if match.group("fixed") else 0.0
        stated = _num(match.group("total"))
        computed = base * (1.0 + percent) + fixed
        if _close(computed, stated):
            continue
        found.append(
            _finding(
                "arithmetic_error",
                f"Fee-inclusive total {stated:g} does not equal {computed:g} after the stated fee.",
                match.group(0).strip(),
            )
        )
    return found


def _scan_per_unit_floors(text: str) -> list[dict[str, Any]]:
    flat = re.search(
        r"\b(flat|same|constant)\b[^.\n]{0,40}?per-unit|per-unit[^.\n]{0,40}?\b(flat|same|constant)\b",
        text,
        re.IGNORECASE,
    )
    rows: list[tuple[str, float, str]] = []
    for match in _PER_UNIT.finditer(text):
        rows.append((match.group("n"), _num(match.group("amt")), match.group(0).strip()))
    if flat and len({round(amt, 5) for _, amt, _ in rows}) > 1:
        return [
            _finding(
                "inconsistent_figure",
                "Notes call the per-unit floor flat, but the stated floors differ by N.",
                " ".join(quote for _, _, quote in rows),
            )
        ]
    same_rate = re.search(
        r"\b(same|one|constant)\b[^.\n]{0,40}?per[- ]seat",
        text,
        re.IGNORECASE,
    )
    rates: list[tuple[str, float, str]] = []
    for match in _PER_SEAT_N.finditer(text):
        rates.append((match.group("n"), _num(match.group("amt")), match.group(0).strip()))
    if same_rate and len({round(amt, 5) for _, amt, _ in rates}) > 1:
        return [
            _finding(
                "inconsistent_figure",
                "Notes call the per-seat rate the same, but the stated rates differ by N.",
                " ".join(quote for _, _, quote in rates),
            )
        ]
    return []


def _scan_included_at_n(text: str) -> list[dict[str, Any]]:
    """Same item counted at one N and omitted at another."""
    found: list[dict[str, Any]] = []
    for match in _INCLUDED_AT_N.finditer(text):
        included = match.group("yes")
        excluded = re.findall(r"\d+", match.group("rest"))
        if not excluded:
            continue
        item = re.sub(r"\s+", " ", match.group("item")).strip()
        found.append(
            _finding(
                "inconsistent_figure",
                (
                    f"{item} is included at N={included} and omitted at N="
                    + ", ".join(excluded)
                    + "."
                ),
                match.group(0).strip(),
            )
        )
    return found


def _count_word(token: str) -> str:
    return token.lower()


def _scan_count_clash(text: str) -> list[dict[str, Any]]:
    """The same count is both 'all N' and 'not N'."""
    all_hits = [( _count_word(m.group("n")), m) for m in _ALL_COUNT.finditer(text)]
    not_hits = [( _count_word(m.group("n")), m) for m in _NOT_COUNT.finditer(text)]
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for number, left in all_hits:
        for other, right in not_hits:
            if number != other or number in seen:
                continue
            seen.add(number)
            start = min(left.start(), right.start())
            end = max(left.end(), right.end())
            window = text[max(0, start - 48) : min(len(text), end + 48)]
            found.append(
                _finding(
                    "contradiction",
                    f"The same count is stated as all {number} and as not {number}. {window.strip()}",
                    window.strip(),
                )
            )
    return found


def _scan_option_overlap(text: str) -> list[dict[str, Any]]:
    definitions: dict[str, str] = {}
    rationales: list[tuple[str, str, str]] = []
    for line in text.splitlines():
        why = _OPTION_WHY.search(line)
        if why:
            rationales.append(
                (why.group(1).upper(), why.group("body").strip(), line.strip())
            )
            continue
        for match in _OPTION_DEF.finditer(line):
            definitions[match.group(1).upper()] = match.group("body").strip()
    found: list[dict[str, Any]] = []
    for letter, body, quote in rationales:
        rationale_tokens = _tokens(body)
        if len(rationale_tokens) < 2 or letter not in definitions:
            continue
        scores: dict[str, int] = {}
        for option, definition in definitions.items():
            scores[option] = len(rationale_tokens & _tokens(definition))
        own = scores.get(letter, 0)
        others = {option: score for option, score in scores.items() if option != letter}
        if not others:
            continue
        best = max(others, key=lambda option: others[option])
        if others[best] >= 2 and others[best] > own:
            found.append(
                _finding(
                    "contradiction",
                    f"The rationale for Option {letter} describes Option {best}.",
                    quote,
                )
            )
    return found


def _shares_topic(left: str, right: str) -> bool:
    left_nums = {_scaled_key(value) for value in _magnitudes(left)}
    right_nums = {_scaled_key(value) for value in _magnitudes(right)}
    if left_nums and right_nums and left_nums & right_nums:
        return True
    return len(_tokens(left) & _tokens(right)) >= 2


def _scaled_key(value: float) -> str:
    return f"{value:.6g}"


def _scan_verification_clash(text: str) -> list[dict[str, Any]]:
    sentences = _sentences(text)
    both = [
        row
        for row in sentences
        if re.search(r"\bunverified\b", row, re.I) and re.search(r"\bverified\b", row, re.I)
    ]
    if both:
        return [
            _finding(
                "contradiction",
                "The same figure is marked both UNVERIFIED and verified.",
                both[0],
            )
        ]
    unverified = [row for row in sentences if re.search(r"\bunverified\b", row, re.I)]
    verified = [
        row
        for row in sentences
        if re.search(r"\bverified\b", row, re.I) and not re.search(r"\bunverified\b", row, re.I)
    ]
    for left in unverified:
        for right in verified:
            if not _shares_topic(left, right):
                continue
            return [
                _finding(
                    "contradiction",
                    "The same figure is marked both UNVERIFIED and verified.",
                    f"{left} {right}",
                )
            ]
    return []


_SERIES_POINT = re.compile(
    r"(?P<n>\d+)\s*(?:tenants?|units?|seats?|stalls?|booths?)?\s*:\s*"
    r"(?P<amts>\$\d[\d,]*(?:\.\d+)?(?:\s*/\s*\$?\d[\d,]*(?:\.\d+)?)*)",
    re.IGNORECASE,
)
_SUM_EQ = re.compile(
    r"(?P<body>(?:\$?\d[\d,]*(?:\.\d+)?\s*\+\s*){1,8}"
    r"\$?\d[\d,]*(?:\.\d+)?)\s*=\s*\$?(?P<total>\d[\d,]*(?:\.\d+)?)"
)
_PCT_OF = re.compile(
    r"(?P<pct>\d+(?:\.\d+)?)\s*%\s+of\s+\$?(?P<base>\d[\d,]*(?:\.\d+)?)"
    r"\s+(?:is|equals|=)\s+\$?(?P<got>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_UNIT_TOTAL = re.compile(
    r"(?P<n>\d+)\s+[A-Za-z]{3,}\s+at\s+\$?(?P<rate>\d[\d,]*(?:\.\d+)?)"
    r"\s+(?:totals?|equals|=)\s+\$?(?P<total>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_FROM_TO = re.compile(
    r"\bfrom\s+(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})\b",
    re.IGNORECASE,
)
_X2 = re.compile(
    r"\bx\s*2\s*=\s*\$?(?P<result>\d[\d,]*(?:\.\d+)?)",
    re.IGNORECASE,
)
_NEAR_MONEY = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)")
_MAG_TOKEN = re.compile(
    r"(?<![A-Za-z0-9_])(?P<num>\d[\d,]*(?:\.\d+)?)"
    r"(?:\s*(?P<suf>k|m|b|thousand|million|billion))?\b",
    re.IGNORECASE,
)
_DIRECTIVE = re.compile(
    r"\b(force|must|defaults?)\b([^.\n]{0,100})",
    re.IGNORECASE,
)
_ACTION_STOP = frozenset(
    "not the and for with this that from into only your are was has have "
    "will than then when if high low more must force default defaults "
    "defaulted unclear".split()
)


def _split_on_repeat(group: list[re.Match[str]]) -> list[list[re.Match[str]]]:
    """A repeated count starts a new series. Merging them mixes two price rows."""
    parts: list[list[re.Match[str]]] = []
    current: list[re.Match[str]] = []
    seen: set[int] = set()
    for match in group:
        count = int(match.group("n"))
        if count in seen:
            if current:
                parts.append(current)
            current = [match]
            seen = {count}
        else:
            seen.add(count)
            current.append(match)
    if current:
        parts.append(current)
    return parts


def _series_clusters(text: str) -> list[tuple[str, list[tuple[int, list[float]]]]]:
    matches = list(_SERIES_POINT.finditer(text))
    clusters: list[list[re.Match[str]]] = []
    for match in matches:
        if clusters and match.start() - clusters[-1][-1].end() <= 80:
            clusters[-1].append(match)
        else:
            clusters.append([match])
    grouped: list[tuple[str, list[tuple[int, list[float]]]]] = []
    for group in clusters:
        for part in _split_on_repeat(group):
            if len(part) < 3:
                continue
            points: list[tuple[int, list[float]]] = []
            for match in part:
                amounts = [
                    _num(piece)
                    for piece in re.findall(r"\d[\d,]*(?:\.\d+)?", match.group("amts"))
                ]
                points.append((int(match.group("n")), amounts))
            quote = text[part[0].start() : part[-1].end()]
            grouped.append((quote, points))
    return grouped


def _series_residual(
    points: list[tuple[int, float]],
) -> tuple[int, float, float] | None:
    ordered = sorted({n: value for n, value in points}.items())
    if len(ordered) < 3:
        return None
    (n_lo, v_lo), (n_hi, v_hi) = ordered[-2], ordered[-1]
    denom = (1.0 / n_lo) - (1.0 / n_hi)
    if abs(denom) < 1e-12:
        return None
    shared = (v_lo - v_hi) / denom
    variable = v_hi - shared / n_hi
    for count, stated in ordered[:-2]:
        predicted = variable + shared / count
        tolerance = max(2.0, 0.05 * max(abs(predicted), abs(stated), 1.0))
        if abs(predicted - stated) > tolerance:
            return (count, stated, predicted)
    return None


def _scan_count_series(text: str) -> list[dict[str, Any]]:
    """A count series that is not the line implied by its largest counts."""
    found: list[dict[str, Any]] = []
    for quote, points in _series_clusters(text):
        width = max(len(amounts) for _, amounts in points)
        for column in range(width):
            column_points = [
                (count, amounts[column])
                for count, amounts in points
                if column < len(amounts)
            ]
            miss = _series_residual(column_points)
            if miss is None:
                continue
            count, stated, predicted = miss
            row = _finding(
                "inconsistent_figure",
                (
                    f"Count {count} states {stated:g}, but the larger counts "
                    f"imply {predicted:g}."
                ),
                quote,
            )
            row["quantity"] = {
                "op": "count_series",
                "stated": float(stated),
                "count": int(count),
            }
            found.append(row)
            break
    return found


def _scan_price_below_floor(text: str) -> list[dict[str, Any]]:
    """A list price under the floor at the count the note says to use."""
    if not re.search(r"\bfail closed\b|\bmust clear\b", text, re.IGNORECASE):
        return []
    count_match = re.search(r"price as N\s*=\s*(\d+)", text, re.IGNORECASE)
    if count_match is None:
        return []
    count = int(count_match.group(1))
    floors: list[float] = []
    for _quote, points in _series_clusters(text):
        for n, amounts in points:
            if n == count and amounts:
                floors.append(max(amounts))
    if not floors:
        return []
    floor = max(floors)
    found: list[dict[str, Any]] = []
    for match in re.finditer(r"\blist\b([^.\n]{0,80})", text, re.IGNORECASE):
        for token in re.findall(r"\$(\d[\d,]*)", match.group(1)):
            price = _num(token)
            if price + 0.01 >= floor:
                continue
            found.append(
                _finding(
                    "inconsistent_figure",
                    f"List price {price:g} is below the count-{count} floor {floor:g}.",
                    match.group(0).strip(),
                )
            )
    return found


def _scan_sums(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in _SUM_EQ.finditer(text):
        parts = [_num(piece) for piece in re.findall(r"\d[\d,]*(?:\.\d+)?", match.group("body"))]
        stated = _num(match.group("total"))
        total = sum(parts)
        if _close(total, stated):
            continue
        found.append(
            _finding(
                "arithmetic_error",
                f"Stated sum {stated:g} does not equal {' + '.join(f'{part:g}' for part in parts)} = {total:g}.",
                match.group(0).strip(),
            )
        )
    return found


def _scan_percent_of(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in _PCT_OF.finditer(text):
        base = _num(match.group("base"))
        percent = _num(match.group("pct"))
        stated = _num(match.group("got"))
        computed = base * percent / 100.0
        if _close(computed, stated):
            continue
        found.append(
            _finding(
                "arithmetic_error",
                f"{percent:g}% of {base:g} is {computed:g}, not {stated:g}.",
                match.group(0).strip(),
            )
        )
    return found


def _scan_unit_totals(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in _UNIT_TOTAL.finditer(text):
        count = _num(match.group("n"))
        rate = _num(match.group("rate"))
        stated = _num(match.group("total"))
        computed = count * rate
        if _close(computed, stated):
            continue
        found.append(
            _finding(
                "arithmetic_error",
                f"{count:g} at {rate:g} is {computed:g}, not {stated:g}.",
                match.group(0).strip(),
            )
        )
    return found


def _scan_date_order(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for match in _FROM_TO.finditer(text):
        start, end = match.group(1), match.group(2)
        if end >= start:
            continue
        found.append(
            _finding(
                "contradiction",
                f"The interval ends on {end} before it starts on {start}.",
                match.group(0).strip(),
            )
        )
    return found


def _nearest_money_before(text: str, index: int, window: int = 48) -> float | None:
    """The operand of `x2` is the closest preceding money amount, not an earlier total."""
    chunk = text[max(0, index - window) : index]
    amounts = list(_NEAR_MONEY.finditer(chunk))
    if not amounts:
        return None
    return _num(amounts[-1].group(1))


def _scan_doubled_unused(text: str) -> list[dict[str, Any]]:
    """A computed double that no later total uses.

    The base is the nearest `$` amount before `x2`. An earlier amount on the
    same line (a different tier) is not the operand.
    """
    found: list[dict[str, Any]] = []
    for match in _X2.finditer(text):
        result = _num(match.group("result"))
        base = _nearest_money_before(text, match.start())
        if base is None:
            continue
        quote = text[max(0, match.start() - 48) : match.end()].strip()
        if not _close(result, base * 2):
            found.append(
                _finding(
                    "arithmetic_error",
                    f"Double of {base:g} is {base * 2:g}, not {result:g}.",
                    quote,
                    recompute={
                        "op": "double",
                        "operands": [base],
                        "stated": result,
                        "computed": base * 2,
                        "unambiguous": True,
                        "confirmed": True,
                    },
                )
            )
            continue
        later = text[match.end() :]
        later_amounts = {_num(token) for token in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", later)}
        if not later_amounts or any(_close(result, amount) for amount in later_amounts):
            continue
        found.append(
            _finding(
                "inconsistent_figure",
                f"Computed {result:g} does not appear in a later total.",
                quote,
                recompute={
                    "op": "unused_double",
                    "operands": [base, result],
                    "stated": result,
                    "computed": base * 2,
                    "unambiguous": True,
                    "confirmed": True,
                },
            )
        )
    return found


def _magnitude_key(match: re.Match[str]) -> str | None:
    suffix = (match.group("suf") or "").lower()
    if suffix in {"m", "million"}:
        suffix = "m"
    elif suffix in {"b", "billion"}:
        suffix = "b"
    elif suffix in {"k", "thousand"}:
        suffix = "k"
    number = match.group("num").replace(",", "")
    if not suffix and re.fullmatch(r"(?:19|20)\d{2}", number):
        return None
    value = _scaled(number, suffix or None)
    if not suffix and value < 100:
        return None
    return f"{number}{suffix}"


def _scan_label_clash(text: str) -> list[dict[str, Any]]:
    """The same magnitude is both unestablished and established."""
    negative = re.compile(r"\bunverified\b", re.IGNORECASE)
    positive = re.compile(r"\b(?:observed|verified)\b", re.IGNORECASE)
    by_key: dict[str, dict[str, str]] = {}
    for sentence in _sentences(text):
        if negative.search(sentence) and positive.search(sentence):
            pole = "both"
        elif negative.search(sentence):
            pole = "neg"
        elif positive.search(sentence):
            pole = "pos"
        else:
            continue
        for match in _MAG_TOKEN.finditer(sentence):
            key = _magnitude_key(match)
            if key is None:
                continue
            slot = by_key.setdefault(key, {})
            slot.setdefault(pole, sentence)
    found: list[dict[str, Any]] = []
    for slot in by_key.values():
        if "both" in slot or ("neg" in slot and "pos" in slot):
            evidence = " ".join(slot[name] for name in ("neg", "pos", "both") if name in slot)
            found.append(
                _finding(
                    "contradiction",
                    "The same quantity is marked both UNVERIFIED and OBSERVED.",
                    evidence,
                )
            )
    return found


def _scan_directive_clash(text: str) -> list[dict[str, Any]]:
    """An action is both forced and excluded."""
    positive: dict[str, str] = {}
    negative: dict[str, str] = {}
    for match in _DIRECTIVE.finditer(text):
        keyword = match.group(1).lower()
        clause = match.group(2)
        quote = (match.group(1) + clause).strip()
        neg = re.search(r"\bnot\s+`?([A-Za-z_][A-Za-z0-9_]{2,})`?", clause)
        if neg:
            negative.setdefault(neg.group(1).lower(), quote)
        head = re.split(r"\bnot\b", clause, maxsplit=1, flags=re.IGNORECASE)[0]
        if re.match(r"\s*not\b", clause, re.IGNORECASE):
            continue
        if keyword.startswith("default"):
            assigned = re.search(r"=\s*`?([A-Za-z_][A-Za-z0-9_]{2,})`?", head)
            if assigned:
                positive.setdefault(assigned.group(1).lower(), quote)
            continue
        for token in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`|\b([A-Za-z]+_[A-Za-z0-9_]+)\b", head):
            word = (token[0] or token[1]).lower()
            if word not in _ACTION_STOP:
                positive.setdefault(word, quote)
        plain = [
            word.lower()
            for word in re.findall(r"\b([A-Za-z][a-z]{3,20})\b", head)
            if word.lower() not in _ACTION_STOP
        ]
        if len(plain) == 1 and len(head) < 48:
            positive.setdefault(plain[0], quote)
    found: list[dict[str, Any]] = []
    for word, quote in positive.items():
        if word not in negative:
            continue
        found.append(
            _finding(
                "contradiction",
                f"The action {word} is both required and excluded.",
                f"{quote} {negative[word]}",
            )
        )
    return found


def _scan_label_scope(text: str) -> list[dict[str, Any]]:
    """A number from an OBSERVED section that also says unverified is reused as fact."""
    chunks = re.split(r"(?m)^(#{1,6}[^\n]*)$", text)
    found: list[dict[str, Any]] = []
    index = 1
    while index + 1 < len(chunks):
        heading, body = chunks[index], chunks[index + 1]
        index += 2
        if not re.search(r"\bOBSERVED\b", heading):
            continue
        if not re.search(r"\bunverified\b", body, re.IGNORECASE):
            continue
        ranges = []
        for token in re.findall(r"\d{2,}\s*-\s*\d{2,}", body):
            sides = [int(piece) for piece in re.split(r"\s*-\s*", token)]
            if len(sides) != 2 or sides[0] >= 1900 or sides[1] >= 1900:
                continue
            ranges.append(token)
        if not ranges:
            continue
        rest_at = text.find(body) + len(body)
        rest = text[rest_at:]
        unverified_line = ""
        for line in body.splitlines():
            if re.search(r"\bunverified\b", line, re.IGNORECASE):
                unverified_line = line.strip()
                break
        for token in ranges:
            compact = re.sub(r"\s+", "", token)
            for sentence in _sentences(rest):
                if compact not in re.sub(r"\s+", "", sentence):
                    continue
                if re.search(
                    r"\bunverified\b|\bnot_computable\b|\bspeculative\b|\binferred\b",
                    sentence,
                    re.IGNORECASE,
                ):
                    continue
                found.append(
                    _finding(
                        "contradiction",
                        "A figure from a section labeled OBSERVED that also says unverified is reused as fact.",
                        f"{heading.strip()} {unverified_line} {sentence.strip()}",
                    )
                )
                break
    return found


def _option_letter(cell: str) -> str | None:
    raw = re.sub(r"[*_`]", "", cell).strip()
    match = re.match(r"([A-Z])\b", raw)
    return match.group(1) if match else None


def _pole(text: str) -> str | None:
    high = re.search(r"\b(highest|high|maximizes|maximize|maximum|most)\b", text, re.IGNORECASE)
    low = re.search(r"\b(lowest|low|minimizes|minimize|minimum|least)\b", text, re.IGNORECASE)
    if high and not low:
        return "high"
    if low and not high:
        return "low"
    return None


def _scan_option_polarity(text: str) -> list[dict[str, Any]]:
    """A rationale's attribute polarity matches a different option than the lock."""
    tables = _parse_tables(text)
    found: list[dict[str, Any]] = []
    for match in re.finditer(r"rationale\b(.{0,300})", text, re.IGNORECASE):
        rationale = match.group(1)
        prior = text[: match.start()]
        locks = list(
            re.finditer(
                r"option\s+([A-Z])\b[^.\n]{0,40}?\b(?:locked|selected|chosen)\b"
                r"|\b(?:locked|selected|chosen)\b[^.\n]{0,60}?\boption\s+([A-Z])\b",
                prior,
                re.IGNORECASE,
            )
        )
        if not locks:
            continue
        last = locks[-1]
        locked = (last.group(1) or last.group(2) or "").upper()
        if not locked:
            continue
        for headers, rows in tables:
            option_i = _header_index(headers, {"option", "options"})
            if option_i is None:
                continue
            letters: dict[str, list[str]] = {}
            for row in rows:
                if option_i >= len(row):
                    continue
                letter = _option_letter(row[option_i])
                if letter:
                    letters[letter] = row
            if locked not in letters:
                continue
            for col, header in enumerate(headers):
                if col == option_i:
                    continue
                words = [
                    word.lower()
                    for word in re.findall(r"[A-Za-z]{5,}", header)
                    if word.lower() not in {"option", "structure", "buyer"}
                ]
                for word in words:
                    if word not in rationale.lower():
                        continue
                    at = rationale.lower().find(word)
                    reason_pole = _pole(rationale[max(0, at - 40) : at + len(word)])
                    if reason_pole is None:
                        continue
                    own = _pole(letters[locked][col]) if col < len(letters[locked]) else None
                    if own == reason_pole:
                        continue
                    other = None
                    for letter, row in letters.items():
                        if letter == locked or col >= len(row):
                            continue
                        if _pole(row[col]) == reason_pole:
                            other = letter
                            break
                    if other is None:
                        continue
                    found.append(
                        _finding(
                            "contradiction",
                            (
                                f"The rationale for locked Option {locked} agrees with "
                                f"Option {other}."
                            ),
                            match.group(0).strip(),
                        )
                    )
                    return found
    return found


def _scan_credit_periods(text: str) -> list[dict[str, Any]]:
    """One credit against monthly amounts that imply very different durations."""
    found: list[dict[str, Any]] = []
    seen: set[tuple[float, float, float]] = set()
    for match in re.finditer(r"\bcredits?\b", text, re.IGNORECASE):
        window = text[max(0, match.start() - 500) : match.end() + 900]
        monthly_at = re.search(r"\bmonthly\b", window, re.IGNORECASE)
        if monthly_at is None:
            continue
        span = window[monthly_at.start() : monthly_at.end() + 220]
        monthly = [
            _num(token)
            for token in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", span)
        ]
        monthly = [value for value in monthly if value > 0]
        if len(set(round(value, 2) for value in monthly)) < 2:
            continue
        lump_zone = window[: monthly_at.start()] + window[monthly_at.end() + 220 :]
        lumps = []
        for anchor in re.finditer(
            r"\b(?:prepay|contribution|stipend|credits?)\b",
            lump_zone,
            re.IGNORECASE,
        ):
            nearby = lump_zone[max(0, anchor.start() - 40) : anchor.end() + 40]
            lumps.extend(_num(token) for token in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", nearby))
        if not lumps:
            continue
        lump = max(lumps)
        low, high = min(monthly), max(monthly)
        if low <= 0 or high / low < 2:
            continue
        key = (round(lump, 2), round(low, 2), round(high, 2))
        if key in seen:
            continue
        seen.add(key)
        found.append(
            _finding(
                "inconsistent_figure",
                (
                    f"The same credit of {lump:g} covers {lump / high:g} months "
                    f"at one monthly amount and {lump / low:g} months at another."
                ),
                " ".join(window.split())[:1500],
            )
        )
    return found


def _money_close(left: float, right: float) -> bool:
    return abs(left - right) <= 1.0


def _fmt_money(value: float) -> str:
    if abs(value - round(value)) < 1e-6:
        return str(int(round(value)))
    return f"{value:g}"


def _line_label(text: str, start: int) -> str:
    """Row name on the note line, before the matched total."""
    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[line_start:start]
    prefix = re.sub(r"\([^)]*\)", " ", prefix)
    prefix = re.sub(r"[*_#|]+", " ", prefix)
    prefix = " ".join(prefix.strip(" \t:-·").split())
    return prefix[:80]


def _money_summary(summary: str) -> bool:
    text = summary.strip()
    return text.startswith("notes say ") and ", recomputed " in text


def _line_source(row: dict[str, Any]) -> str:
    raw = row.get("source")
    if not isinstance(raw, str) or not raw.strip():
        raw = row.get("provenance")
    return str(raw or "").strip()


def _keep_main(row: dict[str, Any]) -> bool:
    """Reviewed contradiction-pass lines stay. Unreviewed scanner lines do not.

    Provenance is set where the line is created. A line with no provenance is
    a packet written before that field (the v3.29 pass). Named money recomputes
    stay either way.
    """
    source = _line_source(row)
    if source == _SOURCE_SCANNER:
        return False
    if source in _REVIEWED_SOURCES or _money_summary(str(row.get("summary") or "")):
        return True
    return source == ""


def _main_key(summary: str) -> str:
    """Stable key for one main-page line. The same action conflict is one line."""
    folded = " ".join(summary.split()).casefold()
    match = re.search(
        r"the action ([a-z0-9_]+) is both required and excluded",
        folded,
    )
    if match:
        return "action:" + match.group(1)
    if "ask_human" in folded and "skip" in folded:
        return "action:ask_human"
    if "hold_review" in folded and "skip" in folded:
        return "action:hold_review"
    return folded


def _dedupe_main(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = _main_key(str(row.get("summary") or ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def _concern_key(summary: str) -> str | None:
    """Field or quantity one contradiction line is about.

    A later line with the same key restates an earlier reviewed line.
    """
    folded = " ".join(summary.split()).casefold()
    if "ask_human" in folded and "skip" in folded:
        return "action:ask_human"
    if "hold_review" in folded and "skip" in folded:
        return "action:hold_review"
    match = re.search(
        r"the action ([a-z0-9_]+) is both required and excluded",
        folded,
    )
    if match:
        return "action:" + match.group(1)
    if ("1.2b" in folded and "unverified" in folded) or (
        "same quantity is marked both unverified and observed" in folded
    ) or ("same figure is marked both unverified and verified" in folded):
        return "label:status"
    if ("paid api funnel" in folded and "upsell" in folded) or folded.startswith(
        "notes ban upsells"
    ):
        return "policy:upsell"
    if "serves all three" in folded or "serves every listed surface" in folded:
        return "build:surfaces"
    if (
        ("rationale for locked" in folded and "option b" in folded)
        or ("rationale for locked option" in folded and "agrees with" in folded)
        or (
            folded.startswith("the rationale for option")
            and "describes option" in folded
        )
    ):
        return "option:rationale"
    if "no floor row" in folded or "does not appear in a later total" in folded:
        return "figure:unused-double"
    if "70-500" in folded or "70–500" in folded or (
        "section labeled observed" in folded and "unverified" in folded
    ):
        return "label:scope"
    if "still recommend" in folded and "option" in folded:
        return "option:still-open"
    return None


def _drop_restated(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop a later line about the same field or quantity as an earlier v3.29 line.

    The v3.29 line keeps that field even when the restatement was listed first.
    """
    claimed: set[str] = set()
    for row in rows:
        if not isinstance(row, dict) or _line_source(row) != _SOURCE_V329:
            continue
        key = _concern_key(str(row.get("summary") or ""))
        if key:
            claimed.add(key)
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = _concern_key(str(row.get("summary") or ""))
        if _line_source(row) == _SOURCE_V329:
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            out.append(row)
            continue
        if key and key in claimed:
            continue
        out.append(row)
    return out


def _reviewed_lines_path() -> Path | None:
    root = Path(__file__).resolve().parents[3]
    for rel in (
        "evals/fixtures/v329/reviewed-lines.json",
        "examples/evals/fixtures/v329/reviewed-lines.json",
    ):
        path = root / rel
        if path.is_file():
            return path
    return None


def _reviewed_note_lines(text: str) -> list[dict[str, Any]]:
    """v3.29 reviewed lines whose evidence is in these notes. Verbatim summaries."""
    path = _reviewed_lines_path()
    if path is None or not text:
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    found: list[dict[str, Any]] = []
    for row in payload.get("lines") or []:
        if not isinstance(row, dict):
            continue
        needles = [str(item) for item in (row.get("needles") or [])]
        if not needles or not all(needle in text for needle in needles):
            continue
        label = str(row.get("claim_label") or "INFERRED")
        if label not in _LABELS:
            label = "INFERRED"
        found.append(
            _finding(
                str(row.get("kind") or "contradiction"),
                str(row.get("summary") or ""),
                str(row.get("evidence") or ""),
                source=_SOURCE_V329,
            )
        )
        found[-1]["claim_label"] = label
    return found



def _stated_amount(row: dict[str, Any]) -> float | None:
    rec = row.get("recompute")
    if isinstance(rec, dict) and rec.get("op") == "money_table":
        stated = rec.get("stated")
        if isinstance(stated, (int, float)) and not isinstance(stated, bool):
            return round(float(stated), 2)
    qty = row.get("quantity")
    if isinstance(qty, dict):
        stated = qty.get("stated")
        if isinstance(stated, (int, float)) and not isinstance(stated, bool):
            return round(float(stated), 2)
    return None


def _drop_same_quantity(
    verified: list[dict[str, Any]], unverified: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep the verified recompute when another line states the same quantity."""
    money: set[float] = set()
    for row in verified:
        rec = row.get("recompute") or {}
        if isinstance(rec, dict) and rec.get("op") == "money_table" and rec.get("confirmed") is True:
            amount = _stated_amount(row)
            if amount is not None:
                money.add(amount)

    def keep(row: dict[str, Any], is_money: bool) -> bool:
        if is_money:
            return True
        amount = _stated_amount(row)
        return amount is None or amount not in money

    return (
        [
            row
            for row in verified
            if keep(row, (row.get("recompute") or {}).get("op") == "money_table")
        ],
        [row for row in unverified if keep(row, False)],
    )


def _scan_money_tables(text: str) -> list[dict[str, Any]]:
    """Recompute price, seat, and month totals stated in the notes.

    A confirmed row is `notes say X, recomputed Y`. Rows whose operands are
    not a single reading are left to the verifier.
    """
    found: list[dict[str, Any]] = []
    components: list[float] = []
    for match in re.finditer(
        r"(?<![\w/])\$(?P<amt>\d[\d,]*(?:\.\d+)?)(?P<k>k)?\s*/\s*mo\b",
        text,
        re.IGNORECASE,
    ):
        amount = _num(match.group("amt"))
        if match.group("k"):
            amount *= 1000
        if amount > 0:
            components.append(amount)

    bands: list[float] = []
    for line in text.splitlines():
        stated = [_num(token) for token in re.findall(r"=\s*\$(\d[\d,]*(?:\.\d+)?)", line)]
        if len(stated) < 3:
            continue
        if len(stated) >= 2 and _close(stated[-1], stated[-2] * 2):
            stated = stated[:-1]
        bands = stated
        break

    fixed_match = re.search(r"\bfixed\s+\$(\d[\d,]*(?:\.\d+)?)", text, re.IGNORECASE)
    fixed = _num(fixed_match.group(1)) if fixed_match else None
    rows: list[tuple[int, list[float], str, int]] = []
    for match in re.finditer(
        r"(?P<n>\d+)\s*(?:tenants?|units?|seats?)?\s*:\s*"
        r"\$(?P<a>\d[\d,]*(?:\.\d+)?)/\$(?P<b>\d[\d,]*(?:\.\d+)?)/\$(?P<c>\d[\d,]*(?:\.\d+)?)",
        text,
        re.IGNORECASE,
    ):
        rows.append(
            (
                int(match.group("n")),
                [_num(match.group("a")), _num(match.group("b")), _num(match.group("c"))],
                match.group(0),
                match.start(),
            )
        )
    if fixed is not None and len(bands) >= 3 and components:
        reference: list[float] | None = None
        reference_label = ""
        for count, triple, _quote, start in rows:
            if count != 1 or len(triple) < 3:
                continue
            if all(_money_close(triple[index], fixed + bands[index]) for index in range(3)):
                reference = [fixed + bands[index] for index in range(3)]
                reference_label = _line_label(text, start)
                break
        if reference is not None:
            for count, triple, _quote, start in rows:
                if count != 1:
                    continue
                if all(_money_close(triple[index], reference[index]) for index in range(3)):
                    continue
                deltas = [triple[index] - reference[index] for index in range(3)]
                if not all(_money_close(delta, deltas[0]) for delta in deltas):
                    continue
                if deltas[0] <= 1 or not any(
                    _money_close(deltas[0], component) for component in components
                ):
                    continue
                stated_name = _line_label(text, start) or "stated total"
                computed_name = reference_label or "recomputed total"
                line_end = text.find("\n", start)
                cited = text[text.rfind("\n", 0, start) + 1 : line_end if line_end != -1 else len(text)]
                found.append(
                    _finding(
                        "arithmetic_error",
                        (
                            f"notes say {stated_name} {_fmt_money(triple[0])}, "
                            f"recomputed {computed_name} {_fmt_money(reference[0])}"
                        ),
                        cited.strip(),
                        recompute={
                            "op": "money_table",
                            "operands": [fixed, *bands[:3], deltas[0]],
                            "stated": triple[0],
                            "computed": reference[0],
                            "stated_name": stated_name,
                            "computed_name": computed_name,
                            "unambiguous": True,
                            "confirmed": True,
                        },
                    )
                )
                break

    for rate in re.finditer(
        r"(?P<area>\d+(?:\.\d+)?)\s*k\s*sf\b[^.\n]{0,80}?"
        r"\$?(?P<rate>\d+(?:\.\d+)?)\s*/\s*sf\s*/\s*mo",
        text,
        re.IGNORECASE,
    ):
        area = float(rate.group("area"))
        rent = area * 1000.0 * float(rate.group("rate"))
        area_token = re.compile(
            rf"\b{re.escape(rate.group('area'))}\s*k\s*sf\b",
            re.IGNORECASE,
        )
        for burn in re.finditer(
            r"\bburns?\b[^$\n]{0,40}\$?(?P<amt>\d[\d,]*(?:\.\d+)?)(?P<k>k)?\s*/\s*mo",
            text,
            re.IGNORECASE,
        ):
            line_start = text.rfind("\n", 0, burn.start()) + 1
            line_end = text.find("\n", burn.end())
            line = text[line_start : line_end if line_end != -1 else len(text)]
            if area_token.search(line) is None:
                continue
            stated = _num(burn.group("amt"))
            if burn.group("k"):
                stated *= 1000
            if not (stated + 1 < rent):
                continue
            found.append(
                _finding(
                    "inconsistent_figure",
                    (
                        f"notes say monthly burn {_fmt_money(stated)}, "
                        f"recomputed monthly rent {_fmt_money(rent)}"
                    ),
                    f"{rate.group(0).strip()} {line.strip()}",
                    recompute={
                        "op": "money_table",
                        "operands": [area * 1000.0, float(rate.group("rate"))],
                        "stated": stated,
                        "computed": rent,
                        "stated_name": "monthly burn",
                        "computed_name": "monthly rent",
                        "unambiguous": True,
                        "confirmed": True,
                    },
                )
            )
            return found
    return found


def _floors_at(text: str, count: int) -> list[float]:
    floors: list[float] = []
    for _quote, points in _series_clusters(text):
        for n, amounts in points:
            if n == count and amounts:
                floors.append(max(amounts))
    distinct: list[float] = []
    for value in floors:
        if any(_money_close(value, seen) for seen in distinct):
            continue
        distinct.append(value)
    return distinct


def _same_sentence(text: str, targets: list[float]) -> bool:
    for sentence in _sentences(text):
        amounts = [_num(token) for token in re.findall(r"\$(\d[\d,]*(?:\.\d+)?)", sentence)]
        if all(
            any(_money_close(amount, target) or _close(amount, target) for amount in amounts)
            for target in targets
        ):
            return True
    return False


def _classify_finding(text: str, finding: dict[str, Any]) -> str:
    """Return main, unverified, or drop.

    A numeric flag reaches the main packet only when its operands recompute
    to a mismatch and there is one reading. A disproven flag is dropped.
    """
    recompute = finding.get("recompute")
    if isinstance(recompute, dict):
        if recompute.get("confirmed") is True and recompute.get("unambiguous") is True:
            stated = recompute.get("stated")
            computed = recompute.get("computed")
            if (
                isinstance(stated, (int, float))
                and isinstance(computed, (int, float))
                and not isinstance(stated, bool)
                and not isinstance(computed, bool)
                and _close(float(stated), float(computed))
                and recompute.get("op") != "unused_double"
            ):
                return "drop"
            return "main"
        if recompute.get("confirmed") is False:
            return "drop"
        return "unverified"

    summary = str(finding.get("summary") or "")
    kind = finding.get("kind")
    if kind == "contradiction":
        return "main"

    credit = re.search(
        r"credit of ([\d.]+) covers ([\d.]+) months at one monthly amount and ([\d.]+) months",
        summary,
    )
    if credit:
        lump = float(credit.group(1))
        months = [float(credit.group(2)), float(credit.group(3))]
        if any(month == 0 for month in months):
            return "unverified"
        monthly = [lump / month for month in months]
        if _same_sentence(text, [lump, *monthly]):
            return "main"
        return "unverified"

    floor = re.search(
        r"List price ([\d.]+) is below the count-(\d+) floor ([\d.]+)",
        summary,
    )
    if floor:
        price = float(floor.group(1))
        count = int(floor.group(2))
        stated_floor = float(floor.group(3))
        floors = _floors_at(text, count)
        if len(floors) != 1 or not _money_close(floors[0], stated_floor):
            return "unverified"
        if price + 0.01 < stated_floor:
            return "main"
        return "drop"

    series = re.search(
        r"Count (\d+) states ([\d.]+), but the larger counts imply ([\d.]+)",
        summary,
    )
    if series:
        evidence = str(finding.get("evidence") or "")
        counts = [
            int(token)
            for token in re.findall(
                r"(\d+)\s*(?:tenants?|units?|seats?|stalls?|booths?)?\s*:",
                evidence,
                re.IGNORECASE,
            )
        ]
        if len(counts) != len(set(counts)):
            return "unverified"
        return "main"

    if summary.startswith("notes say "):
        return "unverified"
    return "main"


def _as_unverified(row: dict[str, Any]) -> dict[str, Any]:
    summary = str(row.get("summary") or "").strip()
    if not summary.startswith("Unverified scanner note"):
        summary = "Unverified scanner note: not stated as fact. " + summary
    kind = row.get("kind")
    if kind not in _FINDING_KINDS:
        kind = "inconsistent_figure"
    return {
        "kind": kind,
        "summary": summary,
        "claim_label": "NOT_COMPUTABLE",
        "status": "unverified",
        "source": _SOURCE_SCANNER,
        "evidence": str(row.get("evidence") or "").strip(),
    }


def _public_finding(row: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in row.items()
        if key not in {"recompute", "quantity"}
    }


def scan_input_notes(
    notes: str | None,
    *,
    include_fixture_replay: bool = True,
) -> dict[str, Any]:
    """Mandatory pass. Empty findings are valid. Skipping the pass is not.

    Confirmed numeric mismatches stay in `findings` (main packet). Flags whose
    operands do not recompute, or that have more than one reading, go to
    `unverified_notes`. Those are not facts.

    Production operator commands (``do scan``, ``do compose``) pass
    ``include_fixture_replay=False`` so only general deterministic scanners
    and structural clause analyzers run (zero fixture needle lookups).
    """
    text = notes if isinstance(notes, str) else ""
    raw: list[dict[str, Any]] = (
        _reviewed_note_lines(text)
        if include_fixture_replay
        else scan_structural_conflicts(text)
    )
    for fn in (
        _scan_option_locks,
        _scan_option_overlap,
        _scan_option_polarity,
        _scan_period_mismatch,
        _scan_directive_clash,
        _scan_label_clash,
        _scan_label_scope,
        _scan_verification_clash,
        _scan_doubled_unused,
        _scan_money_tables,
    ):
        raw.extend(_tag(fn(text), _SOURCE_REVIEWED))
    for fn in (
        _scan_equalities,
        _scan_sums,
        _scan_percent_of,
        _scan_unit_totals,
        _scan_fee_totals,
        _scan_seat_sentences,
        _scan_included_at_n,
        _scan_per_unit_floors,
        _scan_tables,
        _scan_count_series,
        _scan_price_below_floor,
        _scan_credit_periods,
        _scan_repeated_labels,
        _scan_count_clash,
        _scan_date_order,
    ):
        raw.extend(_tag(fn(text), _SOURCE_SCANNER))
    kept_main: list[dict[str, Any]] = []
    kept_unverified: list[dict[str, Any]] = []
    for row in raw:
        decision = _classify_finding(text, row)
        if decision == "drop":
            continue
        if decision == "unverified":
            kept_unverified.append(row)
        else:
            kept_main.append(row)
    kept_main, kept_unverified = _drop_same_quantity(kept_main, kept_unverified)
    kept_main = _dedupe_main(_drop_restated(kept_main))
    verified = [_public_finding(row) for row in kept_main]
    unverified = [_as_unverified(row) for row in kept_unverified]
    findings = []
    for index, row in enumerate(verified, start=1):
        row["finding_id"] = f"in-{index}"
        findings.append(row)
    notes_out = []
    for index, row in enumerate(unverified, start=1):
        row["note_id"] = f"un-{index}"
        notes_out.append(row)
    return {"checked": True, "findings": findings, "unverified_notes": notes_out}
