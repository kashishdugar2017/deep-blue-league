"""Deep Blue League rules, as plain functions.

Nothing in this file touches the web or the database. It takes lists of
swimmers and swims and works out places, points, PBs and the leaderboard,
so every rule can be tested on its own.

A swimmer is a dict: {"id", "name", "group"}. Every swimmer has paid.
A swim is a dict:    {"id", "swimmer", "race_day" (YYYY-MM-DD), "event",
                      "time" (hundredths of a second), "dq"}
"""

from collections import defaultdict

PLACE_POINTS = {1: 5, 2: 3, 3: 1}
PB_BONUS = 2
RECORD_BONUS = 3
RECORDS_START = "2027-04"  # Season 2. Season 1's fastest times are the first records.
BEST_RACE_DAYS = 3

# key: (name, icon, ages, events)
GROUPS = {
    "fish": ("Fish", "🐠", "7–8",
             ["25 m free", "25 m back", "25 m breast", "25 m fly", "50 m free"]),
    "dolphins": ("Dolphins", "🐬", "9–10",
                 ["25 m free", "25 m back", "25 m breast", "25 m fly", "50 m free", "100 m IM"]),
    "sharks": ("Sharks", "🦈", "11–12",
               ["50 m free", "50 m back", "50 m breast", "50 m fly", "100 m free", "200 m IM"]),
    "whales": ("Whales", "🐋", "13+",
               ["50 m free", "50 m back", "50 m breast", "50 m fly", "100 m free", "200 m IM"]),
}


# The youngest age in each group, and when that group races on a Saturday.
# The league starts at age 7.
YOUNGEST_AGE = 7
GROUP_AGES = [
    (7, "fish", "9:00"), (9, "dolphins", "9:30"), (11, "sharks", "10:15"), (13, "whales", "10:15"),
]


def group_for_age(age):
    """Your age on the 1st of the month -> your group's key, or None if under 7."""
    key = None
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


RACE_EVERY_DAYS = 14  # a race every other Saturday


def season_of(race_day):
    """'2027-03-20' -> '2027-02'.

    One season is two months, starting in an even month: Feb-Mar, Apr-May,
    Jun-Jul, Aug-Sep, Oct-Nov and Dec-Jan. A season is named by its first
    month.
    """
    year, month = int(race_day[:4]), int(race_day[5:7])
    if month % 2 == 1:
        month -= 1
        if month == 0:
            year, month = year - 1, 12
    return f"{year}-{month:02d}"


MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def season_name(season):
    """'2027-02' -> 'February–March 2027', '2027-12' -> 'December 2027–January 2028'."""
    year, month = int(season[:4]), int(season[5:])
    if month == 12:
        return f"December {year}–January {year + 1}"
    return f"{MONTHS[month - 1]}–{MONTHS[month]} {year}"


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


def swim_group(swim, swimmers_by_id):
    """The group a swim was raced in. Old swims without one use the swimmer's group."""
    if swim.get("group"):
        return swim["group"]
    swimmer = swimmers_by_id.get(swim["swimmer"])
    return swimmer["group"] if swimmer else None


def find_records(swimmers, swims):
    """League records: the fastest clean time ever in each group and event.

    Returns (records, broken). records maps (group, event) to the swim that
    holds it. broken is the ids of swims that broke a record that already
    stood, from Season 2 on. Everyone on the same race day who beats the
    record from before that day breaks it, and the fastest becomes the record.
    """
    by_id = {s["id"]: s for s in swimmers}
    clean = sorted((s for s in swims if not s["dq"]), key=lambda s: (s["race_day"], s["id"]))
    records, broken = {}, set()
    for race_day in sorted({s["race_day"] for s in clean}):
        today = [s for s in clean if s["race_day"] == race_day]
        for swim in today:
            key = (swim_group(swim, by_id), swim["event"])
            standing = records.get(key)
            if standing is not None and standing["race_day"] < race_day \
                    and swim["time"] < standing["time"] \
                    and season_of(race_day) >= RECORDS_START:
                broken.add(swim["id"])
        for swim in today:
            key = (swim_group(swim, by_id), swim["event"])
            if key not in records or swim["time"] < records[key]["time"]:
                records[key] = swim
    return records, broken


def records_page(swimmers, swims, season):
    """Every group's records, event by event, for the Records page."""
    by_id = {s["id"]: s for s in swimmers}
    records, broken = find_records(swimmers, swims)
    groups = []
    for key, (name, icon, ages, events) in GROUPS.items():
        rows = []
        for event in events:
            swim = records.get((key, event))
            holder = by_id.get(swim["swimmer"]) if swim else None
            rows.append({
                "event": event,
                "time": format_time(swim["time"]) if swim else None,
                "hundredths": swim["time"] if swim else None,
                "name": holder["name"] if holder else None,
                "race_day": swim["race_day"] if swim else None,
                "new": bool(swim) and swim["id"] in broken and season_of(swim["race_day"]) == season,
            })
        groups.append({"key": key, "name": name, "icon": icon, "ages": ages, "rows": rows})
    return groups


