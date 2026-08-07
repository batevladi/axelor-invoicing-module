import subprocess
import sys


def test_bg_words_is_standalone():
    # The numeral engine must not drag in requests/weasyprint or the renderer.
    out = subprocess.run(
        [sys.executable, "-c",
         "import bg_words, sys;"
         "print(bg_words.amount_in_words_bg('180.00'));"
         "assert 'generate_invoice' not in sys.modules;"
         "assert 'weasyprint' not in sys.modules"],
        capture_output=True, text=True,
    )
    assert out.returncode == 0, out.stderr
    assert "сто и осемдесет" in out.stdout


def test_generate_invoice_stays_under_1000_lines():
    with open("generate_invoice.py") as f:
        assert len(f.readlines()) < 1000
