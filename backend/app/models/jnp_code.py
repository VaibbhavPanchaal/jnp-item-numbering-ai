"""Deterministic JNP 11-Character Part Number Engine (Manual §7–9, Rules 08–13).

Format: [MASTER:2][GROUP:2][TYPE:2][SPEC:3][RUN:2]
Regex:  ^[A-Z]{2}[A-Z]{2}[A-Z0-9]{2}[A-Z0-9]{3}\\d{2}$
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass

from app.models.jnp_taxonomy import (
    BRAND_NOISE_TOKENS,
    EQ_PART_BRAND_PREFIXES,
    EQ_PART_SUB_MAP,
    NONMANUAL_SUGGESTION_MAP,
    OFFICIAL_MASTER_MAP,
    OFFICIAL_PAIR_MAP,
    SYNONYM_GROUPS,
)

JNP_CODE_REGEX = re.compile(r"^[A-Z]{2}[A-Z]{2}[A-Z0-9]{2}[A-Z0-9]{3}\d{2}$")
EQ_PART_CODE_REGEX = re.compile(r"^EQ[A-Z]{2}-[A-Z0-9]{5}\d{2}$")
OEM_PUNCT_REGEX = re.compile(r"[.\-/]")


class InvalidJnpCodeError(ValueError):
    """Raised when a part number or segment violates JNP Manual v1.0."""


class SequenceExhaustedError(RuntimeError):
    """Raised when a (MT, GR, TP, SPEC) bucket reaches running number 99."""


@dataclass(frozen=True)
class ParsedJnpCode:
    code: str
    master_code: str
    group_code: str
    type_code: str
    spec_code: str
    run_no: str
    is_official_manual: bool
    master_name: str
    group_name: str
    suggested_master: str | None = None
    suggested_group: str | None = None
    note: str = ""


# Precompute bidirectional synonym lookup map
_SYNONYM_CANON: dict[str, str] = {}
_SYNONYM_EXPANSION: dict[str, set[str]] = {}
for _canon, _alts in SYNONYM_GROUPS:
    group_terms = {_canon, *_alts}
    for _t in group_terms:
        _SYNONYM_CANON[_t] = _canon
        _SYNONYM_EXPANSION[_t] = group_terms


def normalize_for_match(text: str) -> str:
    """Uppercase, strip punctuation noise, collapse whitespace, keep digits/units."""
    if not text:
        return ""
    up = text.upper().replace("&", " AND ")
    up = re.sub(r"[^A-Z0-9/.\"'\s]", " ", up)
    up = re.sub(r"\bM\s*S\b", "MS", up)
    up = re.sub(r"\bM\s*-\s*(\d+)\b", r"M\1", up)
    up = re.sub(r"\s+", " ", up).strip()
    # Replace known single-token typos with canonical form
    tokens = []
    for tok in up.split(" "):
        clean = tok.strip(".\"'")
        tokens.append(_SYNONYM_CANON.get(clean, clean))
    return " ".join(t for t in tokens if t)


def expand_query_tokens(text: str) -> set[str]:
    """Expand search query tokens with JNP typos and Hindi/Gujarati site aliases."""
    base = normalize_for_match(text)
    expanded: set[str] = set()
    for tok in base.split(" "):
        if not tok:
            continue
        expanded.add(tok)
        if tok in _SYNONYM_EXPANSION:
            expanded.update(_SYNONYM_EXPANSION[tok])
    return expanded


def strip_brand_tokens(text: str) -> str:
    """Remove brand/supplier tokens for Rule 06 brand-invariant dedupe comparison."""
    norm = normalize_for_match(text)
    kept = [t for t in norm.split(" ") if t not in BRAND_NOISE_TOKENS]
    return " ".join(kept) if kept else norm


def standardize_item_name(name: str) -> str:
    """Rule 07: Clean UPPERCASE standardized item name."""
    if not name:
        return ""
    cleaned = re.sub(r"\s+", " ", name.strip().upper())
    cleaned = re.sub(r"\s*\(NAME TO B[ER] EDITED\)\s*", "", cleaned)
    return cleaned.strip()


def validate_master_group(master_code: str, group_code: str) -> None:
    mt = (master_code or "").upper().strip()
    gr = (group_code or "").upper().strip()
    if mt not in OFFICIAL_MASTER_MAP:
        raise InvalidJnpCodeError(f"Unknown Master Code '{mt}'. Must be one of {sorted(OFFICIAL_MASTER_MAP)}.")
    if mt == "CH":
        raise InvalidJnpCodeError("Master Code 'CH' (CHEMICAL) has no approved sub-categories in Manual v1.0. Escalate or choose a mapped v1.0 group.")
    if (mt, gr) not in OFFICIAL_PAIR_MAP:
        raise InvalidJnpCodeError(f"Sub-Category '{gr}' is NOT approved under Master '{mt}' in Manual v1.0.")


def normalize_type_code(raw: str) -> str:
    alnum = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    if len(alnum) < 2:
        alnum = (alnum + "XX")[:2]
    return alnum[:2]


def suggest_type_code(name: str, existing_codes: dict[str, str] | None = None) -> str:
    """Suggest a 2-char uppercase TYPE code from item name, reusing known codes first."""
    norm = normalize_for_match(name)
    if existing_codes:
        # Sort longer synonyms first for accurate match
        for phrase, code in sorted(existing_codes.items(), key=lambda kv: len(kv[0]), reverse=True):
            if re.search(rf"\b{re.escape(phrase)}\b", norm):
                return normalize_type_code(code)
    words = [w for w in norm.split(" ") if w not in BRAND_NOISE_TOKENS and not w.isdigit() and len(w) >= 2]
    if not words:
        return "GN"
    # Prefer initials of first two meaningful words, else first two chars
    if len(words) >= 2 and words[0][0].isalpha() and words[1][0].isalpha():
        return f"{words[0][0]}{words[1][0]}"
    w = re.sub(r"[^A-Z0-9]", "", words[0])
    return (w + "X")[:2]


def normalize_spec_code(raw_spec: str | None) -> str:
    """Match existing JNP 3-char SPEC convention (locked in /grill-me Round 2).

    Examples:
      - None / "" / "0" -> "000"
      - "53 Grade" -> "053"
      - "16 MM" -> "016"
      - "1200 MM" -> "120" (>=1000mm divided by 10, matching MTPRPR15003 & MTSTSP26001)
      - "1/2\"" -> "015" (nominal DN mm approximation)
      - "1.5 HP" -> "015" (scaled x10)
      - "3DX" -> "3DX"
      - "PC210" -> "210"
    """
    if not raw_spec:
        return "000"
    s = raw_spec.strip().upper()
    if s in ("", "0", "00", "000", "NONE", "NA", "N/A", "STD", "STANDARD"):
        return "000"

    # Already an exact 3-char alphanumeric token (e.g., "3DX", "053", "210")
    if re.fullmatch(r"[A-Z0-9]{3}", s) and not re.fullmatch(r"\d{3}", s):
        return s

    # Common inch-fraction nominal DN mappings
    frac_map = {
        "1/4": "008",
        "3/8": "010",
        "1/2": "015",
        "3/4": "020",
        "1-1/4": "032",
        "1 1/4": "032",
        "1-1/2": "040",
        "1 1/2": "040",
        "2-1/2": "065",
        "2 1/2": "065",
    }
    for frac, code in frac_map.items():
        if frac in s and ('"' in s or "INCH" in s or "IN" in s or s == frac):
            return code

    # Decimal with unit like 1.5 HP / 7.5 HP / 3.5 KVA
    m_dec = re.search(r"(\d+)\.(\d+)", s)
    if m_dec:
        scaled = int(m_dec.group(1)) * 10 + int(m_dec.group(2)[0])
        return f"{min(scaled, 999):03d}"

    # Model code like PC210, EX210, N2832
    m_mod = re.search(r"\b(?:PC|EX|ZAXIS|FR|N)(\d{3,4})\b", s)
    if m_mod:
        return m_mod.group(1)[-3:]

    # Explicit MM/KVA/V/A/GRADE/M integers
    m_num = re.search(r"(\d{1,5})\s*(MM|CM|MTR|M|KVA|KW|HP|V|A|KG|TON|GRADE|GRD|INCH)?\b", s)
    if m_num:
        val = int(m_num.group(1))
        unit = m_num.group(2) or ""
        if unit == "MM" and val >= 1000:
            val = val // 10
        elif val >= 1000:
            val = val // 10
        return f"{min(val, 999):03d}"

    # Fallback: strip non-alnum, left-pad or trim to 3 chars
    alnum = re.sub(r"[^A-Z0-9]", "", s)
    if not alnum:
        return "000"
    return alnum[:3].rjust(3, "0")


def extract_spec_from_name(name: str) -> str:
    """Pull best candidate spec token from an ERP item description."""
    up = (name or "").upper()
    if m := re.search(r"\b(\d{2})\s*GRADE\b", up):
        return normalize_spec_code(m.group(1))
    if m := re.search(r"\bOPC\s*-?\s*(\d{2})\b", up):
        return normalize_spec_code(m.group(1))
    if m := re.search(r"\b(3DX|4DX|2DX)\b", up):
        return m.group(1)
    if m := re.search(r"\b(?:PC|EX)(\d{3})\b", up):
        return m.group(1)
    if m := re.search(r"\bM\s*-?\s*(\d{2})\b", up):
        return normalize_spec_code(m.group(1))
    if m := re.search(r"\b(\d-\d/\d|\d/\d)\s*(?:\"|INCH|IN\b)?", up):
        return normalize_spec_code(m.group(1) + '"')
    if m := re.search(r"\b(\d+(?:\.\d+)?)\s*(MM|KVA|HP|KW|AMP|V|KG|L|LTR|INCH)\b", up):
        return normalize_spec_code(f"{m.group(1)} {m.group(2)}")
    return "000"


def format_jnp_code(
    master_code: str,
    group_code: str,
    type_code: str,
    spec_code: str,
    run_no: int | str,
    *,
    strict_manual: bool = True,
) -> str:
    mt = (master_code or "").upper().strip()
    gr = (group_code or "").upper().strip()
    tp = normalize_type_code(type_code)
    sp = normalize_spec_code(spec_code) if len(str(spec_code or "").strip()) != 3 or not re.fullmatch(r"[A-Z0-9]{3}", str(spec_code).upper().strip()) else str(spec_code).upper().strip()
    run_int = int(run_no)
    if run_int < 1 or run_int > 99:
        raise SequenceExhaustedError(f"Running number must be 01..99 (got {run_int}) for {mt}{gr}{tp}{sp}.")
    if strict_manual:
        validate_master_group(mt, gr)
    code = f"{mt}{gr}{tp}{sp}{run_int:02d}"
    if not JNP_CODE_REGEX.fullmatch(code):
        raise InvalidJnpCodeError(f"Generated code '{code}' failed 11-char JNP regex validation.")
    return code


def parse_jnp_code(code: str) -> ParsedJnpCode:
    """Decode any 11-char JNP code OR 12-char EQXX-YYYYY## equipment part code."""
    c = (code or "").strip().upper()
    if EQ_PART_CODE_REGEX.fullmatch(c):
        return parse_eq_part_code(c)
    if not JNP_CODE_REGEX.fullmatch(c):
        raise InvalidJnpCodeError(
            f"'{code}' is not a valid 11-char General code or 12-char EQXX-YYYYY## Equipment Part code."
        )
    mt, gr, tp, sp, rn = c[:2], c[2:4], c[4:6], c[6:9], c[9:11]
    is_official = (mt, gr) in OFFICIAL_PAIR_MAP
    master_name = OFFICIAL_MASTER_MAP.get(mt, ("UNKNOWN", "#8E8E93", 0))[0]
    group_name = OFFICIAL_PAIR_MAP.get((mt, gr), "NON-MANUAL / EXTENDED")
    sug_mt = sug_gr = None
    note = ""
    if not is_official:
        pfx = mt + gr
        if pfx in NONMANUAL_SUGGESTION_MAP:
            sug_mt, sug_gr, note = NONMANUAL_SUGGESTION_MAP[pfx]
        else:
            note = f"Prefix '{pfx}' is not defined in Manual v1.0."
    return ParsedJnpCode(
        code=c,
        master_code=mt,
        group_code=gr,
        type_code=tp,
        spec_code=sp,
        run_no=rn,
        is_official_manual=is_official,
        master_name=master_name,
        group_name=group_name,
        suggested_master=sug_mt,
        suggested_group=sug_gr,
        note=note,
    )


