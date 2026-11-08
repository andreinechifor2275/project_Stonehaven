from app.extract import evidence_in_text

ARTICLE = (
    "Under the terms of the agreement, Veridian will pay USD 410 million in cash at closing.\n"
    "Brightpaw’s lead candidate, BP-201, is a long-acting antibody."
)


def test_evidence_found_despite_spaces_and_quotes():
    assert evidence_in_text("Veridian will pay  USD 410 million\nin cash at closing.", ARTICLE)
    assert evidence_in_text("Brightpaw's lead candidate, BP-201, is a long-acting antibody.", ARTICLE)


def test_invented_or_empty_evidence_not_found():
    assert not evidence_in_text("Veridian acquired AquaGen Vet for USD 10 billion.", ARTICLE)
    assert not evidence_in_text("   ", ARTICLE)
