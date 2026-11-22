"""The Results page in the browser (SCRUM-160). Expected values are read from GET /api/results, not typed here."""


def _results(ui) -> dict:
    return ui.page.request.get(ui.base_url + "/api/results").json()


def _open(ui):
    ui.page.goto(ui.base_url + "/results")
    ui.page.wait_for_selector("#card-models")


def test_results_page_loads_with_every_card(ui):
    api = _results(ui)
    _open(ui)

    assert ui.page.locator("#cards > section").count() == len(api["cards"])
    assert ui.page.locator("#page-error").is_hidden()
    assert ui.page.locator("#cards .na").count() == sum(not card["available"] for card in api["cards"])
    assert ui.text("#footer") == api["footer"]
    ui.page.wait_for_timeout(500)
    ui.shot("full_page")  # 1280x800 viewport, full page
    assert ui.console_errors == []


def test_headline_shows_the_official_chrf_from_the_json(ui):
    headline = next(card for card in _results(ui)["cards"] if card["id"] == "headline")
    _open(ui)

    text = ui.text("#card-headline")
    for direction in headline["data"]["directions"]:
        assert f"{direction['chrf']:.2f}" in text
        assert f"{direction['translated']}/{direction['sentences']}" in text


def test_nav_works_both_ways(ui):
    ui.open()
    ui.page.locator("nav.top").get_by_role("link", name="Results").click()
    ui.page.wait_for_selector("#card-models")
    assert ui.page.url.endswith("/results")
    ui.page.locator("nav.top").get_by_role("link", name="Translate").click()
    ui.page.wait_for_selector("#examples button")
    assert ui.page.url.rstrip("/") == ui.base_url.rstrip("/")


def test_explorer_toggles_direction(ui):
    explorer = next(card for card in _results(ui)["cards"] if card["id"] == "explorer")
    first, second = explorer["data"]["directions"]
    _open(ui)
    card = ui.page.locator("#card-explorer")

    def first_source():
        return card.locator("#explorer-table tr").nth(1).locator("td").nth(1).text_content()

    assert first_source() == first["rows"][0]["source"]
    card.get_by_role("button", name=second["label"]).click()
    assert first_source() == second["rows"][0]["source"]
    assert card.get_by_role("button", name=second["label"]).get_attribute("aria-pressed") == "true"
    assert card.locator("tr.exact").count() == sum(row["exact"] for row in second["rows"])