def validate_eq_sub_code(sub_code: str) -> str:
    sub = (sub_code or "").upper().strip()
    if sub not in EQ_PART_SUB_MAP:
        raise InvalidJnpCodeError(
            f"Unknown Equipment Part Sub-Code '{sub}'. Must be one of {sorted(EQ_PART_SUB_MAP)}."
        )
    return sub


def normalize_eq_name_code(raw: str) -> str:
    """Normalize Part Name Code to exactly 5 uppercase alphanumeric characters.

    Follows Section 2.3B zero-padding rule when brand prefix + abbreviation < 5 chars
    (e.g., J + TH -> J00TH, J + SCK -> J0SCK, TH + K5 -> THK50).
    """
    alnum = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    if not alnum:
        raise InvalidJnpCodeError("Part Name Code is required (5 uppercase alphanumeric characters).")
    if len(alnum) == 5:
        return alnum
    if len(alnum) > 5:
        return alnum[:5]
    # Zero-pad after brand prefix when recognized (TH, J, K, T), otherwise left-pad with 0
    for pfx in ("TH", "J", "K", "T"):
        if alnum.startswith(pfx) and len(alnum) > len(pfx):
            tail = alnum[len(pfx) :]
            pad = 5 - len(pfx) - len(tail)
            return f"{pfx}{'0' * pad}{tail}"
    return alnum.rjust(5, "0")


