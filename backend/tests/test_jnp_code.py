from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db import connect_db, init_db, write_tx
from app.models.jnp_code import (
    InvalidJnpCodeError,
    SequenceExhaustedError,
    allocate_next_code,
    format_jnp_code,
    normalize_spec_code,
    parse_jnp_code,
    preview_next_code,
)


OFFICIAL_EXAMPLES = [
    ("MT", "CM", "OP", "053", 1, "MTCMOP05301"),
    ("MT", "CM", "PP", "000", 1, "MTCMPP00001"),
    ("MT", "ST", "TM", "016", 1, "MTSTTM01601"),
    ("MT", "PI", "GI", "000", 1, "MTPIGI00001"),
    ("EQ", "EX", "KO", "210", 1, "EQEXKO21001"),
    ("EQ", "BL", "JC", "3DX", 1, "EQBLJC3DX01"),
]


@pytest.mark.parametrize("mt,gr,tp,sp,rn,expected", OFFICIAL_EXAMPLES)
def test_manual_section9_examples(mt, gr, tp, sp, rn, expected):
    code = format_jnp_code(mt, gr, tp, sp, rn)
    assert code == expected
    parsed = parse_jnp_code(code)
    assert parsed.is_official_manual is True
    assert (parsed.master_code, parsed.group_code, parsed.type_code, parsed.spec_code, parsed.run_no) == (
        mt, gr, tp, sp, f"{rn:02d}"
    )


def test_spec_code_jnp_conventions():
    assert normalize_spec_code("53 Grade") == "053"
    assert normalize_spec_code("16 MM") == "016"
    assert normalize_spec_code("1200 MM") == "120"
    assert normalize_spec_code("1500 MM") == "150"
    assert normalize_spec_code('1/2"') == "015"
    assert normalize_spec_code("1.5 HP") == "015"
    assert normalize_spec_code("3DX") == "3DX"
    assert normalize_spec_code("PC210") == "210"
    assert normalize_spec_code("") == "000"
    assert normalize_spec_code(None) == "000"


def test_rejects_ch_and_nonmanual_group():
    with pytest.raises(InvalidJnpCodeError):
        format_jnp_code("CH", "AD", "GN", "000", 1)
    with pytest.raises(InvalidJnpCodeError):
        format_jnp_code("MT", "HW", "NB", "000", 1)  # Legacy typo MTHW instead of MEHW
    with pytest.raises(InvalidJnpCodeError):
        format_jnp_code("EQ", "BP", "WP", "000", 1)  # Unapproved EQBP prefix

    # Newly approved live General directory prefixes & aliases validate cleanly
    assert format_jnp_code("MT", "PC", "CS", "000", 1) == "MTPCCS00001"
    assert format_jnp_code("FU", "LF", "DI", "000", 1) == "FULFDI00001"
    assert format_jnp_code("FC", "LF", "DI", "000", 1) == "FCLFDI00001"
    assert format_jnp_code("MT", "BM", "VG", "030", 1) == "MTBMVG03001"
    assert format_jnp_code("EQ", "HV", "SI", "283", 1) == "EQHVSI28301"

    # Decoding unapproved legacy prefix returns suggestion instead of throwing
    dec = parse_jnp_code("MTHWNB00001")
    assert dec.is_official_manual is False
    assert (dec.suggested_master, dec.suggested_group) == ("ME", "HW")


def test_preview_readonly_and_20_thread_concurrency(tmp_path):
    conn = connect_db(tmp_path / "t.db")
    init_db(conn)

    # Previewing 3 times never burns sequence 01
    for _ in range(3):
        p = preview_next_code(conn, "MT", "CM", "OP", "053")
        assert p["code"] == "MTCMOP05301"

    def worker(_):
        with write_tx(conn):
            code, *_ = allocate_next_code(conn, "MT", "CM", "OP", "053")
            return code

    with ThreadPoolExecutor(max_workers=10) as ex:
        codes = list(ex.map(worker, range(20)))

    assert len(set(codes)) == 20
    assert sorted(codes) == [f"MTCMOP053{i:02d}" for i in range(1, 21)]
    conn.close()


def test_sequence_exhausted_at_99(tmp_path):
    conn = connect_db(tmp_path / "cap.db")
    init_db(conn)
    with write_tx(conn):
        conn.execute(
            "INSERT INTO part_number_sequences(master_code, group_code, type_code, spec_code, next_run) VALUES ('MT','CM','OP','053',99)"
        )
        code99, *_ = allocate_next_code(conn, "MT", "CM", "OP", "053")
        assert code99 == "MTCMOP05399"
        with pytest.raises(SequenceExhaustedError):
            allocate_next_code(conn, "MT", "CM", "OP", "053")
    conn.close()
