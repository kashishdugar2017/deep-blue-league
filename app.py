"""Deep Blue League website, version 0.

Public pages: the home page and one leaderboard page per age group.
Private pages: a form for adding swimmers and swims, behind one password.
"""

import datetime
import hmac
import os
import secrets
import time

from flask import Flask, abort, redirect, render_template, request, session, url_for

import league
from store import make_store

SEASON_ONE_START = datetime.date(2027, 2, 6)
MAX_WRONG_PASSWORDS = 5
LOCK_SECONDS = 60

# The quiz in front of the password. It is a doormat, not a lock: this repo
# is public, so anyone can read the answers. The password is the real lock.
QUIZ = [
    {"number": 1, "question": "Where is this website hosted?", "answer": "a",
     "choices": [("a", "Google Cloud Run"), ("b", "Render"), ("c", "GitHub Pages")]},
    {"number": 2, "question": "Which pull request added the Admin button?", "answer": "b",
     "choices": [("a", "Number 2"), ("b", "Number 4"), ("c", "Number 7")]},
    {"number": 3, "question": "Which creature is the youngest age group?", "answer": "c",
     "choices": [("a", "Whales"), ("b", "Dolphins"), ("c", "Fish")]},
]


def create_app(store=None):
    app = Flask(__name__)
    # The secret key and the form password come from the environment.
    # They are never written in the code or the repo.
    app.secret_key = os.environ.get("DBL_SECRET_KEY") or secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    app.config["STORE"] = store or make_store()
    app.jinja_env.globals["GROUPS"] = league.GROUPS

    def db():
        return app.config["STORE"]

    def next_race_day(today=None):
        """Races are every other Saturday, counting from the first race day."""
        today = today or datetime.date.today()
        if today <= SEASON_ONE_START:
            return SEASON_ONE_START
        gap = (today - SEASON_ONE_START).days
        fortnights = -(-gap // league.RACE_EVERY_DAYS)  # round up
        return SEASON_ONE_START + datetime.timedelta(days=fortnights * league.RACE_EVERY_DAYS)

    app.config["NEXT_RACE_DAY"] = next_race_day

    def current_season(swims):
        if swims:
            return league.season_of(max(s["race_day"] for s in swims))
        return league.season_of(next_race_day().isoformat())

    # ---------- public pages ----------

    @app.get("/")
    def home():
        race = next_race_day()
        return render_template("home.html", next_race=race,
                               league_season_one=league.season_of(race.isoformat()) == "2027-02")

    @app.get("/group/<group>")
    def group(group):
        if group not in league.GROUPS:
            abort(404)
        swims = db().swims()
        season = current_season(swims)
        page = league.group_page(group, db().swimmers(), swims, season)
        name, icon, ages, events = league.GROUPS[group]
        return render_template("group.html", key=group, name=name, icon=icon, ages=ages,
                               events=events, page=page, season=league.season_name(season))

    @app.get("/records")
    def records():
        swims = db().swims()
        season = current_season(swims)
        return render_template("records.html",
                               groups=league.records_page(db().swimmers(), swims, season),
                               started=season >= league.RECORDS_START)

    @app.get("/about")
    def about():
        finder = [{"youngest": youngest, "name": league.GROUPS[key][0], "icon": league.GROUPS[key][1],
                   "ages": league.GROUPS[key][2], "events": league.GROUPS[key][3], "races_at": races_at,
                   "page": url_for("group", group=key)}
                  for youngest, key, races_at in league.GROUP_AGES]
        return render_template("about.html", finder=finder)

    @app.get("/packing-list")
    def packing():
        return render_template("packing.html")

    @app.get("/rules")
    def rules():
        return render_template("rules.html")

    @app.get("/fun")
    def fun():
        return render_template("fun.html")

    # ---------- the private form ----------

    def password():
        return os.environ.get("DBL_ADMIN_PASSWORD", "")

    wrong_tries = {}  # visitor address -> times of recent wrong passwords

    def visitor():
        return request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[0].strip()

    def locked_out():
        recent = [t for t in wrong_tries.get(visitor(), []) if time.time() - t < LOCK_SECONDS]
        wrong_tries[visitor()] = recent
        return len(recent) >= MAX_WRONG_PASSWORDS

    def signed_in():
        return session.get("admin") is True

    def check_token():
        sent = request.form.get("token", "")
        if not hmac.compare_digest(sent, session.get("token", "")):
            abort(400)

    @app.route("/admin/quiz", methods=["GET", "POST"])
    def quiz():
        error = None
        if request.method == "POST":
            if locked_out():
                return render_template("quiz.html", quiz=QUIZ, error="Too many wrong tries. Wait a minute and try again."), 429
            if all(request.form.get(f"q{q['number']}") == q["answer"] for q in QUIZ):
                session["quiz"] = True
                return redirect(url_for("login"))
            wrong_tries.setdefault(visitor(), []).append(time.time())
            error = "Not quite. Try again."
        return render_template("quiz.html", quiz=QUIZ, error=error)

    @app.route("/admin/login", methods=["GET", "POST"])
    def login():
        if not password():
            return render_template("login.html", error="The form is switched off: no password is set."), 503
        if session.get("quiz") is not True:
            return redirect(url_for("quiz"))
        error = None
        if request.method == "POST":
            if locked_out():
                return render_template("login.html", error="Too many wrong tries. Wait a minute and try again."), 429
            if hmac.compare_digest(request.form.get("password", "").encode(), password().encode()):
                wrong_tries.pop(visitor(), None)
                session.clear()
                session["admin"] = True
                session["token"] = secrets.token_hex(16)
                return redirect(url_for("admin"))
            wrong_tries.setdefault(visitor(), []).append(time.time())
            error = "That is not the password."
        return render_template("login.html", error=error)

    @app.post("/admin/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    @app.get("/admin")
    def admin():
        if not signed_in():
            return redirect(url_for("login"))
        swimmers = sorted(db().swimmers(), key=lambda s: (s["group"], s["name"]))
        for s in swimmers:
            s["old_group"] = s["group"] not in league.GROUPS
        names = {s["id"]: s for s in swimmers}
        recent = sorted(db().swims(), key=lambda s: (s["race_day"], s["id"]), reverse=True)[:30]
        for swim in recent:
            swim["shown"] = league.format_time(swim["time"])
            swim["name"] = names.get(swim["swimmer"], {}).get("name", "?")
        return render_template("admin.html", swimmers=swimmers, recent=recent,
                               today=next_race_day().isoformat(), token=session["token"],
                               message=request.args.get("message"), error=request.args.get("error"))

    def back(**words):
        return redirect(url_for("admin", **words))

    @app.post("/admin/swimmer")
    def add_swimmer():
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        name = " ".join(request.form.get("name", "").split())[:30]
        group_key = request.form.get("group", "")
        if not name or group_key not in league.GROUPS:
            return back(error="A swimmer needs a name and an age group.")
        same = [s for s in db().swimmers() if s["group"] == group_key and s["name"].lower() == name.lower()]
        if same:
            return back(error=f"There is already a {name} in that group. Pick a nickname.")
        db().add_swimmer({"name": name, "group": group_key, "paid": True,
                          "joined": datetime.date.today().isoformat()})
        return back(message=f"Added {name}.")

    @app.post("/admin/swim")
    def add_swim():
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        swimmer = next((s for s in db().swimmers() if s["id"] == request.form.get("swimmer")), None)
        if swimmer is None:
            return back(error="Pick a swimmer.")
        event = request.form.get("event", "")
        if event not in league.GROUPS[swimmer["group"]][3]:
            return back(error=f"{swimmer['name']}'s group does not swim that event.")
        try:
            race_day = datetime.date.fromisoformat(request.form.get("race_day", "")).isoformat()
            time = league.parse_time(request.form.get("time", ""))
        except ValueError:
            return back(error="Check the date and the time. Times look like 23.41 or 2:08.44.")
        db().add_swim({"swimmer": swimmer["id"], "race_day": race_day, "event": event,
                       "group": swimmer["group"], "time": time, "dq": request.form.get("dq") == "yes"})
        return back(message=f"Saved {swimmer['name']}, {event}, {league.format_time(time)}.")

    @app.post("/admin/swimmer/<swimmer_id>/edit")
    def edit_swimmer(swimmer_id):
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        swimmers = db().swimmers()
        swimmer = next((s for s in swimmers if s["id"] == swimmer_id), None)
        if swimmer is None:
            return back(error="That swimmer is not in the list.")
        name = " ".join(request.form.get("name", "").split())[:30]
        group_key = request.form.get("group", "")
        if not name or group_key not in league.GROUPS:
            return back(error="A swimmer needs a name and an age group.")
        same = [s for s in swimmers if s["id"] != swimmer_id and s["group"] == group_key
                and s["name"].lower() == name.lower()]
        if same:
            return back(error=f"There is already a {name} in that group. Pick a nickname.")
        db().update_swimmer(swimmer_id, {"name": name, "group": group_key,
                                         "paid": True})
        return back(message=f"Saved {name}.")

    @app.post("/admin/swimmer/<swimmer_id>/delete")
    def delete_swimmer(swimmer_id):
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        swimmer = next((s for s in db().swimmers() if s["id"] == swimmer_id), None)
        if swimmer is None:
            return back(error="That swimmer is not in the list.")
        db().delete_swimmer(swimmer_id)
        return back(message=f"Deleted {swimmer['name']} and all their swims.")

    @app.post("/admin/swim/<swim_id>/delete")
    def delete_swim(swim_id):
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        db().delete_swim(swim_id)
        return back(message="Swim deleted.")

    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=8080)
