"""Paths and loader for invoice_rules.json.

Owns the on-disk locations so the currency and rendering layers can read rules
without depending on each other.
"""

import json
import os

# realpath, not abspath: the script is invoked through a symlink, and abspath
# would resolve SCRIPT_DIR to the symlink's directory instead of the real one.
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
RULES_FILE = os.path.join(SCRIPT_DIR, "invoice_rules.json")
STAMP_FILE = os.path.join(SCRIPT_DIR, "assets", "stamp_signature.png")


def load_rules():
    with open(RULES_FILE) as f:
        return json.load(f)
