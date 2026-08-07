"""Bulgarian number-to-words for invoice amounts.

Self-contained: no Axelor, no rendering, no I/O. The only external input is a
currency dict as produced by currency.resolve_currency().
"""

from decimal import Decimal, ROUND_HALF_UP

from currency import default_currency

# --- Bulgarian number-to-words ---
# Only 1 and 2 inflect for gender; 3-9 are invariant. Gender is applied per
# scale group: милиард/милион are masculine, хиляда is feminine, and the final
# group takes the currency's own gender.
_UNITS = {
    "m": ["", "един", "два", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
    "f": ["", "една", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
    "n": ["", "едно", "две", "три", "четири", "пет", "шест", "седем", "осем", "девет"],
}
_TEENS = ["десет", "единадесет", "дванадесет", "тринадесет", "четиринадесет",
          "петнадесет", "шестнадесет", "седемнадесет", "осемнадесет", "деветнадесет"]
_TENS = ["", "десет", "двадесет", "тридесет", "четиридесет", "петдесет",
         "шестдесет", "седемдесет", "осемдесет", "деветдесет"]
_HUNDREDS = ["", "сто", "двеста", "триста", "четиристотин", "петстотин",
             "шестстотин", "седемстотин", "осемстотин", "деветстотин"]


def _atoms(n, gender):
    """Atomic Bulgarian words for 0 <= n < 1000, in reading order."""
    out = []
    h, r = divmod(n, 100)
    if h:
        out.append(_HUNDREDS[h])
    if r >= 20:
        out.append(_TENS[r // 10])
        if r % 10:
            out.append(_UNITS[gender][r % 10])
    elif r >= 10:
        out.append(_TEENS[r - 10])
    elif r:
        out.append(_UNITS[gender][r])
    return out


def _join_atoms(atoms):
    """Join atoms with exactly one 'и' before the last."""
    if len(atoms) < 2:
        return "".join(atoms)
    return " ".join(atoms[:-1]) + " и " + atoms[-1]


# (divisor, gender of the count, singular scale word, plural scale word)
_SCALES = [
    (10 ** 9, "m", "милиард", "милиарда"),
    (10 ** 6, "m", "милион", "милиона"),
    (10 ** 3, "f", "хиляда", "хиляди"),
]


def _is_singular(n):
    """Bulgarian: a count ending in 1 but not 11 takes the singular noun."""
    return n % 10 == 1 and n % 100 != 11


def _int_to_words_bg(n, gender):
    """Bulgarian words for a non-negative integer below 10**12."""
    if n < 0:
        raise ValueError(f"cannot render a negative amount in words: {n}")
    if n >= 10 ** 12:
        raise ValueError(f"amount too large to render in words: {n}")
    if n == 0:
        return "нула"

    # Each entry is (rendered text, number of atoms in its numeral). The atom
    # count decides whether the final part needs a connecting 'и': a compound
    # part such as "седемдесет и осем хиляди" already carries one.
    parts = []
    remaining = n
    for divisor, scale_gender, one, many in _SCALES:
        count, remaining = divmod(remaining, divisor)
        if not count:
            continue
        if divisor == 10 ** 3 and count == 1:
            parts.append((one, 1))  # "хиляда", never "една хиляда"
        elif count == 1:
            parts.append((f"{_UNITS[scale_gender][1]} {one}", 1))  # "един милион"
        else:
            # милион/милиард follow the same singular rule as the currency noun
            # ("двадесет и един милион"); хиляда keeps the plural
            # ("двадесет и една хиляди").
            noun = one if (divisor != 10 ** 3 and _is_singular(count)) else many
            atoms = _atoms(count, scale_gender)
            parts.append((f"{_join_atoms(atoms)} {noun}", len(atoms)))

    if remaining:
        final = _atoms(remaining, gender)
        parts.append((_join_atoms(final), len(final)))

    # Exactly one 'и' before the last component, when that component is a
    # single atom — "три хиляди и едно", "един милион и хиляда".
    text, atom_count = parts[-1]
    if len(parts) > 1 and atom_count == 1:
        parts[-1] = ("и " + text, atom_count)

    return " ".join(text for text, _ in parts)


def amount_in_words_bg(amount, currency=None):
    """Render an amount as Bulgarian words in the given currency."""
    if currency is None:
        currency = default_currency()

    amt = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # Credit notes can carry a negative total; render the magnitude with a
    # "минус" prefix rather than letting _int_to_words_bg raise.
    sign = "минус " if amt < 0 else ""
    amt = abs(amt)
    integer_part = int(amt)
    cents = int((amt - integer_part) * 100)

    words = sign + _int_to_words_bg(integer_part, currency["gender"])
    major = currency["major_one"] if _is_singular(integer_part) else currency["major_many"]
    minor = currency["minor_one"] if _is_singular(cents) else currency["minor_many"]

    tail = f"{cents:02d}" + (f" {minor}" if minor else "")
    return f"{words} {major} и {tail}"
