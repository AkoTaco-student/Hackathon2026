"""The full 30-report scenario through the real service: guard-rails and demo expectations."""
from __future__ import annotations


def test_scenario_guard_rails(pki, tmp_path):
    from scripts.evaluate_scenario import run

    result = run(workdir=tmp_path)
    assert result["failures"] == []
    s = result["summary"]
    assert s["reports"] == 30
    assert s["scams_flagged_first"] == s["scams"]                 # every scam: suspicious, very likely or sent to an expert
    assert s["legit_no_indications"] == s["legit"]
    assert s["sent_to_expert_new"] >= 2 and s["learned_rules"] >= 1
    rows = {r["ref"]: r for r in result["rows"]}
    assert rows["R06"]["first_band"] == "very_likely_scam"        # arrives after the Desk confirmed the campaign
    assert rows["R13"]["first_band"] == "very_likely_scam"        # same phone as the expert-reviewed R07
    assert rows["R14"]["first_band"] == "very_likely_scam"        # learned rule from the R08 correction
    assert rows["R07"]["first_band"] == "new" and rows["R07"]["final_by"] == "expert"
