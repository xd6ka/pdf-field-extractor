"""Repair the text layer before anything reads it.

Two degradations do not destroy information, they destroy *contiguity*, and both
are recoverable from the character stream alone:

* ``spaced`` — every glyph separated by a space. The page still prints
  "Subtotal £1,008.74"; the extractor receives "S u b t o t a l £ 1 , 0 0 8 . 7 4".
  Joining the glyphs back is a deterministic inverse of the degradation.
* ``wrapped`` — an amount split before its last two digits, continuation on the
  next line ("£4,062." then "56"). Gluing the continuation back is the same
  inverse for a line break.

Nothing here guesses a value. Each function undoes a transformation that the
generator applied, and a clean page passes through untouched — that is what the
identity tests pin. A page with no text layer at all (``no_text``) gains nothing
from this module: it needs OCR, which is out of scope, and the honest answer
stays ``null``.
"""
import re

# In a letter-spaced line the separator between printed characters is one space
# and a printed space becomes three (" ".join("a b") == "a   b").
_SPACE_RUN = re.compile(r" +")

# Junctions the PDF generator lost when it drew label and value as two strings:
# a word ends and a value begins. Only these two shapes are re-split, and only
# inside a line already known to be letter-spaced, so an all-caps code such as
# "INV-2025-8402" is never broken apart.
_JOIN_LOWER_UPPER = re.compile(r"(?<=[a-z])(?=[A-Z])")
_JOIN_LOWER_VALUE = re.compile(r"(?<=[a-z])(?=[0-9£$€])")
_JOIN_ABBREV = re.compile(r"\.(?=[A-Z]{2,})")

# A money value printed across a line break: "…415." followed by "61". The
# continuation is matched with its spaces removed, because a page that is both
# letter-spaced and wrapped prints it as "6 1".
_SPLIT_MONEY = re.compile(r"\d[.,]$")
_TWO_DIGITS = re.compile(r"\d{2}")


def _is_letter_spaced(line: str) -> bool:
    """True when the line is mostly single characters separated by single spaces."""
    tokens = line.split()
    if len(tokens) < 6:
        return False
    singles = sum(1 for token in tokens if len(token) == 1)
    return singles / len(tokens) >= 0.8


def unspace(line: str) -> str:
    """Join a letter-spaced line back into words. Clean lines are returned as-is."""
    if not _is_letter_spaced(line):
        return line
    out, run = [], 0
    for char in line:
        if char == " ":
            run += 1
            continue
        if run >= 2:
            out.append(" ")
        run = 0
        out.append(char)
    joined = "".join(out).strip()
    joined = _JOIN_LOWER_UPPER.sub(" ", joined)
    joined = _JOIN_LOWER_VALUE.sub(" ", joined)
    joined = _JOIN_ABBREV.sub(". ", joined)
    return _SPACE_RUN.sub(" ", joined).strip()


def stitch(lines: list[str]) -> list[str]:
    """Rejoin an amount that was split before its last two digits."""
    out: list[str] = []
    for line in lines:
        digits = line.replace(" ", "")
        if out and _SPLIT_MONEY.search(out[-1]) and _TWO_DIGITS.fullmatch(digits):
            out[-1] = out[-1] + digits
        else:
            out.append(line)
    return out


def reflow(lines: list[str]) -> list[str]:
    """The text layer as it would read on a page that printed nothing broken."""
    return stitch([unspace(line) for line in lines])
