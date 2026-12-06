from scout.live_check import _check_body, closed_pattern


def test_djinni_no_longer_active():
    body = '<div class="fw-medium">The job ad is no longer active</div>'
    assert closed_pattern().search(body)
    assert _check_body(200, body)["closed"] is True


def test_open_job_not_closed():
    body = "<h1>Manual QA Engineer</h1><p>We are hiring remote QA</p>"
    assert "closed" not in _check_body(200, body)


def test_404_is_closed():
    assert _check_body(404, "")["closed"] is True


def test_linkedin_block():
    assert _check_body(999, "")["blocked"] is True
