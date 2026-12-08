"""Deep Blue League rules, as plain functions.

Nothing in this file touches the web or the database. It takes lists of
swimmers and swims and works out places, points, PBs and the leaderboard,
so every rule can be tested on its own.

A swimmer is a dict: {"id", "name", "group", "paid"}
A swim is a dict:    {"id", "swimmer", "race_day" (YYYY-MM-DD), "event",
                      "time" (hundredths of a second), "dq"}
"""

from collections import defaultdict

PLACE_POINTS = {1: 5, 2: 3, 3: 1}
PB_BONUS = 2
BEST_RACE_DAYS = 3

# key: (name, icon, ages, events)
GROUPS = {
    "little-fish": ("Little Fish", "🐠", "U4",
                    ["Parent Carry", "Kickboard 12.5 m", "Assisted swim 12.5 m"]),
    "turtles": ("Turtles", "🐢", "4–5", ["25 m kick", "25 m free"]),
    "seals": ("Seals", "🦭", "6–7", ["25 m kick", "25 m free", "25 m back"]),
    "dolphins": ("Dolphins", "🐬", "8–9",
                 ["25 m free", "25 m back", "25 m breast", "25 m fly", "50 m free", "100 m IM"]),
    "octopuses": ("Octopuses", "🐙", "10–11",
                  ["25 m free", "25 m back", "25 m breast", "25 m fly", "50 m free", "100 m IM"]),
    "sharks": ("Sharks", "🦈", "12–14",
               ["50 m free", "50 m back", "50 m breast", "50 m fly", "100 m free", "200 m IM"]),
    "whales": ("Whales", "🐋", "15+",
               ["50 m free", "50 m back", "50 m breast", "50 m fly", "100 m free", "200 m IM"]),
}


# The youngest age in each group, and when that group races on a Saturday.
GROUP_AGES = [
    (0, "little-fish", "9:00"), (4, "turtles", "9:00"), (6, "seals", "9:00"), (8, "dolphins", "9:30"),
    (10, "octopuses", "9:30"), (12, "sharks", "10:15"), (15, "whales", "10:15"),
]


def group_for_age(age):
    """Your age on the 1st of the month -> your group's key."""
    key = GROUP_AGES[0][1]
    for youngest, group, _races_at in GROUP_AGES:
        if age >= youngest:
            key = group
    return key


def parse_time(text):
    """'23.41' or '2:08.44' -> hundredths of a second. Raises ValueError."""
    text = text.strip()
    minutes = 0
    if ":" in text:
        m, text = text.split(":", 1)
        minutes = int(m)
    seconds = float(text)
    if minutes < 0 or seconds < 0 or (minutes and seconds >= 60):
        raise ValueError("not a time")
    total = round((minutes * 60 + seconds) * 100)
    if total <= 0:
        raise ValueError("not a time")
    return total


def format_time(hundredths):
    """2341 -> '23.41', 12844 -> '2:08.44'."""
    minutes, rest = divmod(hundredths, 6000)
    seconds, hund = divmod(rest, 100)
    if minutes:
        return f"{minutes}:{seconds:02d}.{hund:02d}"
    return f"{seconds}.{hund:02d}"


def season_of(race_day):
    """'2027-01-09' -> '2027-01'. One season is one calendar month."""
    return race_day[:7]


def places(times):
    """{swimmer: time} -> {swimmer: place}. Ties share a place and the
    next swimmer skips one: times 10, 10, 12 give places 1, 1, 3."""
    result = {}
    ordered = sorted(times.items(), key=lambda item: item[1])
    for index, (swimmer, time) in enumerate(ordered):
        if index and time == ordered[index - 1][1]:
            result[swimmer] = result[ordered[index - 1][0]]
        else:
            result[swimmer] = index + 1
    return result


