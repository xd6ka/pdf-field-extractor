"""The reflow repairs: what they recover, and what they must never touch.

The identity tests are the important ones. A repair that fires on a clean page
would silently change the numbers the clean corpus already reports, so the
contract is: every line the page printed intact comes back byte for byte.
"""
import random
from pathlib import Path

from synth.corpus import _layout, build_corpus
from synth.degrade import BASE_VARIANT, build_degraded_corpus, spaced, wrapped
from synth.pdfwrite import write_pdf
from src.extract import _printed_but_missing, find_source
from src.reflow import reflow, stitch, unspace
from src.textio import pdf_lines, read_lines


def test_letter_spaced_labels_become_words_again():
    assert unspace("S u b t o t a l £ 1 , 0 0 8 . 7 4") == "Subtotal £1,008.74"
    assert unspace("S i e r r a   C o m p o n e n t s   L t d") == "Sierra Components Ltd"
    assert unspace("T a x $ 0 . 0 0") == "Tax $0.00"


def test_letter_spaced_line_loses_the_gap_between_label_and_value():
    # The generator drew "Purchase order" and "PO-92559" as two strings, so the
    # junction has to be re-split: a lowercase word followed by an all-caps code.
    assert unspace("P u r c h a s e   o r d e r P O - 9 2 5 5 9") == "Purchase order PO-92559"
    assert unspace("I n v o i c e   n o . I N V - 2 0 2 5 - 8 4 0 2") == "Invoice no. INV-2025-8402"
    assert unspace("C u r r e n c y G B P") == "Currency GBP"


def test_a_clean_line_is_returned_unchanged():
    for line in [
        "Subtotal: €560.53",
        "Invoice no.: INV-2025-1791",
        "Invoice date 18.11.2024",
        "Payment terms: Net 14",
        "Payment within the stated terms. Thank you.",
        "INVOICE",
    ]:
        assert unspace(line) == line


def test_a_short_all_caps_header_is_not_treated_as_letter_spacing():
    assert unspace("N A") == "N A"


def test_a_split_amount_is_stitched_back_together():
    assert stitch(["Subtotal €4,062.", "56", "Tax €284.38"]) == [
        "Subtotal €4,062.56",
        "Tax €284.38",
    ]


def test_stitching_requires_the_exact_continuation_shape():
    # Not two digits, or not after a decimal point: left alone.
    assert stitch(["Total $12.", "Thank you"]) == ["Total $12.", "Thank you"]
    assert stitch(["Total $12.", "345"]) == ["Total $12.", "345"]
    assert stitch(["Note:", "12"]) == ["Note:", "12"]


def test_reflow_recovers_every_field_a_spaced_page_still_prints(tmp_path):
    gold = build_degraded_corpus(tmp_path, per_kind=1)
    doc_id = next(key for key in gold if key.startswith("degr-spaced"))
    lines = read_lines(tmp_path / f"{doc_id}.pdf")
    text = "\n".join(lines)
    assert "S u b t o t a l" not in text
    for field in ("invoice_number", "invoice_date", "vendor", "currency", "subtotal", "tax", "total"):
        assert find_source(gold[doc_id][field], lines) is not None, field
    # The purchase order is printed, so the repair trigger can now see it.
    assert _printed_but_missing("purchase_order", lines) is True


def test_reflow_makes_a_wrapped_amount_contiguous(tmp_path):
    gold = build_degraded_corpus(tmp_path, per_kind=1)
    doc_id = next(key for key in gold if key.startswith("degr-wrapped"))
    raw = pdf_lines(tmp_path / f"{doc_id}.pdf")
    assert raw != read_lines(tmp_path / f"{doc_id}.pdf")
    printed = f"{float(gold[doc_id]['subtotal']):,.2f}"
    assert printed not in "\n".join(raw)
    assert printed in "\n".join(read_lines(tmp_path / f"{doc_id}.pdf"))
    for field in ("subtotal", "tax", "total"):
        assert find_source(gold[doc_id][field], read_lines(tmp_path / f"{doc_id}.pdf")) is not None, field


def test_reflow_is_a_no_op_on_the_clean_corpus(tmp_path):
    gold = build_corpus(tmp_path, per_variant=1)
    for doc_id in gold:
        path = Path(tmp_path) / f"{doc_id}.pdf"
        assert read_lines(path) == pdf_lines(path), doc_id


def test_a_textless_page_gains_nothing_from_reflow(tmp_path):
    build_degraded_corpus(tmp_path, per_kind=1)
    doc_id = next(key for key in build_degraded_corpus(tmp_path, per_kind=1) if key.startswith("degr-no_text"))
    assert read_lines(tmp_path / f"{doc_id}.pdf") == []


def test_the_committed_degraded_corpus_reads_clean_after_reflow():
    root = Path(__file__).resolve().parent.parent / "data" / "corpus_degraded"
    for path in sorted(root.glob("*.pdf")):
        text = "\n".join(read_lines(path))
        assert " S u b" not in text, path.name
        assert not any(len(line.strip()) == 2 and line.strip().isdigit() for line in text.splitlines()), path.name


def test_the_two_repairs_compose(tmp_path):
    # A page that is letter-spaced *and* wrapped prints the continuation as
    # "6 1", so the stitcher has to see through the spacing as well.
    rng = random.Random(7)
    lines, fields = _layout(BASE_VARIANT, rng)
    write_pdf(tmp_path / "both.pdf", spaced(wrapped(lines)))
    recovered = "\n".join(reflow(pdf_lines(tmp_path / "both.pdf")))
    assert f"{float(fields['subtotal']):,.2f}".replace(",", "") in recovered.replace(",", "")
    assert f"{float(fields['total']):,.2f}".replace(",", "") in recovered.replace(",", "")
