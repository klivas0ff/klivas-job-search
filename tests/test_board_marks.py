from scout.board_marks import load, merge, save
from scout.company_suppress import is_suppressed


def test_board_marks_merge_unique(tmp_path, monkeypatch):
    path = tmp_path / "board-marks.json"
    monkeypatch.setattr("scout.board_marks.PATH", path)
    save({"dismissed_companies": ["larian"], "dismissed_urls": ["https://a"], "starred_urls": []})
    out = merge({"dismissed_companies": ["larian", "crazygoatgames"], "dismissed_urls": ["https://a", "https://b"]})
    assert out["dismissed_companies"] == ["larian", "crazygoatgames"]
    assert out["dismissed_urls"] == ["https://a", "https://b"]
    assert load()["dismissed_companies"] == ["larian", "crazygoatgames"]


def test_restored_companies_suppressed():
    assert is_suppressed("Larian Studios")
    assert is_suppressed("Crazy Goat Games")
