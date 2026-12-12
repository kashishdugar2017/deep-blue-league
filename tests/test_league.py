"""Checks from the version 0 ticket, section 5: how we know it works."""
import league


def swimmer(i, name, group="dolphins"):
    return {"id": i, "name": name, "group": group}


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


def test_improved_is_a_percent_drop():
    people = [swimmer("a", "Splash")]
    row = by_name(page(people, [swim("1", "a", "2027-02-06", 6000), swim("2", "a", "2027-02-20", 4800)]))["Splash"]
    assert round(row["improved"], 1) == 20.0


def test_seasons_are_separate_but_pbs_carry_over():
    people = [swimmer("a", "Splash")]
    swims = [swim("1", "a", "2027-02-06", 2500), swim("2", "a", "2027-04-03", 2400)]
    april = by_name(page(people, swims, season="2027-04"))["Splash"]
    assert april["points"] == 5 + 2 + 3 and april["pbs_broken"] == 1  # 1st, PB, record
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


def test_season_one_sets_records_but_earns_no_record_points():
    people = [swimmer("a", "Splash"), swimmer("b", "Wave")]
    swims = [swim("1", "a", "2027-02-06", 2500), swim("2", "a", "2027-02-20", 2400)]
    records, broken = league.find_records(people, swims)
    assert records[("dolphins", "25 m free")]["id"] == "2"
    assert broken == set()


def test_beating_a_record_in_season_two_earns_three_more():
    people = [swimmer("a", "Splash"), swimmer("b", "Wave")]
    swims = [swim("1", "a", "2027-03-20", 2400),          # Season 1: the first record
             swim("2", "b", "2027-04-03", 2600),          # Wave's first swim: baseline
             swim("3", "b", "2027-04-17", 2350)]          # PB and a new record
    assert league.find_records(people, swims)[1] == {"3"}
    result = by_name(page(people, swims, "2027-04"))
    # Apr 3: Wave 1st (5). Apr 17: 1st (5) + PB (2) + record (3).
    assert result["Wave"]["points"] == 15


def test_two_beat_the_record_on_the_same_day_and_the_fastest_holds_it():
    people = [swimmer("a", "A"), swimmer("b", "B"), swimmer("c", "C")]
    swims = [swim("1", "a", "2027-03-20", 2400),
             swim("2", "b", "2027-04-03", 2300), swim("3", "c", "2027-04-03", 2200)]
    records, broken = league.find_records(people, swims)
    assert broken == {"2", "3"}
    assert records[("dolphins", "25 m free")]["id"] == "3"


def test_a_tie_or_dq_does_not_break_a_record():
    people = [swimmer("a", "A"), swimmer("b", "B")]
    swims = [swim("1", "a", "2027-03-20", 2400),
             swim("2", "b", "2027-04-03", 2400), swim("3", "b", "2027-04-17", 2000, dq=True)]
    records, broken = league.find_records(people, swims)
    assert broken == set()
    assert records[("dolphins", "25 m free")]["id"] == "1"


def test_records_stay_in_the_group_they_were_swum_in():
    people = [swimmer("a", "A", group="sharks")]          # moved up to Sharks
    old = dict(swim("1", "a", "2027-03-20", 2400), group="dolphins")
    records, _ = league.find_records(people, [old])
    assert ("dolphins", "25 m free") in records
    assert ("sharks", "25 m free") not in records


def test_swimmer_of_the_day_has_the_biggest_pb_in_percent():
    people = [swimmer("a", "Splash"), swimmer("b", "Wave")]
    swims = [swim("1", "a", "2027-02-06", 3000), swim("2", "b", "2027-02-06", 2500),
             swim("3", "a", "2027-02-20", 2850),        # 5% faster
             swim("4", "b", "2027-02-20", 2300)]        # 8% faster
    star = league.swimmer_of_the_day(people, swims)
    assert star["name"] == "Wave" and round(star["percent"]) == 8
    assert league.swimmer_of_the_day(people, swims[:2]) is None   # first swims are not PBs


def test_results_give_places_and_put_dq_last():
    people = [swimmer("a", "A"), swimmer("b", "B"), swimmer("c", "C")]
    swims = [swim("1", "a", "2027-02-06", 2500), swim("2", "b", "2027-02-06", 2400),
             swim("3", "c", "2027-02-06", 2000, dq=True)]
    rows = league.race_results(people, swims, "2027-02-06")[0]["events"][0]["rows"]
    assert [(r["name"], r["place"], r["points"]) for r in rows] == [("B", 1, 5), ("A", 2, 3), ("C", None, 0)]


def test_heats_put_fastest_in_the_last_heat_and_middle_lane():
    people = [swimmer(str(i), f"S{i}") for i in range(8)]
    swims = [swim(f"w{i}", str(i), "2027-02-06", 2000 + i * 100) for i in range(7)]  # S7 has no time
    heats = league.heat_sheet(people, swims, lanes=6)[0]["events"][0]["heats"]
    assert len(heats) == 2
    last = {r["lane"]: r["name"] for r in heats[-1]}
    assert last[3] == "S0" and last[4] == "S1"            # fastest two in the middle
    assert {r["name"] for r in heats[0]} == {"S6", "S7"}  # slowest heat goes first


def test_small_groups_swim_in_mixed_heats():
    people = ([dict(swimmer("f1", "F1"), group="fish")]
              + [dict(swimmer(f"d{i}", f"D{i}"), group="dolphins") for i in range(3)]
              + [dict(swimmer("s1", "S1"), group="sharks")]
              + [dict(swimmer(f"w{i}", f"W{i}"), group="whales") for i in range(2)])
    sheet = {g["key"]: {e["event"]: e for e in g["events"]} for g in league.heat_sheet(people, [])}
    # One Fish swims the 25 m free with the Dolphins.
    assert sheet["fish"]["25 m free"]["heats"] == [] and "Dolphins" in sheet["fish"]["25 m free"]["joins"]
    names = {r["name"] for h in sheet["dolphins"]["25 m free"]["heats"] for r in h}
    assert names == {"F1", "D0", "D1", "D2"}
    # One Shark and two Whales: nobody big enough, so they all swim together in the Whales' heats.
    assert "Whales" in sheet["sharks"]["50 m free"]["joins"]
    mixed = {(r["icon"], r["name"]) for h in sheet["whales"]["50 m free"]["heats"] for r in h}
    assert ("🦈", "S1") in mixed and ("🐋", "W0") in mixed
    # Everyone swims every event exactly once.
    for event in ("25 m free", "50 m free", "100 m IM", "200 m IM"):
        seen = [r["name"] for g in sheet.values() if event in g for h in g[event]["heats"] for r in h]
        assert len(seen) == len(set(seen))


def test_two_small_groups_never_wait_for_each_other():
    people = [dict(swimmer("f1", "F1"), group="fish"), dict(swimmer("d1", "D1"), group="dolphins")]
    sheet = {g["key"]: {e["event"]: e for e in g["events"]} for g in league.heat_sheet(people, [])}
    for event in ("25 m free", "50 m free"):
        names = {r["name"] for g in sheet.values() for h in g[event]["heats"] for r in h}
        assert names == {"F1", "D1"}
