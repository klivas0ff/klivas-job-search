from scout.job_identity import company_key, same_company


def test_dripify_remote_collapses():
    assert company_key("Dripify, remote") == "dripify"
    assert company_key("Dripify") == "dripify"
    assert same_company(company_key("Dripify"), company_key("Dripify, remote"))


def test_softswiss_stable():
    assert company_key("SOFTSWISS") == "softswiss"
    assert company_key("Soft Swiss") == "softswiss"


def test_same_company_prefix():
    assert same_company("dripify", "dripifyremote")
    assert same_company("simplelife", "simplelifeapp")


def test_corp_suffix_and_aliases():
    assert company_key("Nymphis Technologies") == "nymphis"
    assert company_key("Nymphis") == "nymphis"
    assert company_key("5Blue Software") == "5blue"
    assert company_key("Digital Forms") == "digitalforms"
    assert same_company(company_key("StellarTech"), company_key("Stellartech"))
    assert same_company(company_key("CD PROJEKT RED"), company_key("CD Projekt"))