def find_pbs(swims):
    """Return the ids of swims that broke a PB.

    A swimmer's first clean swim in an event is their baseline and is
    never a PB. After that, any faster clean swim is a new PB.
    """
    best = {}
    pb_ids = set()
    for swim in sorted(swims, key=lambda s: (s["race_day"], s["id"])):
        if swim["dq"]:
            continue
        key = (swim["swimmer"], swim["event"])
        if key in best and swim["time"] < best[key]:
            pb_ids.add(swim["id"])
        if key not in best or swim["time"] < best[key]:
            best[key] = swim["time"]
    return pb_ids


def group_page(group, swimmers, swims, season):
    """Everything the page for one age group shows, for one season."""
    members = {s["id"]: s for s in swimmers if s["group"] == group}
    swims = [s for s in swims if s["swimmer"] in members]
    pb_ids = find_pbs(swims)
    in_season = [s for s in swims if season_of(s["race_day"]) == season]

    # Points for each swimmer on each race day. Everyone who swims takes
    # their place in the race, trial swimmers too, but only paid swimmers
    # earn points. A paid swimmer who finishes 2nd behind a trial swimmer
    # gets the 3 points for 2nd, and nobody gets the 5.
    day_points = defaultdict(lambda: defaultdict(int))
    races = defaultdict(dict)
    for swim in in_season:
        if not swim["dq"]:
            key = (swim["race_day"], swim["event"])
            previous = races[key].get(swim["swimmer"])
            if previous is None or swim["time"] < previous:
                races[key][swim["swimmer"]] = swim["time"]
    for (race_day, _event), times in races.items():
        for swimmer, place in places(times).items():
            if members[swimmer]["paid"]:
                day_points[swimmer][race_day] += PLACE_POINTS.get(place, 0)
    for swim in in_season:
        if swim["id"] in pb_ids and members[swim["swimmer"]]["paid"]:
            day_points[swim["swimmer"]][swim["race_day"]] += PB_BONUS

    rows = []
    for swimmer_id, swimmer in members.items():
        mine = [s for s in swims if s["swimmer"] == swimmer_id and not s["dq"]]
        mine_now = [s for s in mine if season_of(s["race_day"]) == season]
        if not mine and not swimmer["paid"]:
            continue

        drops = []
        pbs = {}
        for event in GROUPS[group][3]:
            ever = [s for s in mine if s["event"] == event]
            now = [s for s in mine_now if s["event"] == event]
            if ever:
                best = min(ever, key=lambda s: s["time"])
                pbs[event] = {
                    "time": format_time(best["time"]),
                    "new": any(s["id"] in pb_ids for s in now),
                }
            if now:
                before = [s["time"] for s in ever if season_of(s["race_day"]) < season]
                first = min(now, key=lambda s: (s["race_day"], s["id"]))
                start = min(before) if before else first["time"]
                best_now = min(s["time"] for s in now)
                drops.append(max(0, start - best_now) / start * 100)

        days = sorted(day_points[swimmer_id].values(), reverse=True)
        rows.append({
            "name": swimmer["name"],
            "paid": swimmer["paid"],
            "points": sum(days[:BEST_RACE_DAYS]),
            "pbs_broken": sum(1 for s in mine_now if s["id"] in pb_ids),
            "improved": sum(drops) / len(drops) if drops else 0.0,
            "pbs": pbs,
        })

    ranked = sorted((r for r in rows if r["paid"]), key=lambda r: (-r["points"], r["name"]))
    for index, row in enumerate(ranked):
        tied = index and row["points"] == ranked[index - 1]["points"]
        row["place"] = ranked[index - 1]["place"] if tied else index + 1
    trial = sorted((r for r in rows if not r["paid"]), key=lambda r: r["name"])

    most_improved = max(ranked, key=lambda r: r["improved"], default=None)
    most_pbs = max(ranked, key=lambda r: r["pbs_broken"], default=None)
    return {
        "leaderboard": ranked,
        "trial": trial,
        "most_improved": most_improved if most_improved and most_improved["improved"] > 0 else None,
        "most_pbs": most_pbs if most_pbs and most_pbs["pbs_broken"] > 0 else None,
        "race_days": len({s["race_day"] for s in in_season}),
    }