def group_page(group, swimmers, swims, season):
    """Everything the page for one age group shows, for one season."""
    _records, record_ids = find_records(swimmers, swims)
    members = {s["id"]: s for s in swimmers if s["group"] == group}
    swims = [s for s in swims if s["swimmer"] in members]
    pb_ids = find_pbs(swims)
    in_season = [s for s in swims if season_of(s["race_day"]) == season]

    # Points for each swimmer on each race day.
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
            day_points[swimmer][race_day] += PLACE_POINTS.get(place, 0)
    for swim in in_season:
        if swim["id"] in pb_ids:
            day_points[swim["swimmer"]][swim["race_day"]] += PB_BONUS
        if swim["id"] in record_ids:
            day_points[swim["swimmer"]][swim["race_day"]] += RECORD_BONUS

    rows = []
    for swimmer_id, swimmer in members.items():
        mine = [s for s in swims if s["swimmer"] == swimmer_id and not s["dq"]]
        mine_now = [s for s in mine if season_of(s["race_day"]) == season]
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
            "points": sum(days[:BEST_RACE_DAYS]),
            "pbs_broken": sum(1 for s in mine_now if s["id"] in pb_ids),
            "improved": sum(drops) / len(drops) if drops else 0.0,
            "pbs": pbs,
        })

    ranked = sorted(rows, key=lambda r: (-r["points"], r["name"]))
    for index, row in enumerate(ranked):
        tied = index and row["points"] == ranked[index - 1]["points"]
        row["place"] = ranked[index - 1]["place"] if tied else index + 1

    most_improved = max(ranked, key=lambda r: r["improved"], default=None)
    most_pbs = max(ranked, key=lambda r: r["pbs_broken"], default=None)
    return {
        "leaderboard": ranked,
        "most_improved": most_improved if most_improved and most_improved["improved"] > 0 else None,
        "most_pbs": most_pbs if most_pbs and most_pbs["pbs_broken"] > 0 else None,
        "race_days": len({s["race_day"] for s in in_season}),
    }


def certificates(swimmers, swims, season):
    """Every certificate to print for one season.

    PB and record certificates for each swimmer's PBs and records this
    season, newest first, then the Most Improved and Most PBs Broken awards
    for each group.
    """
    by_id = {s["id"]: s for s in swimmers}
    pb_ids = find_pbs(swims)
    _records, record_ids = find_records(swimmers, swims)
    swims_now = sorted((s for s in swims if season_of(s["race_day"]) == season),
                       key=lambda s: (s["race_day"], s["id"]), reverse=True)
    found = []
    for kind, ids in (("record", record_ids), ("pb", pb_ids)):
        for swim in swims_now:
            swimmer = by_id.get(swim["swimmer"])
            if swim["id"] in ids and swimmer:
                found.append({"kind": kind, "key": swim["id"], "name": swimmer["name"],
                              "group": swim_group(swim, by_id), "event": swim["event"],
                              "time": format_time(swim["time"]), "race_day": swim["race_day"]})
    for group in GROUPS:
        page = group_page(group, swimmers, swims, season)
        if page["most_improved"]:
            row = page["most_improved"]
            found.append({"kind": "improved", "key": group, "name": row["name"], "group": group,
                          "value": "%.1f%% faster" % row["improved"]})
        if page["most_pbs"]:
            row = page["most_pbs"]
            found.append({"kind": "most-pbs", "key": group, "name": row["name"], "group": group,
                          "value": "%d PB%s" % (row["pbs_broken"], "" if row["pbs_broken"] == 1 else "s")})
    return found


def swimmer_of_the_day(swimmers, swims):
    """The biggest PB, in percent, on the latest race day. None if nobody beat a PB."""
    by_id = {s["id"]: s for s in swimmers}
    clean = [s for s in swims if not s["dq"] and s["swimmer"] in by_id]
    if not clean:
        return None
    latest = max(s["race_day"] for s in clean)
    best = None
    for swim in clean:
        if swim["race_day"] != latest:
            continue
        before = [s["time"] for s in clean if s["swimmer"] == swim["swimmer"]
                  and s["event"] == swim["event"] and s["race_day"] < latest]
        if before and swim["time"] < min(before):
            percent = (min(before) - swim["time"]) / min(before) * 100
            if best is None or percent > best["percent"]:
                swimmer = by_id[swim["swimmer"]]
                best = {"name": swimmer["name"], "group": swim_group(swim, by_id),
                        "event": swim["event"], "time": format_time(swim["time"]),
                        "percent": percent, "race_day": latest}
    return best


