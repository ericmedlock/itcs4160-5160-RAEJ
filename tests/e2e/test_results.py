"""The Results page in the browser (SCRUM-160). Expected values are read from GET /api/results, not typed here."""

from tests.e2e.conftest import one_decimal


def _results(ui) -> dict:
    return ui.page.request.get(ui.base_url + "/api/results").json()


def _card(api: dict, card_id: str) -> dict:
    return next(card for card in api["cards"] if card["id"] == card_id)


def _open(ui):
    ui.page.goto(ui.base_url + "/results")
    ui.page.wait_for_selector("#strip:not(:empty)")


def _expand(ui):
    ui.page.click("#details-toggle")
    ui.page.wait_for_selector("#card-explorer", state="visible")


def test_results_page_loads_with_the_poster_and_no_console_errors(ui):
    api = _results(ui)
    _open(ui)

    assert ui.page.locator("#page-error").is_hidden()
    assert ui.page.locator("#hero .tile").count() == 4 and ui.page.locator("#tiles .tile").count() == 3
    assert ui.page.locator("#cards > section").count() == len(api["cards"])
    assert ui.page.locator("#cards .na").count() == sum(not card["available"] for card in api["cards"])
    assert ui.text("#footer") == api["footer"]
    ui.page.wait_for_timeout(500)
    ui.shot("collapsed_1280x800")
    assert ui.console_errors == []


def test_hero_tiles_show_the_values_from_the_json(ui):
    directions = _card(_results(ui), "headline")["data"]["directions"]
    _open(ui)

    numbers = ui.page.locator("#hero .num").all_text_contents()
    en, yo = directions
    assert numbers[0] == one_decimal(en["chrf"]) and numbers[1] == one_decimal(yo["chrf"])
    assert f"{en['exact']}/{en['sentences']}" in numbers[2]
    assert numbers[3] == f"{one_decimal(en['median_s'])} s"
    strip = ui.text("#strip")
    assert f"{en['translated']}/{en['sentences']} EN→YO" in strip and f"{yo['translated']}/{yo['sentences']} YO→EN" in strip


def test_poster_fits_one_screen_at_1280x800(ui):
    _open(ui)

    assert ui.page.viewport_size == {"width": 1280, "height": 800}
    box = ui.page.locator("#strip").bounding_box()
    assert box["y"] + box["height"] <= 800


def test_details_are_collapsed_and_expand_on_click(ui):
    api = _results(ui)
    _open(ui)

    assert ui.page.locator("#details").is_hidden()
    assert ui.page.get_attribute("#details-toggle", "aria-expanded") == "false"
    _expand(ui)
    assert ui.page.get_attribute("#details-toggle", "aria-expanded") == "true"
    for card in api["cards"]:
        assert ui.page.locator(f"#card-{card['id']}").is_visible()
    assert one_decimal(_card(api, 'headline')['data']['directions'][0]['chrf']) in ui.text("#card-headline")
    ui.page.wait_for_timeout(300)
    ui.shot("details_expanded")


def test_nav_works_both_ways(ui):
    ui.open()
    ui.page.locator("nav.top").get_by_role("link", name="Results").click()
    ui.page.wait_for_selector("#strip:not(:empty)")
    assert ui.page.url.endswith("/results")
    ui.page.locator("nav.top").get_by_role("link", name="Translate").click()
    ui.page.wait_for_selector("#examples button")
    assert ui.page.url.rstrip("/") == ui.base_url.rstrip("/")


def test_explorer_toggles_direction(ui):
    first, second = _card(_results(ui), "explorer")["data"]["directions"]
    _open(ui)
    _expand(ui)
    card = ui.page.locator("#card-explorer")

    def first_source():
        return card.locator("#explorer-table tr").nth(1).locator("td").nth(1).text_content()

    assert first_source() == first["rows"][0]["source"]
    card.get_by_role("button", name=second["label"]).click()
    assert first_source() == second["rows"][0]["source"]
    assert card.get_by_role("button", name=second["label"]).get_attribute("aria-pressed") == "true"
    assert card.locator("tr.exact").count() == sum(row["exact"] for row in second["rows"])