def detect_eq_brand_hint(name_code: str) -> str | None:
    nc = (name_code or "").upper()
    if nc.startswith("TH"):
        return EQ_PART_BRAND_PREFIXES["TH"]
    if nc.startswith("J"):
        return EQ_PART_BRAND_PREFIXES["J"]
    if nc.startswith("K"):
        return EQ_PART_BRAND_PREFIXES["K"]
    if nc.startswith("T"):
        return EQ_PART_BRAND_PREFIXES["T"]
    return None


def format_eq_part_code(sub_code: str, name_code: str, run_no: int | str) -> str:
    sub = validate_eq_sub_code(sub_code)
    nc = normalize_eq_name_code(name_code)
    run_int = int(run_no)
    if run_int < 1 or run_int > 99:
        raise SequenceExhaustedError(f"Running number must be 01..99 (got {run_int}) for EQ{sub}-{nc}.")
    code = f"EQ{sub}-{nc}{run_int:02d}"
    if not EQ_PART_CODE_REGEX.fullmatch(code):
        raise InvalidJnpCodeError(f"Generated code '{code}' failed 12-char EQXX-YYYYY## validation.")
    return code


def parse_eq_part_code(code: str) -> ParsedJnpCode:
    """Decode a 12-char hyphenated Machine & Equipment Part Number (`EQXX-YYYYY##`)."""
    c = (code or "").strip().upper()
    if not EQ_PART_CODE_REGEX.fullmatch(c):
        raise InvalidJnpCodeError(f"'{code}' is not a valid 12-char EQXX-YYYYY## code.")
    mt, sub, nc, rn = c[:2], c[2:4], c[5:10], c[10:12]
    is_official = sub in EQ_PART_SUB_MAP
    notes: list[str] = []
    if sub == "TH":
        notes.append("Sub-Code 'TH' (pos 3–4) means TOOTH (not Tata Hitachi).")
    brand_hint = detect_eq_brand_hint(nc)
    if nc.startswith("TH"):
        notes.append("Prefix 'TH' (pos 6–7) indicates brand TATA HITACHI.")
    elif brand_hint:
        notes.append(f"Brand prefix indicates {brand_hint}.")
    if not is_official:
        notes.append(f"Sub-Code '{sub}' is not in the 16 approved EQ-12 sub-categories.")
    return ParsedJnpCode(
        code=c,
        master_code=mt,
        group_code=sub,
        type_code=nc[:2],
        spec_code=nc,
        run_no=rn,
        is_official_manual=is_official,
        master_name="EQUIPMENT PARTS (EQ-12)",
        group_name=EQ_PART_SUB_MAP.get(sub, "UNKNOWN EQ SUB-CODE"),
        note=" ".join(notes),
    )