LANES = 6                        # until the pool is confirmed
LANE_ORDER = [3, 4, 2, 5, 1, 6]  # fastest swimmer of a heat first


def race_results(swimmers, swims, race_day):
    """One race day's results: for each group, each event in order, places and times."""
    by_id = {s["id"]: s for s in swimmers}
    pb_ids = find_pbs(swims)
    _records, record_ids = find_records(swimmers, swims)
    today = [s for s in swims if s["race_day"] == race_day and s["swimmer"] in by_id]
    groups = []
    for key, (name, icon, ages, events) in GROUPS.items():
        event_rows = []
        for event in events:
            swims_here = [s for s in today if s["event"] == event and swim_group(s, by_id) == key]
            if not swims_here:
                continue
            place_of = places({s["id"]: s["time"] for s in swims_here if not s["dq"]})
            rows = sorted(swims_here, key=lambda s: (s["dq"], s["time"]))
            event_rows.append({"event": event, "rows": [{
                "place": None if s["dq"] else place_of[s["id"]],
                "name": by_id[s["swimmer"]]["name"],
                "time": format_time(s["time"]),
                "dq": s["dq"],
                "pb": s["id"] in pb_ids,
                "record": s["id"] in record_ids,
                "points": 0 if s["dq"] else PLACE_POINTS.get(place_of[s["id"]], 0),
            } for s in rows]})
        if event_rows:
            groups.append({"key": key, "name": name, "icon": icon, "events": event_rows})
    return groups


# A group with fewer swimmers than this in an event swims with the next group up.
MIN_TO_RACE_ALONE = 3


def _seed(entries, swims, event):
    """(best time or None, name, icon, group name) for each (swimmer, group key), fastest first."""
    seeded = []
    for swimmer, key in entries:
        times = [s["time"] for s in swims if s["swimmer"] == swimmer["id"]
                 and s["event"] == event and not s["dq"]]
        seeded.append((min(times) if times else None, swimmer["name"], GROUPS[key][1], GROUPS[key][0]))
    seeded.sort(key=lambda t: (t[0] is None, t[0] or 0, t[1].lower()))
    return seeded


def heat_sheet(swimmers, swims, lanes=LANES):
    """Heats and lanes for every group and event, seeded by each swimmer's best time.

    Swimmers with no time yet are seeded slowest. The fastest swimmers race in
    the last heat, and the fastest in a heat gets a middle lane. If a group has
    only one or two swimmers in an event, they swim in mixed heats with the next
    older group that has that event (or the one before, if there is none), so
    nobody swims alone. Places and PBs still count in each swimmer's own group.
    """
    order = LANE_ORDER[:lanes] if lanes <= len(LANE_ORDER) else list(range(1, lanes + 1))
    members = {key: sorted((s for s in swimmers if s["group"] == key), key=lambda s: s["name"].lower())
               for key in GROUPS}
    keys = [k for k in GROUPS if members[k]]

    # For each event, decide which group's heats each group swims in. Small groups
    # join the next older group; one small group left at the end joins the block before.
    host = {}
    for event in {e for k in keys for e in GROUPS[k][3]}:
        blocks, current = [], []
        for k in (k for k in keys if event in GROUPS[k][3]):
            current.append(k)
            if len(members[k]) >= MIN_TO_RACE_ALONE:
                blocks.append(current)
                current = []
        if current:
            if blocks and len(current) == 1:   # one lonely group at the end joins the block before
                blocks[-1] += current
            else:
                blocks.append(current)
        for block in blocks:
            big = [k for k in block if len(members[k]) >= MIN_TO_RACE_ALONE]
            for k in block:
                host[(k, event)] = big[-1] if big else block[-1]

    groups = []
    for key in keys:
        name, icon, _ages, events = GROUPS[key]
        event_heats = []
        for event in events:
            if host[(key, event)] != key:
                other = GROUPS[host[(key, event)]]
                event_heats.append({"event": event, "heats": [], "joins": f"{other[1]} {other[0]}"})
                continue
            guests = [k for k in keys if k != key and host.get((k, event)) == key]
            entries = [(s, k) for k in [key] + guests for s in members[k]]
            seeded = _seed(entries, swims, event)
            heats = []
            for start in range(0, len(seeded), lanes):
                chunk = seeded[start:start + lanes]
                heats.append(sorted(({"lane": order[i], "name": n, "icon": ic, "group": g,
                                      "seed": format_time(t) if t is not None else "No time"}
                                     for i, (t, n, ic, g) in enumerate(chunk)), key=lambda r: r["lane"]))
            heats.reverse()  # slowest heat swims first
            event_heats.append({"event": event, "heats": heats,
                                "with": [f"{GROUPS[k][1]} {GROUPS[k][0]}" for k in guests]})
        groups.append({"key": key, "name": name, "icon": icon, "events": event_heats})
    return groups
