"""Deep Blue League website, version 0.

Public pages: the home page and one leaderboard page per age group.
Private pages: a form for adding swimmers and swims, behind one password.
"""

import datetime
import hmac
import json
import os
import secrets
import time

from flask import Flask, abort, redirect, render_template, request, session, url_for

import league
import payments
import upi
from store import make_store

SEASON_ONE_START = datetime.date(2027, 2, 6)
MAX_WRONG_PASSWORDS = 5
LOCK_SECONDS = 60
MAX_PER_GROUP = 12
MAX_SIGNUPS_PER_HOUR = 5     # from one visitor, to stop spam
MAX_WAITING_SIGNUPS = 300
CERTIFICATE_TITLES = {"pb": "PERSONAL BEST", "record": "LEAGUE RECORD",
                      "improved": "MOST IMPROVED", "most-pbs": "MOST PBs BROKEN"}
HELPER_JOBS = {  # key: (job, how many are needed each race day)
    "starter": ("Starter", 1),
    "lane-timer": ("Lane timer", league.LANES),
    "clerk": ("Clerk of course", 1),
    "bell": ("PB bell ringer (a swimmer)", 1),
}
MAX_SENDS_PER_HOUR = 5       # helper offers and survey answers, from one visitor
MAX_STORED = 500             # helper offers or survey answers kept at once
AGES = list(range(7, 18))    # 7 to 17, then "18 or older"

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

    def race_days_to_pick(today=None):
        """Every league race day from Season 1 until ten weeks after the next one."""
        last = next_race_day(today) + datetime.timedelta(days=70)
        days, day = [], SEASON_ONE_START
        while day <= last:
            days.append(day)
            day += datetime.timedelta(days=league.RACE_EVERY_DAYS)
        return days

    def is_race_day(day):
        gap = (day - SEASON_ONE_START).days
        return gap >= 0 and gap % league.RACE_EVERY_DAYS == 0

    def current_season(swims):
        if swims:
            return league.season_of(max(s["race_day"] for s in swims))
        return league.season_of(next_race_day().isoformat())

    # ---------- public pages ----------

    def race_days_between(first, last):
        days, day = [], SEASON_ONE_START
        while day <= last:
            if day >= first:
                days.append(day)
            day += datetime.timedelta(days=league.RACE_EVERY_DAYS)
        return days

    @app.get("/")
    def home():
        today = datetime.date.today()
        race = next_race_day()
        swimmers = db().swimmers()
        star = league.swimmer_of_the_day(swimmers, db().swims())
        taken = {key: sum(1 for s in swimmers if s["group"] == key) for key in league.GROUPS}
        return render_template("home.html", next_race=race, days_to_go=(race - today).days,
                               taken=taken, max_per_group=MAX_PER_GROUP,
                               star=star, star_day=datetime.date.fromisoformat(star["race_day"]) if star else None,
                               league_season_one=league.season_of(race.isoformat()) == "2027-02")

    @app.get("/calendar")
    def calendar():
        today = datetime.date.today()
        race = next_race_day()
        days = race_days_between(SEASON_ONE_START, race + datetime.timedelta(days=200))
        seasons = []
        for day in days:
            season = league.season_of(day.isoformat())
            if season < league.season_of(race.isoformat()):
                continue
            if not seasons or seasons[-1]["season"] != season:
                if len(seasons) == 2:
                    break
                seasons.append({"season": season, "name": league.season_name(season), "days": []})
            seasons[-1]["days"].append({"day": day, "done": day < today, "next": day == race})
        return render_template("calendar.html", seasons=seasons)

    @app.get("/group/<group>")
    def group(group):
        if group not in league.GROUPS:
            abort(404)
        swims = db().swims()
        season = current_season(swims)
        swimmers = db().swimmers()
        page = league.group_page(group, swimmers, swims, season)
        certs = [c for c in league.certificates(swimmers, swims, season) if c["group"] == group]
        name, icon, ages, events = league.GROUPS[group]
        return render_template("group.html", key=group, name=name, icon=icon, ages=ages,
                               events=events, page=page, season=league.season_name(season),
                               certs=certs, titles=CERTIFICATE_TITLES)

    @app.get("/records")
    def records():
        swims = db().swims()
        season = current_season(swims)
        groups = league.records_page(db().swimmers(), swims, season)
        for_check = {g["key"]: [{"event": r["event"], "hundredths": r["hundredths"], "name": r["name"]}
                                for r in g["rows"]] for g in groups}
        return render_template("records.html", groups=groups, for_check=for_check,
                               started=season >= league.RECORDS_START)

    # ---------- signing up ----------

    signup_times = {}  # visitor address -> times of recent sign-ups

    def join_token():
        if "join_token" not in session:
            session["join_token"] = secrets.token_hex(16)
        return session["join_token"]

    def join_page(error=None, form=None, status=200):
        return render_template("join.html", ages=AGES, token=join_token(), error=error,
                               pay_online=payments.switched_on(),
                               form=form or {}, first_race=SEASON_ONE_START), status

    @app.get("/join")
    def join():
        return join_page()

    @app.post("/join")
    def send_join():
        if not hmac.compare_digest(request.form.get("token", ""), session.get("join_token", "")):
            abort(400)
        form = request.form
        if form.get("website"):          # a hidden box only robots fill in
            return redirect(url_for("home"))
        recent = [t for t in signup_times.get(visitor(), []) if time.time() - t < 3600]
        signup_times[visitor()] = recent
        if len(recent) >= MAX_SIGNUPS_PER_HOUR or len(db().signups()) >= MAX_WAITING_SIGNUPS:
            return join_page("Too many sign-ups just now. Please call us instead.", form, 429)

        name = " ".join(form.get("name", "").split())[:30]
        parent = " ".join(form.get("parent", "").split())[:30]
        phone = form.get("phone", "").strip()[:20]
        digits = "".join(c for c in phone if c.isdigit())
        try:
            age = int(form.get("age", ""))
        except ValueError:
            age = 0
        group_key = league.group_for_age(age)
        if not name or not parent:
            return join_page("Please write the swimmer's first name and who we should call.", form)
        if group_key is None:
            return join_page("Please pick the swimmer's age. The league starts at 7.", form)
        if not 10 <= len(digits) <= 13 or any(c not in "+0123456789 -" for c in phone):
            return join_page("Please check the phone number.", form)
        if form.get("double") != "yes" or form.get("fee") != "yes" or form.get("safety") != "yes":
            return join_page("Please tick the first three boxes at the bottom.", form)
        if sum(1 for s in db().swimmers() if s["group"] == group_key) >= MAX_PER_GROUP:
            return join_page(f"Sorry, the {league.GROUPS[group_key][0]} are full this season. Call us to go on the waiting list.", form)

        signup_times[visitor()].append(time.time())
        signup = db().add_signup({"name": name, "age": age, "group": group_key, "parent": parent,
                                  "phone": phone, "sent": datetime.date.today().isoformat(),
                                  "safety_agreed": True, "photos": form.get("photos") == "yes"})
        name_of_group, icon, _ages, _events = league.GROUPS[group_key]
        def pay_later():
            """No Razorpay: show the UPI QR if there is one, or say we'll call."""
            link = upi.pay_link(name) if upi.upi_id() else None
            return render_template("joined.html", name=name, parent=parent,
                                   group=name_of_group, icon=icon, paid=False, upi_link=link,
                                   upi_qr=upi.qr_svg(link) if link else None)

        if not payments.switched_on():
            return pay_later()
        try:
            order_id = payments.create_order(signup["id"], {"signup": signup["id"], "swimmer": name})
        except Exception:
            return pay_later()
        db().update_signup(signup["id"], {"order": order_id})
        return render_template("pay.html", name=name, parent=parent, phone=phone,
                               group=name_of_group, icon=icon, order_id=order_id,
                               key_id=payments.key_id(), amount=payments.FEE_PAISE,
                               token=join_token())

    def let_in(order_id):
        """Turns a paid sign-up into a swimmer. Safe to call twice for one payment."""
        if any(s.get("order") == order_id for s in db().swimmers()):
            return "already"
        signup = next((s for s in db().signups() if s.get("order") == order_id), None)
        if signup is None:
            return None
        name = signup["name"]
        if any(s["group"] == signup["group"] and s["name"].lower() == name.lower() for s in db().swimmers()):
            name = f"{name} {signup['parent'][:1].upper()}."   # two of the same name in a group
        db().add_swimmer({"name": name, "group": signup["group"], "order": order_id,
                          "photos": signup.get("photos", False),
                          "joined": datetime.date.today().isoformat()})
        db().delete_signup(signup["id"])
        return signup

    @app.post("/join/paid")
    def join_paid():
        if not hmac.compare_digest(request.form.get("token", ""), session.get("join_token", "")):
            abort(400)
        order_id = request.form.get("razorpay_order_id", "")
        if not payments.payment_is_real(order_id, request.form.get("razorpay_payment_id", ""),
                                        request.form.get("razorpay_signature", "")):
            abort(400)
        let_in(order_id)
        swimmer = next((s for s in db().swimmers() if s.get("order") == order_id), None)
        if swimmer is None or swimmer["group"] not in league.GROUPS:
            return render_template("joined.html", paid=True, name=None)
        name_of_group, icon, _ages, _events = league.GROUPS[swimmer["group"]]
        return render_template("joined.html", name=swimmer["name"], group=name_of_group,
                               icon=icon, paid=True)

    @app.post("/razorpay/webhook")
    def razorpay_webhook():
        raw = request.get_data()
        if not payments.webhook_is_real(raw, request.headers.get("X-Razorpay-Signature", "")):
            abort(400)
        try:
            event = json.loads(raw)
        except ValueError:
            abort(400)
        if event.get("event") in ("order.paid", "payment.captured"):
            payment = event.get("payload", {}).get("payment", {}).get("entity", {})
            if payment.get("order_id"):
                let_in(payment["order_id"])
        return "ok"

    # ---------- helping and the survey ----------

    send_times = {}  # (form, visitor address) -> times of recent sends

    def form_token():
        if "form_token" not in session:
            session["form_token"] = secrets.token_hex(16)
        return session["form_token"]

    def form_ok(kind):
        """Checks the token and the spam limits. Returns None if fine, or why not."""
        if not hmac.compare_digest(request.form.get("token", ""), session.get("form_token", "")):
            abort(400)
        if request.form.get("website"):
            return "robot"
        key = (kind, visitor())
        send_times[key] = [t for t in send_times.get(key, []) if time.time() - t < 3600]
        if len(send_times[key]) >= MAX_SENDS_PER_HOUR or len(db().items(kind)) >= MAX_STORED:
            return "Too many just now. Please try again later."
        return None

    def sent(kind):
        send_times[(kind, visitor())].append(time.time())

    def upcoming_race_days():
        today = datetime.date.today()
        return [d for d in race_days_to_pick() if d >= today]

    def help_page(error=None, form=None, thanks=None, status=200):
        race = next_race_day()
        offers = [h for h in db().items("helpers") if h["race_day"] == race.isoformat()]
        filled = {key: (job, need, sum(1 for h in offers if h["job"] == key))
                  for key, (job, need) in HELPER_JOBS.items()}
        return render_template("help.html", jobs=HELPER_JOBS, filled=filled, race=race,
                               days=upcoming_race_days(), token=form_token(), error=error,
                               form=form or {}, thanks=thanks), status

    @app.get("/help")
    def helping():
        return help_page()

    @app.post("/help")
    def send_help():
        problem = form_ok("helpers")
        form = request.form
        if problem == "robot":
            return redirect(url_for("home"))
        if problem:
            return help_page(problem, form, status=429)
        name = " ".join(form.get("name", "").split())[:30]
        phone = form.get("phone", "").strip()[:20]
        digits = "".join(c for c in phone if c.isdigit())
        job = form.get("job", "")
        race_day = form.get("race_day", "")
        if not name:
            return help_page("Please write your first name.", form)
        if not 10 <= len(digits) <= 13 or any(c not in "+0123456789 -" for c in phone):
            return help_page("Please check the phone number.", form)
        if job not in HELPER_JOBS:
            return help_page("Please pick a job.", form)
        if race_day not in {d.isoformat() for d in upcoming_race_days()}:
            return help_page("Please pick a race day.", form)
        sent("helpers")
        db().add_item("helpers", {"name": name, "phone": phone, "job": job, "race_day": race_day,
                                  "sent": datetime.date.today().isoformat()})
        day = datetime.date.fromisoformat(race_day).strftime("%A %-d %B")
        return help_page(thanks=f"Thank you, {name}! You are down as {HELPER_JOBS[job][0].split(' (')[0].lower()} on {day}.")

    SURVEY_FACES = {"1": "😞", "2": "🙁", "3": "😐", "4": "🙂", "5": "🤩"}
    SURVEY_AGAIN = {"yes": "Yes", "maybe": "Maybe", "no": "No"}

    @app.get("/survey")
    def survey():
        return render_template("survey.html", faces=SURVEY_FACES, again=SURVEY_AGAIN,
                               token=form_token(), error=None, done=False)

    @app.post("/survey")
    def send_survey():
        problem = form_ok("surveys")
        form = request.form
        if problem == "robot":
            return redirect(url_for("home"))
        def page(error=None, done=False, status=200):
            return render_template("survey.html", faces=SURVEY_FACES, again=SURVEY_AGAIN,
                                   token=form_token(), error=error, done=done), status
        if problem:
            return page(problem, status=429)
        if form.get("rating") not in SURVEY_FACES or form.get("again") not in SURVEY_AGAIN:
            return page("Please pick a face and answer the last question.")
        group = form.get("group", "")
        sent("surveys")
        db().add_item("surveys", {
            "rating": int(form["rating"]), "again": form["again"],
            "group": group if group in league.GROUPS or group == "helper" else "",
            "best": " ".join(form.get("best", "").split())[:300],
            "change": " ".join(form.get("change", "").split())[:300],
            "sent": datetime.date.today().isoformat()})
        return page(done=True)

    @app.get("/results")
    def results_list():
        days = sorted({s["race_day"] for s in db().swims()}, reverse=True)
        return render_template("results_list.html",
                               days=[datetime.date.fromisoformat(d) for d in days])

    @app.get("/results/<race_day>")
    def results(race_day):
        try:
            day = datetime.date.fromisoformat(race_day)
        except ValueError:
            abort(404)
        groups = league.race_results(db().swimmers(), db().swims(), day.isoformat())
        if not groups:
            abort(404)
        return render_template("results.html", day=day, groups=groups)

    @app.get("/heats")
    def heats():
        return render_template("heats.html", day=next_race_day(), lanes=league.LANES,
                               groups=league.heat_sheet(db().swimmers(), db().swims()))

    @app.get("/heats/lanes")
    def lane_sheets():
        """One sheet per lane: every race in that lane, in race order."""
        groups = league.heat_sheet(db().swimmers(), db().swims())
        order = league.LANE_ORDER[:league.LANES]
        lanes = {lane: [] for lane in sorted(order)}
        for group in groups:
            for ev in group["events"]:
                for number, heat in enumerate(ev["heats"], start=1):
                    for row in heat:
                        lanes[row["lane"]].append({"icon": group["icon"], "group": group["name"],
                                                   "event": ev["event"], "heat": number,
                                                   "heats": len(ev["heats"]), "name": row["name"]})
        return render_template("lane_sheets.html", lanes=lanes, day=next_race_day())

    @app.get("/fun/splash")
    def splash_game():
        return render_template("splash.html")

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
        signups = sorted(db().signups(), key=lambda s: (s["sent"], s["id"]))
        helpers = sorted(db().items("helpers"), key=lambda h: (h["race_day"], h["job"], h["name"]))
        answers = sorted(db().items("surveys"), key=lambda a: (a["sent"], a["id"]), reverse=True)
        summary = None
        if answers:
            summary = {"count": len(answers),
                       "average": sum(a["rating"] for a in answers) / len(answers),
                       "again": {k: sum(1 for a in answers if a["again"] == k) for k in SURVEY_AGAIN}}
        return render_template("admin.html", swimmers=swimmers, recent=recent, signups=signups,
                               helpers=helpers, jobs=HELPER_JOBS, answers=answers[:50], summary=summary,
                               faces=SURVEY_FACES, again_names=SURVEY_AGAIN,
                               race_days=race_days_to_pick(), today=next_race_day().isoformat(), token=session["token"],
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
        db().add_swimmer({"name": name, "group": group_key,
                          "joined": datetime.date.today().isoformat()})
        return back(message=f"Added {name}.")

    @app.post("/admin/signup/<signup_id>/add")
    def accept_signup(signup_id):
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        signup = next((s for s in db().signups() if s["id"] == signup_id), None)
        if signup is None:
            return back(error="That sign-up is gone.")
        name = " ".join(request.form.get("name", signup["name"]).split())[:30]
        same = [s for s in db().swimmers() if s["group"] == signup["group"] and s["name"].lower() == name.lower()]
        if not name or same:
            return back(error=f"There is already a {name} in that group. Change the name to a nickname first.")
        db().add_swimmer({"name": name, "group": signup["group"],
                          "photos": signup.get("photos", False),
                          "joined": datetime.date.today().isoformat()})
        db().delete_signup(signup_id)
        return back(message=f"{name} has paid and is in the league.")

    @app.post("/admin/signup/<signup_id>/delete")
    def delete_signup(signup_id):
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        db().delete_signup(signup_id)
        return back(message="Sign-up removed.")

    def season_certificates():
        swims = db().swims()
        season = current_season(swims)
        return season, league.certificates(db().swimmers(), swims, season)

    @app.get("/certificate/<kind>/<key>")
    def certificate(kind, key):
        season, found = season_certificates()
        cert = next((c for c in found if c["kind"] == kind and c["key"] == key), None)
        if cert is None:
            abort(404)
        name, icon, ages, _events = league.GROUPS.get(cert["group"], ("", "🌊", "", []))
        day = datetime.date.fromisoformat(cert["race_day"]) if cert.get("race_day") else None
        return render_template("certificate.html", cert=cert, title=CERTIFICATE_TITLES[kind],
                               group=name, icon=icon, day=day, season=league.season_name(season))

    @app.post("/admin/<kind>/<item_id>/remove")
    def remove_item(kind, item_id):
        if not signed_in():
            return redirect(url_for("login"))
        check_token()
        if kind not in ("helpers", "surveys"):
            abort(404)
        db().delete_item(kind, item_id)
        return back(message="Removed.")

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
            day = datetime.date.fromisoformat(request.form.get("race_day", ""))
            time = league.parse_time(request.form.get("time", ""))
        except ValueError:
            return back(error="Check the date and the time. Times look like 23.41 or 2:08.44.")
        if not is_race_day(day):
            return back(error="Pick one of the league's race days.")
        race_day = day.isoformat()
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
        db().update_swimmer(swimmer_id, {"name": name, "group": group_key})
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