def _compute_next_eq_run_in_tx(conn: sqlite3.Connection, sub: str, nc: str) -> int:
    row = conn.execute(
        "SELECT next_run FROM eq_part_sequences WHERE sub_code=? AND name_code=?",
        (sub, nc),
    ).fetchone()
    seq_next = int(row[0]) if row else 1
    prefix = f"EQ{sub}-{nc}"
    used_rows = conn.execute(
        "SELECT part_no, oem_part_no FROM items WHERE part_no LIKE ? OR oem_part_no LIKE ?",
        (f"{prefix}%", f"{prefix}%"),
    ).fetchall()
    max_existing = 0
    for p1, p2 in used_rows:
        for val in (p1, p2):
            if val and len(val) == 12 and val.startswith(prefix) and val[10:12].isdigit():
                max_existing = max(max_existing, int(val[10:12]))
    candidate = max(seq_next, max_existing + 1, 1)
    if candidate > 99:
        raise SequenceExhaustedError(f"Sequence exhausted (99/99) for EQ part path {prefix}.")
    return candidate


def preview_next_eq_code(conn: sqlite3.Connection, sub_code: str, name_code: str) -> dict:
    """Strictly READ-ONLY preview of the next 12-char EQXX-YYYYY## code."""
    sub = validate_eq_sub_code(sub_code)
    nc = normalize_eq_name_code(name_code)
    next_run = _compute_next_eq_run_in_tx(conn, sub, nc)
    code = format_eq_part_code(sub, nc, next_run)
    notes: list[str] = []
    if sub == "TH":
        notes.append("Sub-Code TH (pos 3–4) = TOOTH")
    brand_hint = detect_eq_brand_hint(nc)
    if brand_hint:
        notes.append(f"Brand hint: {brand_hint}")
    return {
        "code": code,
        "numbering_scheme": "EQ_12",
        "master_code": "EQ",
        "group_code": sub,
        "type_code": nc[:2],
        "spec_code": nc,
        "run_no": f"{next_run:02d}",
        "master_name": "EQUIPMENT PARTS (EQ-12)",
        "group_name": EQ_PART_SUB_MAP[sub],
        "brand_hint": brand_hint,
        "note": " · ".join(notes),
        "is_new_type": False,
        "type_name": None,
        "valid": True,
    }


