import bg_words as g
from currency import resolve_currency
from rules import load_rules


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


@pytest.mark.parametrize("n,gender,expected", [
    (0, "n", "нула"),
    (180, "n", "сто и осемдесет"),
    (360, "n", "триста и шестдесет"),
    (540, "n", "петстотин и четиридесет"),
    (1000, "n", "хиляда"),
    (1005, "n", "хиляда и пет"),
    (1078, "n", "хиляда седемдесет и осем"),
    (1100, "n", "хиляда и сто"),
    (1105, "n", "хиляда сто и пет"),
    (1250, "n", "хиляда двеста и петдесет"),
    (1989, "n", "хиляда деветстотин осемдесет и девет"),
    (2000, "n", "две хиляди"),
    (3001, "n", "три хиляди и едно"),
    (3200, "n", "три хиляди и двеста"),
    (3213, "n", "три хиляди двеста и тринадесет"),
    (21000, "n", "двадесет и една хиляди"),
    (40833, "m", "четиридесет хиляди осемстотин тридесет и три"),
    (1000000, "n", "един милион"),
    (1000005, "n", "един милион и пет"),
    (2000000, "n", "два милиона"),
    (1078000, "n", "един милион седемдесет и осем хиляди"),
    (1000000000, "n", "един милиард"),
    (2000000000, "n", "два милиарда"),
    (21000000, "n", "двадесет и един милион"),
    (21000000000, "n", "двадесет и един милиард"),
])
def test_int_to_words(n, gender, expected):
    assert g._int_to_words_bg(n, gender) == expected


def test_int_to_words_rejects_out_of_range():
    with pytest.raises(ValueError):
        g._int_to_words_bg(10 ** 12, "n")
    with pytest.raises(ValueError):
        g._int_to_words_bg(-1, "n")


def _cur(code):
    return resolve_currency({"invoice": {"currency": {"code": code}}}, load_rules())


@pytest.mark.parametrize("amount,code,expected", [
    ("1.00",   "GBP", "един паунд и 00 пенса"),
    ("2.00",   "GBP", "два паунда и 00 пенса"),
    ("11.00",  "GBP", "единадесет паунда и 00 пенса"),
    ("21.00",  "GBP", "двадесет и един паунд и 00 пенса"),
    ("0.01",   "GBP", "нула паунда и 01 пенс"),
    ("0.21",   "GBP", "нула паунда и 21 пенс"),
    ("40833.33", "GBP", "четиридесет хиляди осемстотин тридесет и три паунда и 33 пенса"),
    ("21.00",  "EUR", "двадесет и едно Евро и 00 ст"),
    ("2.00",   "EUR", "две Евро и 00 ст"),
    ("21000.00", "EUR", "двадесет и една хиляди Евро и 00 ст"),
    ("1078.00",  "EUR", "хиляда седемдесет и осем Евро и 00 ст"),
    ("3001.23",  "EUR", "три хиляди и едно Евро и 23 ст"),
    ("1000000.00", "EUR", "един милион Евро и 00 ст"),
    ("2.00",   "USD", "два долара и 00 цента"),
    ("1.00",   "USD", "един долар и 00 цента"),
])
def test_amount_in_words(amount, code, expected):
    assert g.amount_in_words_bg(amount, _cur(code)) == expected


def test_unlisted_currency_omits_the_noun():
    assert g.amount_in_words_bg("40833.33", _cur("CHF")) == \
        "четиридесет хиляди осемстотин тридесет и три CHF и 33"


def test_defaults_to_eur_when_no_currency_passed():
    assert g.amount_in_words_bg("2.00") == "две Евро и 00 ст"


def test_rounds_half_up_to_two_decimals():
    assert g.amount_in_words_bg("12.345") == "дванадесет Евро и 35 ст"


PRODUCTION_AMOUNTS = {
    "15.60": "петнадесет Евро и 60 ст",
    "40.00": "четиридесет Евро и 00 ст",
    "90.00": "деветдесет Евро и 00 ст",
    "180.00": "сто и осемдесет Евро и 00 ст",
    "192.00": "сто деветдесет и две Евро и 00 ст",
    "360.00": "триста и шестдесет Евро и 00 ст",
    "400.55": "четиристотин Евро и 55 ст",
    "540.00": "петстотин и четиридесет Евро и 00 ст",
    "1078.00": "хиляда седемдесет и осем Евро и 00 ст",
    "1242.34": "хиляда двеста четиридесет и две Евро и 34 ст",
    "1770.78": "хиляда седемстотин и седемдесет Евро и 78 ст",
    "2083.59": "две хиляди осемдесет и три Евро и 59 ст",
    "2254.90": "две хиляди двеста петдесет и четири Евро и 90 ст",
    "2304.01": "две хиляди триста и четири Евро и 01 ст",
    "2963.50": "две хиляди деветстотин шестдесет и три Евро и 50 ст",
    "3001.23": "три хиляди и едно Евро и 23 ст",
    "3200.02": "три хиляди и двеста Евро и 02 ст",
    "3213.35": "три хиляди двеста и тринадесет Евро и 35 ст",
    "4061.86": "четири хиляди шестдесет и едно Евро и 86 ст",
    "18298.00": "осемнадесет хиляди двеста деветдесет и осем Евро и 00 ст",
    "19283.00": "деветнадесет хиляди двеста осемдесет и три Евро и 00 ст",
    "19908.00": "деветнадесет хиляди деветстотин и осем Евро и 00 ст",
    "20183.00": "двадесет хиляди сто осемдесет и три Евро и 00 ст",
}


@pytest.mark.parametrize("amount,expected", sorted(PRODUCTION_AMOUNTS.items()))
def test_every_production_amount_is_pinned(amount, expected):
    assert g.amount_in_words_bg(amount) == expected


@pytest.mark.parametrize("n,expected", [
    # A bare scale word in final position is a single component and takes 'и'.
    (1001000, "един милион и хиляда"),
    (2001000, "два милиона и хиляда"),
    (1000001000, "един милиард и хиляда"),
    (1001000000, "един милиард и един милион"),
    (1020000, "един милион и двадесет хиляди"),
    # ...but a compound final group already carries its own 'и'.
    (1078000, "един милион седемдесет и осем хиляди"),
    (1120000, "един милион сто и двадесет хиляди"),
])
def test_conjunction_before_a_bare_scale_word(n, expected):
    assert g._int_to_words_bg(n, "n") == expected


def test_negative_amounts_render_with_minus_instead_of_crashing():
    assert g.amount_in_words_bg("-100.50") == "минус сто Евро и 50 ст"
    assert g.amount_in_words_bg("-1.00", _cur("GBP")) == "минус един паунд и 00 пенса"


@pytest.mark.parametrize("code", [" EUR ", "eur", "  gbp"])
def test_currency_code_is_normalised(code):
    c = resolve_currency({"invoice": {"currency": {"code": code}}}, load_rules())
    assert c["code"] == code.strip().upper()
    assert c["symbol"] in ("€", "£")
