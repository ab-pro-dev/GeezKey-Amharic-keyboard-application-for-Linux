"""Unit tests for the Ethiopic syllable family chart module."""

import pytest

from geezkey.core.ethiopic_chart import EthiopicFamily, families, search_families


def test_families_returns_37_families():
    fams = families()
    assert len(fams) == 37
    # Verify each element is an EthiopicFamily
    for f in fams:
        assert isinstance(f, EthiopicFamily)
        assert isinstance(f.base_code_point, int)
        assert isinstance(f.latin_name, str)
        assert len(f.forms) == 7
        assert all(len(c) == 1 for c in f.forms)
        if f.eighth_form is not None:
            assert len(f.eighth_form) == 1


def test_families_stable_order():
    fams1 = families()
    fams2 = families()
    assert [f.base_code_point for f in fams1] == [f.base_code_point for f in fams2]
    # Code points must be in ascending order
    cps = [f.base_code_point for f in fams1]
    assert cps == sorted(cps)


def test_search_families_exact_and_prefix():
    # "sh" finds ሸ (SHA)
    res_sh = search_families("sh")
    assert len(res_sh) >= 1
    assert res_sh[0].forms[0] == "ሸ"

    # "ts" finds ጸ and ፀ
    res_ts = search_families("ts")
    first_chars = [f.forms[0] for f in res_ts]
    assert "ጸ" in first_chars
    assert "ፀ" in first_chars

    # "h" finds all h-names (ሀ, ሐ)
    res_h = search_families("h")
    assert len(res_h) == 2
    h_chars = [f.forms[0] for f in res_h]
    assert "ሀ" in h_chars
    assert "ሐ" in h_chars


def test_search_families_case_insensitive():
    res_upper = search_families("SH")
    res_lower = search_families("sh")
    assert res_upper == res_lower


def test_search_families_empty_and_unknown():
    # Empty query returns all
    assert len(search_families("")) == 37
    assert len(search_families("   ")) == 37

    # Unknown query returns empty list
    assert search_families("xyz123") == []


def test_other_ethiopic_characters():
    from geezkey.core.ethiopic_chart import extra_characters
    assert extra_characters("፩") == {"Numerals": ["፩"]}
    assert "።" in extra_characters("punctuation")["Punctuation"]
    assert "ቈ" in extra_characters()["More letters and marks"]
    assert extra_characters("Extended")["Extended A"]