def allocate_next_eq_code(
    conn: sqlite3.Connection, sub_code: str, name_code: str
) -> tuple[str, str, str, str, str, str]:
    """Atomically allocate the next official 12-char EQXX-YYYYY## code inside write_tx()."""
    sub = validate_eq_sub_code(sub_code)
    nc = normalize_eq_name_code(name_code)
    next_run = _compute_next_eq_run_in_tx(conn, sub, nc)
    code = format_eq_part_code(sub, nc, next_run)
    conn.execute(
        """INSERT INTO eq_part_sequences(sub_code, name_code, next_run)
           VALUES (?, ?, ?)
           ON CONFLICT(sub_code, name_code)
           DO UPDATE SET next_run = excluded.next_run""",
        (sub, nc, next_run + 1),
    )
    return (code, "EQ", sub, nc[:2], nc, f"{next_run:02d}")


def resync_eq_sequences(conn: sqlite3.Connection) -> int:
    """Recompute eq_part_sequences from all active OFFICIAL_EQ_12 codes in items."""
    rows = conn.execute(
        "SELECT part_no FROM items WHERE part_no IS NOT NULL AND length(part_no) = 12 AND deleted_at IS NULL"
    ).fetchall()
    max_map: dict[tuple[str, str], int] = {}
    for (pno,) in rows:
        if pno and EQ_PART_CODE_REGEX.fullmatch(pno):
            key = (pno[2:4], pno[5:10])
            run = int(pno[10:12])
            max_map[key] = max(max_map.get(key, 0), run)
    for (sub, nc), max_run in max_map.items():
        conn.execute(
            """INSERT INTO eq_part_sequences(sub_code, name_code, next_run)
               VALUES (?, ?, ?)
               ON CONFLICT(sub_code, name_code)
               DO UPDATE SET next_run = MAX(eq_part_sequences.next_run, excluded.next_run)""",
            (sub, nc, max(1, max_run + 1)),
        )
    return len(max_map)


