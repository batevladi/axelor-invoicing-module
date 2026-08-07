import currency as g
from rules import load_rules

RULES = load_rules()


def test_defaults_to_eur_when_invoice_has_no_currency():
    c = g.resolve_currency({"invoice": {}}, RULES)
    assert c["code"] == "EUR"
    assert c["symbol"] == "€"
    assert c["label_en"] == "Euro"
    assert c["gender"] == "n"
    assert c["major_many"] == "Евро"


def test_reads_gbp_from_the_invoice():
    data = {"invoice": {"currency": {"code": "GBP", "name": "Pound Sterling"}}}
    c = g.resolve_currency(data, RULES)
    assert c["code"] == "GBP"
    assert c["symbol"] == "£"
    assert c["label_en"] == "GBP"
    assert c["gender"] == "m"
    assert (c["major_one"], c["major_many"]) == ("паунд", "паунда")
    assert (c["minor_one"], c["minor_many"]) == ("пенс", "пенса")


def test_symbol_comes_from_rules_when_axelor_omits_it():
    # /fetch returns currency without a symbol key — the rules table must cover it.
    data = {"invoice": {"currency": {"code": "USD"}}}
    assert g.resolve_currency(data, RULES)["symbol"] == "$"


def test_axelor_symbol_wins_when_present():
    data = {"invoice": {"currency": {"code": "GBP", "symbol": "GBP£"}}}
    assert g.resolve_currency(data, RULES)["symbol"] == "GBP£"


def test_unlisted_currency_falls_back_to_the_iso_code():
    c = g.resolve_currency({"invoice": {"currency": {"code": "CHF"}}}, RULES)
    assert c["symbol"] == "CHF"
    assert c["label_en"] == "CHF"
    assert c["major_one"] == "CHF"
    assert c["major_many"] == "CHF"
    assert c["minor_one"] == ""
    assert c["minor_many"] == ""
    assert c["gender"] == "m"


def test_null_currency_relation_is_treated_as_absent():
    assert g.resolve_currency({"invoice": {"currency": None}}, RULES)["code"] == "EUR"
