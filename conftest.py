import os
import sys

# Tests import generate_invoice directly; make it importable no matter which
# directory pytest is invoked from.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
