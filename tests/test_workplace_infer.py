from scout.workplace_infer import infer


def test_abu_dhabi_location_is_onsite():
    assert infer("Team Leader, Quality Assurance", "Abu Dhabi, United Arab Emirates") == "onsite"


def test_explicit_remote_wins():
    assert infer("QA Engineer", "Abu Dhabi · Remote") == "remote"


def test_hybrid_in_text():
    assert infer("Senior Manual QA Engineer in Budapest", "HexaIO Budapest (Hybrid)") == "hybrid"


def test_poland_remote_board():
    assert infer("Tester Oprogramowania", "Wrocław, Poland", "Remote") == "remote"


def test_country_only_not_forced_onsite():
    assert infer("QA Engineer", "Poland") == "unknown"
    assert infer("QA Engineer", "Warsaw, Poland") == "onsite"
