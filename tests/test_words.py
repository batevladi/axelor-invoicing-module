import generate_invoice as g


def test_module_imports_and_exposes_words_function():
    assert callable(g.amount_in_words_bg)
