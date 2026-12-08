"""Checks from the version 0 ticket, section 5: how we know it works."""
import league


def swimmer(i, name, paid=True, group="dolphins"):
    return {"id": i, "name": name, "group": group, "paid": paid}


def swim(i, who, day, time, event="25 m free", dq=False):
    return {"id": i, "swimmer": who, "race_day": day, "event": event, "time": time, "dq": dq}


def page(swimmers, swims, season="2027-02"):
    return league.group_page("dolphins", swimmers, swims, season)


def by_name(result):
    return {row["name"]: row for row in result["leaderboard"]}


def test_times_parse_and_print():
    assert league.parse_time("23.41") == 2341
    assert league.parse_time("2:08.44") == 12844
    assert league.format_time(2341) == "23.41"
    assert league.format_time(12844) == "2:08.44"
    assert league.format_time(6305) == "1:03.05"


def test_more_points_is_higher():
    people = [swimmer("a", "Splash"), swimmer("b", "Wave")]
    result = page(people, [swim("1", "a", "2027-02-06", 2300), swim("2", "b", "2027-02-06", 2900)])
    assert [r["name"] for r in result["leaderboard"]] == ["Splash", "Wave"]
    assert by_name(result)["Splash"]["points"] == 5
    assert by_name(result)["Wave"]["points"] == 3


def test_tie_shares_points_and_next_skips_a_place():
    assert league.places({"a": 1000, "b": 1000, "c": 1200}) == {"a": 1, "b": 1, "c": 3}
    people = [swimmer("a", "A"), swimmer("b", "B"), swimmer("c", "C")]
    result = by_name(page(people, [swim("1", "a", "2027-02-06", 2500), swim("2", "b", "2027-02-06", 2500),
                                   swim("3", "c", "2027-02-06", 2600)]))
    assert result["A"]["points"] == result["B"]["points"] == 5
    assert result["C"]["points"] == 1


def test_first_swim_is_never_a_pb_but_a_faster_second_is():
    people = [swimmer("a", "Splash")]
    first = by_name(page(people, [swim("1", "a", "2027-02-06", 2500)]))["Splash"]
    assert first["pbs_broken"] == 0 and first["points"] == 5
    both = by_name(page(people, [swim("1", "a", "2027-02-06", 2500), swim("2", "a", "2027-02-20", 2400)]))["Splash"]
    assert both["pbs_broken"] == 1
    assert both["points"] == 5 + (5 + 2)
    assert both["pbs"]["25 m free"] == {"time": "24.00", "new": True}


def test_slower_second_swim_is_not_a_pb():
    people = [swimmer("a", "Splash")]
    row = by_name(page(people, [swim("1", "a", "2027-02-06", 2500), swim("2", "a", "2027-02-20", 2600)]))["Splash"]
    assert row["pbs_broken"] == 0
    assert row["pbs"]["25 m free"]["time"] == "25.00"


def test_dq_gives_no_points_and_no_pb():
    people = [swimmer("a", "Splash"), swimmer("b", "Wave")]
    result = by_name(page(people, [swim("1", "a", "2027-02-06", 2500), swim("2", "b", "2027-02-06", 2600),
                                   swim("3", "a", "2027-02-20", 2000, dq=True), swim("4", "b", "2027-02-20", 2700)]))
    assert result["Splash"]["points"] == 5          # only the first day counts
    assert result["Splash"]["pbs_broken"] == 0
    assert result["Splash"]["pbs"]["25 m free"]["time"] == "25.00"
    assert result["Wave"]["points"] == 3 + 5


def test_only_best_three_race_days_count():
    people = [swimmer("a", "Splash"), swimmer("b", "Wave")]
    swims = []
    # Splash is 2nd, 1st, 1st, 1st: day points 3, 5, 5, 5 (times never improve)
    for n, (day, a, b) in enumerate([("2027-02-06", 2600, 2500), ("2027-02-20", 2600, 2700),
                                      ("2027-03-06", 2600, 2700), ("2027-03-20", 2600, 2700)]):
        swims += [swim(f"a{n}", "a", day, a), swim(f"b{n}", "b", day, b)]
    assert by_name(page(people, swims))["Splash"]["points"] == 15


def test_trial_swimmers_take_their_place_but_earn_no_points():
    people = [swimmer("a", "Splash"), swimmer("t", "Guppy", paid=False)]
    result = page(people, [swim("1", "t", "2027-02-06", 2000), swim("2", "a", "2027-02-06", 2500)])
    assert [r["name"] for r in result["leaderboard"]] == ["Splash"]
    assert by_name(result)["Splash"]["points"] == 3   # 2nd behind the trial swimmer: 3 points, and nobody gets the 5
    assert result["trial"][0]["name"] == "Guppy"
    assert result["trial"][0]["pbs"]["25 m free"]["time"] == "20.00"


def test_improved_is_a_percent_drop():
    people = [swimmer("a", "Splash")]
    row = by_name(page(people, [swim("1", "a", "2027-02-06", 6000), swim("2", "a", "2027-02-20", 4800)]))["Splash"]
    assert round(row["improved"], 1) == 20.0


def test_seasons_are_separate_but_pbs_carry_over():
    people = [swimmer("a", "Splash")]
    swims = [swim("1", "a", "2027-02-06", 2500), swim("2", "a", "2027-04-03", 2400)]
    april = by_name(page(people, swims, season="2027-04"))["Splash"]
    assert april["points"] == 5 + 2 and april["pbs_broken"] == 1
    assert round(april["improved"], 1) == 4.0


def test_other_groups_do_not_mix():
    people = [swimmer("a", "Splash"), swimmer("s", "Storm", group="whales")]
    result = page(people, [swim("1", "a", "2027-02-06", 2500), swim("2", "s", "2027-02-06", 2000, event="50 m free")])
    assert [r["name"] for r in result["leaderboard"]] == ["Splash"]


def test_every_age_has_exactly_one_group():
    expected = {0: None, 4: None, 6: None, 7: "fish", 8: "fish", 9: "dolphins", 10: "dolphins",
                11: "sharks", 12: "sharks", 13: "whales", 15: "whales", 40: "whales", 80: "whales"}
    for age, group in expected.items():
        assert league.group_for_age(age) == group


def test_a_season_is_two_months():
    assert league.season_of("2027-02-06") == league.season_of("2027-03-20") == "2027-02"
    assert league.season_of("2027-04-03") == "2027-04"
    assert league.season_of("2027-12-04") == league.season_of("2028-01-15") == "2027-12"
    assert league.season_name("2027-02") == "February–March 2027"
    assert league.season_name("2027-12") == "December 2027–January 2028"
