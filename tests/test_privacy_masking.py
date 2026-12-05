"""Masking regressions found by scripts/benchmark.py (free-form set): names in introductions and sign-offs,
the member's own phone number, birth dates; while scam indicators and organisation names stay visible."""
from analysis.privacy import mask_text


def test_personal_data_is_masked():
    out = mask_text("Hello, my name is Peter Müller, born 12 March 1958. Please call me back on 079 160 37 46.\n"
                    "Best regards,\nAnne-Marie Rochat").text
    for value in ("Peter Müller", "12 March 1958", "079 160 37 46", "Anne-Marie Rochat"):
        assert value not in out


def test_indicators_and_organisations_stay_visible():
    text = ("This is PostFinance security. Hi Mum, new number. Pay CHF 2.95 to IBAN LT12 1000 0111 0100 1000 "
            "at https://post-ch-douane.example, they called from +44 7421 948 556.")
    out = mask_text(text).text
    for value in ("PostFinance", "Mum", "CHF 2.95", "LT12 1000 0111 0100 1000", "https://post-ch-douane.example", "+44 7421 948 556"):
        assert value in out


def test_benchmark_masking_has_no_regressions():
    from scripts.benchmark import bench_masking

    result = bench_masking(n=200)
    assert result["overall_keep_rate"] == 1.0 and result["overall_recall"] >= 0.98
    assert result["freeform"]["recall"] >= 0.95 and result["freeform"]["keep_rate"] == 1.0
