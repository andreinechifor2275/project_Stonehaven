from app.dedupe import normalize_company


def test_veridian_variants_get_same_name():
    known = {"veridian animal health", "brightpaw therapeutics"}
    variants = ["Veridian Animal Health", "Veridian AH", "VERIDIAN", "Veridian Animal Health Inc."]
    assert {normalize_company(v, known) for v in variants} == {"veridian animal health"}


def test_legal_suffixes_with_dots_and_slash():
    assert normalize_company("Halden Nutrition N.V.") == "halden nutrition"
    assert normalize_company("Norvet Pharma A/S") == "norvet pharma"
    assert normalize_company("Polaris Pet Care K.K.") == "polaris pet care"
    assert normalize_company("Société Vétérinaire Lyonnaise (SVL)") == "societe veterinaire lyonnaise"


def test_short_name_not_expanded_when_ambiguous():
    known = {"calloway biologics", "calloway vaccines"}
    assert normalize_company("Calloway", known) == "calloway"
