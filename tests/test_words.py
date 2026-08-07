import generate_invoice as g


def test_module_imports_and_exposes_words_function():
    assert callable(g.amount_in_words_bg)


import pytest


@pytest.mark.parametrize("n,gender,expected", [
    (833, "m", ["осемстотин", "тридесет", "три"]),
    (250, "m", ["двеста", "петдесет"]),
    (115, "m", ["сто", "петнадесет"]),
    (100, "m", ["сто"]),
    (0,   "m", []),
    (1,   "m", ["един"]),
    (1,   "f", ["една"]),
    (1,   "n", ["едно"]),
    (2,   "m", ["два"]),
    (2,   "f", ["две"]),
    (2,   "n", ["две"]),
    (21,  "f", ["двадесет", "една"]),
    (3,   "m", ["три"]),
    (3,   "n", ["три"]),
])
def test_atoms(n, gender, expected):
    assert g._atoms(n, gender) == expected


@pytest.mark.parametrize("atoms,expected", [
    (["осемстотин", "тридесет", "три"], "осемстотин тридесет и три"),
    (["двеста", "петдесет"], "двеста и петдесет"),
    (["сто"], "сто"),
    ([], ""),
])
def test_join_atoms(atoms, expected):
    assert g._join_atoms(atoms) == expected