def classify_raw_part_no(raw_part_no: str, raw_short_name: str = "") -> tuple[str, str | None, str | None, str | None, bool]:
    """Classify an ERP row's part number & short name into orthogonal fields.

    Returns:
      (part_no_status, official_part_no, legacy_part_no, oem_part_no, swapped_short_flag)
    """
    part = (raw_part_no or "").strip().upper()
    short = (raw_short_name or "").strip().upper()

    is_part_eq12 = bool(EQ_PART_CODE_REGEX.fullmatch(part))
    is_short_eq12 = bool(EQ_PART_CODE_REGEX.fullmatch(short))
    is_part_std11 = bool(JNP_CODE_REGEX.fullmatch(part))
    is_short_std11 = bool(JNP_CODE_REGEX.fullmatch(short))

    # Check swapped Short Name <-> Item Part No. (supports both 11-char and 12-char EQ codes)
    swapped = bool((is_short_std11 or is_short_eq12) and not (is_part_std11 or is_part_eq12))
    if swapped:
        if not part:
            return ("UNASSIGNED", None, None, None, True)
        if OEM_PUNCT_REGEX.search(part) or part.isdigit():
            return ("OEM_ONLY", None, None, part, True)
        return ("LEGACY_NONSTD", None, part, None, True)

    if not part:
        return ("UNASSIGNED", None, None, None, False)

    # Check 12-char Equipment Part scheme BEFORE OEM_PUNCT_REGEX (hyphenated!)
    if is_part_eq12:
        sub = part[2:4]
        if sub in EQ_PART_SUB_MAP:
            return ("OFFICIAL_EQ_12", part, None, None, False)
        return ("LEGACY_NONSTD", None, part, None, False)

    if is_part_std11:
        parsed = parse_jnp_code(part)
        if parsed.is_official_manual:
            return ("OFFICIAL_11", part, None, None, False)
        return ("NONMANUAL_11", None, part, None, False)

    if OEM_PUNCT_REGEX.search(part) or part.isdigit():
        return ("OEM_ONLY", None, None, part, False)

    return ("LEGACY_NONSTD", None, part, None, False)


def _compute_next_run_in_tx(conn: sqlite3.Connection, mt: str, gr: str, tp: str, sp: str) -> int:
    row = conn.execute(
        """SELECT next_run FROM part_number_sequences
           WHERE master_code=? AND group_code=? AND type_code=? AND spec_code=?""",
        (mt, gr, tp, sp),
    ).fetchone()
    seq_next = int(row[0]) if row else 1

    # Also check actual items table (part_no & legacy_part_no) to guarantee zero collisions
    prefix = f"{mt}{gr}{tp}{sp}"
    used_rows = conn.execute(
        """SELECT part_no, legacy_part_no FROM items
           WHERE (master_code=? AND group_code=? AND type_code=? AND spec_code=?)
              OR part_no LIKE ? OR legacy_part_no LIKE ?""",
        (mt, gr, tp, sp, f"{prefix}%", f"{prefix}%"),
    ).fetchall()
    max_existing = 0
    for p1, p2 in used_rows:
        for val in (p1, p2):
            if val and len(val) == 11 and val.startswith(prefix) and val[9:11].isdigit():
                max_existing = max(max_existing, int(val[9:11]))

    candidate = max(seq_next, max_existing + 1, 1)
    if candidate > 99:
        raise SequenceExhaustedError(
            f"Sequence exhausted (99/99) for path {prefix}. Differentiate TYPE or SPEC code."
        )
    return candidate


