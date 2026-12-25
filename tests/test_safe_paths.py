"""On-disk names: a card or segment id must not escape its directory."""
import os

import pytest

from pipeline.export_evidence_card import build_evidence_card, save_evidence_card
from pipeline.safe_paths import safe_component


def make_score():
    from pipeline.anomaly_scorer import score_pass

    return score_pass(
        segment_id="seg_ok",
        pass_date="2023-06-15",
        sar_result=None,
        baseline=None,
        observed_sandbar_sq_m=None,
    )


@pytest.mark.parametrize("value", ["../escape", "a/b", "..", ".", "", "nul\x00byte", "back\\slash"])
def test_refuses_a_name_that_is_not_one_path_component(value):
    with pytest.raises(ValueError):
        safe_component(value)


@pytest.mark.parametrize("value", ["seg_ok", "case_001", "S-12.a_b", " lead-trimmed "])
def test_accepts_an_ordinary_name(value):
    assert safe_component(value) == value.strip()


def test_saving_a_card_with_a_traversing_id_writes_nothing_outside(tmp_path, monkeypatch):
    import pipeline.export_evidence_card as mod

    monkeypatch.setattr(mod, "EVIDENCE_CARD_DIR", str(tmp_path / "case_files"))
    card = build_evidence_card(card_id="../../escaped", score=make_score())

    with pytest.raises(ValueError):
        save_evidence_card(card)

    assert not os.path.exists(tmp_path / "escaped" / "evidence_card.json")
    assert list((tmp_path).rglob("evidence_card.json")) == []


def test_saving_an_ordinary_card_still_works(tmp_path, monkeypatch):
    import pipeline.export_evidence_card as mod

    monkeypatch.setattr(mod, "EVIDENCE_CARD_DIR", str(tmp_path / "case_files"))
    card = build_evidence_card(card_id="case_001", score=make_score())

    path = save_evidence_card(card)

    assert path.endswith(os.path.join("case_001", "evidence_card.json"))
    assert os.path.exists(path)