def preview_next_code(
    conn: sqlite3.Connection,
    master_code: str,
    group_code: str,
    type_code: str,
    spec_code: str,
) -> dict:
    """Strictly READ-ONLY preview of the next 11-char code (never increments sequences)."""
    mt = (master_code or "").upper().strip()
    gr = (group_code or "").upper().strip()
    tp = normalize_type_code(type_code)
    sp = normalize_spec_code(spec_code)
    validate_master_group(mt, gr)

    next_run = _compute_next_run_in_tx(conn, mt, gr, tp, sp)
    code = format_jnp_code(mt, gr, tp, sp, next_run, strict_manual=True)
    existing_type = conn.execute(
        """SELECT type_name FROM type_codes
           WHERE master_code=? AND group_code=? AND type_code=?""",
        (mt, gr, tp),
    ).fetchone()
    return {
        "code": code,
        "master_code": mt,
        "group_code": gr,
        "type_code": tp,
        "spec_code": sp,
        "run_no": f"{next_run:02d}",
        "master_name": OFFICIAL_MASTER_MAP[mt][0],
        "group_name": OFFICIAL_PAIR_MAP[(mt, gr)],
        "is_new_type": existing_type is None,
        "type_name": existing_type[0] if existing_type else None,
        "valid": True,
    }


def allocate_next_code(
    conn: sqlite3.Connection,
    master_code: str,
    group_code: str,
    type_code: str,
    spec_code: str,
) -> tuple[str, str, str, str, str, str]:
    """Atomically allocate the next official 11-char code.

    MUST be called inside an open `BEGIN IMMEDIATE` transaction (or acquires one).
    Returns: (code, mt, gr, tp, sp, run_no_str)
    """
    mt = (master_code or "").upper().strip()
    gr = (group_code or "").upper().strip()
    tp = normalize_type_code(type_code)
    sp = normalize_spec_code(spec_code)
    validate_master_group(mt, gr)

    next_run = _compute_next_run_in_tx(conn, mt, gr, tp, sp)
    code = format_jnp_code(mt, gr, tp, sp, next_run, strict_manual=True)
    conn.execute(
        """INSERT INTO part_number_sequences (master_code, group_code, type_code, spec_code, next_run)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(master_code, group_code, type_code, spec_code)
           DO UPDATE SET next_run = excluded.next_run""",
        (mt, gr, tp, sp, next_run + 1),
    )
    return (code, mt, gr, tp, sp, f"{next_run:02d}")


def resync_sequences(conn: sqlite3.Connection) -> int:
    """Recompute part_number_sequences from all active OFFICIAL_11 codes in items."""
    rows = conn.execute(
        """SELECT part_no FROM items
           WHERE part_no IS NOT NULL AND length(part_no) = 11"""
    ).fetchall()
    max_map: dict[tuple[str, str, str, str], int] = {}
    for (pno,) in rows:
        if pno and JNP_CODE_REGEX.fullmatch(pno):
            key = (pno[:2], pno[2:4], pno[4:6], pno[6:9])
            run = int(pno[9:11])
            max_map[key] = max(max_map.get(key, 0), run)
    for (mt, gr, tp, sp), max_run in max_map.items():
        next_val = max(1, max_run + 1)
        conn.execute(
            """INSERT INTO part_number_sequences (master_code, group_code, type_code, spec_code, next_run)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(master_code, group_code, type_code, spec_code)
               DO UPDATE SET next_run = MAX(part_number_sequences.next_run, excluded.next_run)""",
            (mt, gr, tp, sp, next_val),
        )
    return len(max_map)
