"""The pages open, and the form stays shut without the password."""
import re

import pytest

from app import create_app
from store import LocalStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DBL_ADMIN_PASSWORD", "test-password")
    app = create_app(LocalStore(str(tmp_path / "data.json")))
    app.config["TESTING"] = True
    return app.test_client()


def token(client):
    with client.session_transaction() as session:
        return session["token"]


RIGHT_ANSWERS = {"q1": "a", "q2": "b", "q3": "c"}  # Cloud Run, number 4, Fish


def pass_quiz(client):
    return client.post("/admin/quiz", data=RIGHT_ANSWERS)


def sign_in(client):
    pass_quiz(client)
    return client.post("/admin/login", data={"password": "test-password"})


def test_public_pages_open(client):
    assert client.get("/").status_code == 200
    for group in ["fish", "dolphins", "sharks", "whales"]:
        assert client.get(f"/group/{group}").status_code == 200
    assert client.get("/group/mermaids").status_code == 404
    assert client.get("/group/little-fish").status_code == 404


def test_form_needs_the_password(client):
    assert client.get("/admin").status_code == 302
    assert client.post("/admin/swimmer", data={"name": "X", "group": "dolphins"}).status_code == 302
    pass_quiz(client)
    assert b"not the password" in client.post("/admin/login", data={"password": "wrong"}).data
    assert client.get("/admin").status_code == 302


def test_form_is_off_when_no_password_is_set(client, monkeypatch):
    monkeypatch.delenv("DBL_ADMIN_PASSWORD")
    assert client.post("/admin/login", data={"password": ""}).status_code == 503


def test_add_a_swimmer_and_a_swim(client):
    assert sign_in(client).status_code == 302
    client.post("/admin/swimmer", data={"name": "Splash", "group": "dolphins", "token": token(client)})
    page = client.get("/admin").get_data(as_text=True)
    swimmer_id = re.search(r'/admin/swimmer/(\w+)/edit', page).group(1)
    client.post("/admin/swim", data={"swimmer": swimmer_id, "race_day": "2027-02-06", "event": "25 m free",
                                     "time": "23.41", "dq": "no", "token": token(client)})
    dolphins = client.get("/group/dolphins").get_data(as_text=True)
    assert "Splash" in dolphins and "23.41" in dolphins


def test_same_name_twice_in_a_group_is_refused(client):
    sign_in(client)
    for _ in range(2):
        reply = client.post("/admin/swimmer", data={"name": "Splash", "group": "dolphins",
                                                    "token": token(client)}, follow_redirects=True)
    assert "Pick a nickname" in reply.get_data(as_text=True)


def test_wrong_event_and_missing_token_are_refused(client):
    sign_in(client)
    client.post("/admin/swimmer", data={"name": "Pebble", "group": "fish", "token": token(client)})
    page = client.get("/admin").get_data(as_text=True)
    swimmer_id = re.search(r'/admin/swimmer/(\w+)/edit', page).group(1)
    reply = client.post("/admin/swim", data={"swimmer": swimmer_id, "race_day": "2027-02-06", "event": "100 m IM",
                                             "time": "23.41", "token": token(client)}, follow_redirects=True)
    assert "does not swim that event" in reply.get_data(as_text=True)
    assert client.post("/admin/swimmer", data={"name": "Sneaky", "group": "fish"}).status_code == 400


def test_delete_a_swimmer_removes_their_swims_too(client):
    sign_in(client)
    client.post("/admin/swimmer", data={"name": "Splash", "group": "dolphins", "token": token(client)})
    page = client.get("/admin").get_data(as_text=True)
    swimmer_id = re.search(r'/admin/swimmer/(\w+)/edit', page).group(1)
    client.post("/admin/swim", data={"swimmer": swimmer_id, "race_day": "2027-02-06", "event": "25 m free",
                                     "time": "23.41", "dq": "no", "token": token(client)})
    assert "Splash" in client.get("/group/dolphins").get_data(as_text=True)
    assert client.post(f"/admin/swimmer/{swimmer_id}/delete", data={}).status_code == 400   # no token
    reply = client.post(f"/admin/swimmer/{swimmer_id}/delete", data={"token": token(client)}, follow_redirects=True)
    assert "Deleted Splash" in reply.get_data(as_text=True)
    dolphins = client.get("/group/dolphins").get_data(as_text=True)
    assert "Splash" not in dolphins and "23.41" not in dolphins


def test_deleting_needs_the_password(client):
    assert client.post("/admin/swimmer/anything/delete").status_code == 302


def test_edit_a_swimmer(client):
    sign_in(client)
    client.post("/admin/swimmer", data={"name": "Splash", "group": "dolphins", "token": token(client)})
    client.post("/admin/swimmer", data={"name": "Wave", "group": "sharks", "token": token(client)})
    page = client.get("/admin").get_data(as_text=True)
    swimmer_id = re.search(r'form="edit-(\w+)" name="name" value="Splash"', page).group(1)
    # move Splash up to the Sharks
    reply = client.post(f"/admin/swimmer/{swimmer_id}/edit", follow_redirects=True,
                        data={"name": "Splash", "group": "sharks", "token": token(client)})
    assert "Saved Splash" in reply.get_data(as_text=True)
    assert "Splash" in client.get("/group/sharks").get_data(as_text=True)
    assert "Splash" not in client.get("/group/dolphins").get_data(as_text=True)
    # a name already used in the new group is refused
    reply = client.post(f"/admin/swimmer/{swimmer_id}/edit", follow_redirects=True,
                        data={"name": "wave", "group": "sharks", "token": token(client)})
    assert "Pick a nickname" in reply.get_data(as_text=True)
    # and it needs the token and the password
    assert client.post(f"/admin/swimmer/{swimmer_id}/edit", data={"name": "X", "group": "dolphins"}).status_code == 400
    client.post("/admin/logout")
    assert client.post(f"/admin/swimmer/{swimmer_id}/edit", data={"name": "X", "group": "dolphins"}).status_code == 302


def test_home_page_has_an_admin_button(client):
    assert 'href="/admin"' in client.get("/").get_data(as_text=True)


def test_too_many_wrong_passwords_locks_the_form_for_a_while(client):
    pass_quiz(client)
    for _ in range(5):
        assert client.post("/admin/login", data={"password": "wrong"}).status_code == 200
    reply = client.post("/admin/login", data={"password": "wrong"})
    assert reply.status_code == 429 and b"Too many wrong tries" in reply.data
    # even the right password has to wait
    assert client.post("/admin/login", data={"password": "test-password"}).status_code == 429


def test_packing_rules_and_fun_pages_open_from_the_home_page(client):
    home = client.get("/").get_data(as_text=True)
    for address, words in [("/packing-list", "PACKING LIST"), ("/rules", "ROLES ON RACE DAY"), ("/fun", "The PB bell")]:
        assert f'href="{address}"' in home
        page = client.get(address)
        assert page.status_code == 200 and words in page.get_data(as_text=True)


def test_quiz_comes_before_the_password(client):
    # the password page will not open until the quiz is passed
    assert client.get("/admin/login").headers["Location"].endswith("/admin/quiz")
    assert client.post("/admin/login", data={"password": "test-password"}).headers["Location"].endswith("/admin/quiz")
    assert client.get("/admin").status_code == 302
    # one wrong answer is not enough
    reply = client.post("/admin/quiz", data={"q1": "a", "q2": "b", "q3": "a"})
    assert b"Not quite" in reply.data
    assert client.get("/admin/login").status_code == 302
    # all three right opens the password page, and the password is still needed
    assert pass_quiz(client).headers["Location"].endswith("/admin/login")
    assert client.get("/admin/login").status_code == 200
    assert client.get("/admin").status_code == 302


def test_guessing_the_quiz_is_limited_too(client):
    for _ in range(5):
        client.post("/admin/quiz", data={"q1": "c", "q2": "c", "q3": "a"})
    assert client.post("/admin/quiz", data=RIGHT_ANSWERS).status_code == 429


def test_packing_list_has_eleven_things_to_tick(client):
    page = client.get("/packing-list").get_data(as_text=True)
    assert page.count('type="checkbox"') == 11
    assert "Spare clothes" in page and "Fresh undies" in page and "salty" in page
    assert "lunch" not in page.lower() and "Mug cake" not in page
    assert "Untick all" in page


def test_no_eating_in_the_pool_area(client):
    for url in ("/packing-list", "/rules"):
        page = client.get(url).get_data(as_text=True)
        assert "No eating in the pool area" in page
        assert "lacto" not in page


def test_no_cheer_cards(client):
    for url in ("/fun", "/about", "/rules"):
        assert "heer card" not in client.get(url).get_data(as_text=True)


def test_about_page_opens_from_the_home_page(client):
    assert 'href="/about"' in client.get("/").get_data(as_text=True)
    page = client.get("/about")
    assert page.status_code == 200
    words = page.get_data(as_text=True)
    assert "How a Saturday works" in words and "Questions people ask" in words
    assert "Which group am I?" in words and words.count("<details") == 9
    assert "without having to travel" in words
    assert "double its distance" in words
    assert "double its distance" in client.get("/rules").get_data(as_text=True)


def test_there_is_no_free_trial(client):
    for address in ["/", "/about", "/rules"]:
        assert "free trial" not in client.get(address).get_data(as_text=True).replace("There is no free trial", "")
    sign_in(client)
    assert "Free trial" not in client.get("/admin").get_data(as_text=True)
    # a new swimmer scores points straight away
    client.post("/admin/swimmer", data={"name": "Splash", "group": "dolphins", "token": token(client)})
    page = client.get("/admin").get_data(as_text=True)
    swimmer_id = re.search(r'/admin/swimmer/(\w+)/edit', page).group(1)
    client.post("/admin/swim", data={"swimmer": swimmer_id, "race_day": "2027-02-06", "event": "25 m free",
                                     "time": "23.41", "dq": "no", "token": token(client)})
    assert '<td class="n pts">5</td>' in client.get("/group/dolphins").get_data(as_text=True)


def test_kit_comes_when_you_join(client):
    assert "A waterproof Surge 🌊 sticker when you join" in client.get("/").get_data(as_text=True)
    assert "Race well" not in client.get("/").get_data(as_text=True)
    assert "Season 2" not in client.get("/rules").get_data(as_text=True).replace("Records start in Season 2", "")


def test_races_are_every_other_saturday(client):
    import datetime
    next_race = client.application.config["NEXT_RACE_DAY"]
    day = datetime.date
    assert next_race(day(2026, 12, 8)) == day(2027, 2, 6)
    assert next_race(day(2027, 2, 6)) == day(2027, 2, 6)
    assert next_race(day(2027, 2, 7)) == day(2027, 2, 20)
    assert next_race(day(2027, 2, 13)) == day(2027, 2, 20)
    assert next_race(day(2027, 2, 21)) == day(2027, 3, 6)
    for date in [next_race(day(2027, 3, n)) for n in range(1, 31)]:
        assert date.weekday() == 5


def test_home_page_shows_papas_number_and_two_month_seasons(client):
    home = client.get("/").get_data(as_text=True)
    assert 'href="tel:+916282937143"' in home
    assert "1 season = two months" in home and "Every other Saturday" in home
    assert "₹2,000 a season" in home and "₹1,000" not in home


def test_records_page_opens_from_the_home_page(client):
    assert 'href="/records"' in client.get("/").get_data(as_text=True)
    page = client.get("/records")
    assert page.status_code == 200
    words = page.get_data(as_text=True)
    assert "Records start in Season 2" in words
    for name in ("Fish", "Dolphins", "Sharks", "Whales"):
        assert name in words


def join_form(client, **changes):
    client.get("/join")
    with client.session_transaction() as session:
        sent = session["join_token"]
    data = {"token": sent, "name": "Splash", "age": "9", "parent": "Asha",
            "phone": "+91 98765 43210", "double": "yes", "fee": "yes", "safety": "yes"}
    data.update(changes)
    return client.post("/join", data=data)


def test_the_form_only_shows_after_pressing_sign_up(client):
    home = client.get("/").get_data(as_text=True)
    assert 'href="/join"' in home and 'name="phone"' not in home
    assert 'name="phone"' in client.get("/join").get_data(as_text=True)


def test_signing_up_puts_you_in_the_right_group(client):
    page = join_form(client).get_data(as_text=True)
    assert "Splash will swim with the Dolphins" in page
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    assert "Sign-ups waiting (1)" in admin and "Asha" in admin


def test_sign_up_checks_its_answers(client):
    assert "starts at 7" in join_form(client, age="6").get_data(as_text=True)
    assert "phone number" in join_form(client, phone="12").get_data(as_text=True)
    assert "first three boxes" in join_form(client, fee="").get_data(as_text=True)
    assert "first three boxes" in join_form(client, safety="").get_data(as_text=True)
    assert client.post("/join", data={"name": "X"}).status_code == 400   # no token


def test_robots_and_spam_are_stopped(client):
    join_form(client, website="spam.example")
    for _ in range(5):
        join_form(client)
    assert join_form(client).status_code == 429
    sign_in(client)
    assert "Sign-ups waiting (5)" in client.get("/admin").get_data(as_text=True)


def test_paid_sign_up_joins_the_league(client):
    join_form(client)
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    signup_id = re.search(r'/admin/signup/(\w+)/add', admin).group(1)
    client.post(f"/admin/signup/{signup_id}/add", data={"token": token(client), "name": "Splashy"})
    admin = client.get("/admin").get_data(as_text=True)
    assert "Sign-ups waiting" not in admin and 'value="Splashy"' in admin


def test_a_full_group_says_so(client):
    sign_in(client)
    for n in range(12):
        client.post("/admin/swimmer", data={"token": token(client), "name": f"S{n}", "group": "dolphins"})
    assert "Dolphins are full" in join_form(client).get_data(as_text=True)


def test_a_grown_up_can_sign_up_themselves(client):
    page = join_form(client, name="Ravi", age="18", parent="Ravi").get_data(as_text=True)
    assert "Ravi will swim with the Whales" in page


def test_families_print_certificates_from_the_group_page(client):
    sign_in(client)
    client.post("/admin/swimmer", data={"token": token(client), "name": "Splash", "group": "dolphins"})
    splash = re.search(r'/admin/swimmer/(\w+)/edit', client.get("/admin").get_data(as_text=True)).group(1)
    for day, time in (("2027-03-20", "25.00"), ("2027-04-03", "24.00")):
        client.post("/admin/swim", data={"token": token(client), "race_day": day, "swimmer": splash,
                                         "event": "25 m free", "time": time, "dq": "no"})
    client.post("/admin/logout")
    page = client.get("/group/dolphins").get_data(as_text=True)   # not signed in
    for title in ("PERSONAL BEST", "LEAGUE RECORD", "MOST IMPROVED", "MOST PBs BROKEN"):
        assert title in page
    links = re.findall(r'href="(/certificate/[^"]+)"', page)
    assert len(links) == 4
    for link in links:
        words = client.get(link).get_data(as_text=True)
        assert "Splash" in words and "window.print()" in words
    assert "/certificate/" not in client.get("/group/fish").get_data(as_text=True)
    assert client.get("/certificate/pb/nothing").status_code == 404


def test_race_date_is_only_league_race_days(client):
    sign_in(client)
    page = client.get("/admin").get_data(as_text=True)
    assert 'type="date"' not in page
    assert '<option value="2027-02-06"' in page and '<option value="2027-02-20"' in page
    assert '<option value="2027-02-13"' not in page
    client.post("/admin/swimmer", data={"name": "Splash", "group": "dolphins", "token": token(client)})
    splash = re.search(r'/admin/swimmer/(\w+)/edit', client.get("/admin").get_data(as_text=True)).group(1)
    reply = client.post("/admin/swim", data={"swimmer": splash, "race_day": "2027-02-13", "event": "25 m free",
                                             "time": "23.41", "dq": "no", "token": token(client)},
                        follow_redirects=True).get_data(as_text=True)
    assert "Pick one of the league" in reply


def test_home_has_countdown_meter_and_calendar(client):
    home = client.get("/").get_data(as_text=True)
    assert "DAYS TO GO" in home or "RACE DAY TODAY" in home
    assert "0 of 12 places" in home and 'href="/calendar"' in home
    calendar = client.get("/calendar").get_data(as_text=True)
    assert "Saturday 6 February 2027" in calendar and "Saturday 20 March 2027" in calendar
    assert "April–May 2027" in calendar


def test_full_group_says_full_on_the_home_page(client):
    sign_in(client)
    for n in range(12):
        client.post("/admin/swimmer", data={"token": token(client), "name": f"S{n}", "group": "fish"})
    assert "Full</span>" in client.get("/").get_data(as_text=True)


def test_swimmer_of_the_day_and_pb_bell(client):
    sign_in(client)
    client.post("/admin/swimmer", data={"token": token(client), "name": "Splash", "group": "dolphins"})
    splash = re.search(r'/admin/swimmer/(\w+)/edit', client.get("/admin").get_data(as_text=True)).group(1)
    for day, time in (("2027-02-06", "30.00"), ("2027-02-20", "28.00")):
        client.post("/admin/swim", data={"token": token(client), "race_day": day, "swimmer": splash,
                                         "event": "25 m free", "time": time, "dq": "no"})
    home = client.get("/").get_data(as_text=True)
    assert "SWIMMER OF THE DAY" in home and "6.7% faster" in home
    assert 'class="ring"' in client.get("/group/dolphins").get_data(as_text=True)


def test_results_heats_and_how_close_pages(client):
    assert "No races yet" in client.get("/results").get_data(as_text=True)
    assert "No swimmers yet" in client.get("/heats").get_data(as_text=True)
    sign_in(client)
    client.post("/admin/swimmer", data={"token": token(client), "name": "Splash", "group": "dolphins"})
    splash = re.search(r'/admin/swimmer/(\w+)/edit', client.get("/admin").get_data(as_text=True)).group(1)
    client.post("/admin/swim", data={"token": token(client), "race_day": "2027-02-06", "swimmer": splash,
                                     "event": "25 m free", "time": "30.00", "dq": "no"})
    assert 'href="/results/2027-02-06"' in client.get("/results").get_data(as_text=True)
    day = client.get("/results/2027-02-06").get_data(as_text=True)
    assert "Splash" in day and "30.00" in day
    assert client.get("/results/2027-02-13").status_code == 404
    heats = client.get("/heats").get_data(as_text=True)
    assert "Heat 1 of 1" in heats and "Lane 3" in heats
    records = client.get("/records").get_data(as_text=True)
    assert "How close am I?" in records and '"hundredths": 3000' in records


def test_names_cannot_break_the_records_script(client):
    sign_in(client)
    client.post("/admin/swimmer", data={"token": token(client), "name": "</script>x", "group": "dolphins"})
    sid = re.search(r'/admin/swimmer/(\w+)/edit', client.get("/admin").get_data(as_text=True)).group(1)
    client.post("/admin/swim", data={"token": token(client), "race_day": "2027-02-06", "swimmer": sid,
                                     "event": "25 m free", "time": "30.00", "dq": "no"})
    assert "</script>x" not in client.get("/records").get_data(as_text=True)


def form_post(client, url, **data):
    client.get(url)
    with client.session_transaction() as session:
        data["token"] = session["form_token"]
    return client.post(url, data=data)


def test_parents_can_pick_a_race_day_job(client):
    page = client.get("/help").get_data(as_text=True)
    assert "Starter" in page and "0 of 6" in page
    reply = form_post(client, "/help", name="Asha", phone="+91 98765 43210", job="starter",
                      race_day="2027-02-06").get_data(as_text=True)
    assert "Thank you, Asha! You are down as starter on Saturday 6 February" in reply
    assert "✓ 1 of 1" in reply
    assert "check the phone" in form_post(client, "/help", name="Asha", phone="1", job="starter",
                                          race_day="2027-02-06").get_data(as_text=True)
    assert "pick a race day" in form_post(client, "/help", name="Asha", phone="+91 98765 43210",
                                          job="starter", race_day="2027-02-13").get_data(as_text=True)
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    assert "Helpers on race day (1)" in admin and "Asha" in admin
    helper_id = re.search(r'/admin/helpers/(\w+)/remove', admin).group(1)
    client.post(f"/admin/helpers/{helper_id}/remove", data={"token": token(client)})
    assert "Helpers on race day" not in client.get("/admin").get_data(as_text=True)


def test_the_survey_is_anonymous_and_shows_in_admin(client):
    assert "How was the league?" in client.get("/survey").get_data(as_text=True)
    assert "Thank you!" in form_post(client, "/survey", rating="5", again="yes", group="fish",
                                     best="The PB bell", change="").get_data(as_text=True)
    form_post(client, "/survey", rating="4", again="maybe")
    assert "Please pick a face" in form_post(client, "/survey", again="yes").get_data(as_text=True)
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    assert "Survey (2 answers)" in admin and "4.5 out of 5" in admin and "The PB bell" in admin


def test_helper_and_survey_spam_guards(client):
    for _ in range(5):
        form_post(client, "/survey", rating="3", again="no")
    assert form_post(client, "/survey", rating="3", again="no").status_code == 429
    assert form_post(client, "/help", website="x", name="Bot").status_code == 302
    assert client.post("/survey", data={"rating": "5"}).status_code == 400   # no token


def test_surge_the_mascot(client):
    assert "surge.svg" in client.get("/").get_data(as_text=True)
    assert "Meet Surge" in client.get("/about").get_data(as_text=True)
    assert "Surge" in client.get("/rules").get_data(as_text=True)
    assert client.get("/static/surge.svg").status_code == 200


def test_fun_page_has_the_chants(client):
    page = client.get("/fun").get_data(as_text=True)
    assert "Little fins, big splash!" in page and "Deep Blue League, swim to the top!" in page


def test_without_razorpay_keys_sign_up_works_as_before(client, monkeypatch):
    monkeypatch.delenv("RAZORPAY_KEY_ID", raising=False)
    page = join_form(client).get_data(as_text=True)
    assert "We will call Asha" in page and "checkout.razorpay.com" not in page


def razorpay_on(monkeypatch):
    import payments
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_x")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "test-secret")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "hook-secret")
    monkeypatch.setattr(payments, "create_order", lambda receipt, notes: "order_ABC")


def sign(secret, text):
    import hashlib, hmac as h
    return h.new(secret.encode(), text.encode() if isinstance(text, str) else text, hashlib.sha256).hexdigest()


def test_paying_online_lets_the_swimmer_in(client, monkeypatch):
    razorpay_on(monkeypatch)
    page = join_form(client).get_data(as_text=True)
    assert "Pay ₹2,000" in page and '"order_ABC"' in page and "test-secret" not in page
    with client.session_transaction() as session:
        sent = session["join_token"]
    data = {"token": sent, "razorpay_order_id": "order_ABC", "razorpay_payment_id": "pay_1",
            "razorpay_signature": sign("test-secret", "order_ABC|pay_1")}
    assert "RE IN!" in client.post("/join/paid", data=data).get_data(as_text=True)
    assert client.post("/join/paid", data=data).status_code == 200      # twice is safe
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    assert 'value="Splash"' in admin and "Sign-ups waiting" not in admin
    assert admin.count('value="Splash"') == 1


def test_a_fake_payment_is_refused(client, monkeypatch):
    razorpay_on(monkeypatch)
    join_form(client)
    with client.session_transaction() as session:
        sent = session["join_token"]
    reply = client.post("/join/paid", data={"token": sent, "razorpay_order_id": "order_ABC",
                                            "razorpay_payment_id": "pay_1", "razorpay_signature": "made-up"})
    assert reply.status_code == 400
    sign_in(client)
    assert "Sign-ups waiting (1)" in client.get("/admin").get_data(as_text=True)


def test_the_razorpay_webhook_lets_the_swimmer_in_if_the_page_was_closed(client, monkeypatch):
    import json
    razorpay_on(monkeypatch)
    join_form(client)
    body = json.dumps({"event": "order.paid", "payload": {"payment": {"entity": {"order_id": "order_ABC"}}}}).encode()
    assert client.post("/razorpay/webhook", data=body, headers={"X-Razorpay-Signature": "wrong"}).status_code == 400
    assert client.post("/razorpay/webhook", data=body,
                       headers={"X-Razorpay-Signature": sign("hook-secret", body)}).status_code == 200
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    assert 'value="Splash"' in admin and "Sign-ups waiting" not in admin

def test_no_upi_id_means_no_qr(client, monkeypatch):
    monkeypatch.delenv("DBL_UPI_ID", raising=False)
    page = join_form(client).get_data(as_text=True)
    assert "We will call Asha" in page and "upi://" not in page


def test_upi_qr_with_2000_filled_in(client, monkeypatch):
    monkeypatch.setenv("DBL_UPI_ID", "league@okbank")
    page = join_form(client).get_data(as_text=True)
    assert "Pay ₹2,000 by UPI" in page and "<svg" in page
    assert "upi://pay?pa=league%40okbank" in page and "am=2000.00" in page and "tn=DBL%20Splash" in page


def test_razorpay_wins_over_the_upi_qr_when_both_are_set(client, monkeypatch):
    razorpay_on(monkeypatch)
    monkeypatch.setenv("DBL_UPI_ID", "league@okbank")
    page = join_form(client).get_data(as_text=True)
    assert "Pay ₹2,000" in page and "checkout.razorpay.com" in page and "upi://" not in page


def test_upi_qr_is_the_backup_when_razorpay_fails(client, monkeypatch):
    import payments
    razorpay_on(monkeypatch)
    monkeypatch.setenv("DBL_UPI_ID", "league@okbank")
    def broken(receipt, notes):
        raise OSError("Razorpay down")
    monkeypatch.setattr(payments, "create_order", broken)
    assert "Pay ₹2,000 by UPI" in join_form(client).get_data(as_text=True)


def test_you_are_in_shows_the_name_even_if_the_webhook_came_first(client, monkeypatch):
    import json
    razorpay_on(monkeypatch)
    assert "pay the ₹2,000 season fee online" in client.get("/join").get_data(as_text=True)
    join_form(client)
    body = json.dumps({"event": "order.paid", "payload": {"payment": {"entity": {"order_id": "order_ABC"}}}}).encode()
    client.post("/razorpay/webhook", data=body, headers={"X-Razorpay-Signature": sign("hook-secret", body)})
    with client.session_transaction() as session:
        sent = session["join_token"]
    page = client.post("/join/paid", data={"token": sent, "razorpay_order_id": "order_ABC", "razorpay_payment_id": "pay_1",
                                           "razorpay_signature": sign("test-secret", "order_ABC|pay_1")}).get_data(as_text=True)
    assert "Splash will swim with the Dolphins" in page


def test_photo_permission_is_kept_and_shown_in_admin(client):
    join_form(client, name="Snap", photos="yes")
    join_form(client, name="Shy")
    sign_in(client)
    admin = client.get("/admin").get_data(as_text=True)
    assert "📷 Yes" in admin and "🚫 No" in admin
    for signup_id in re.findall(r'/admin/signup/(\w+)/add', admin):
        client.post(f"/admin/signup/{signup_id}/add", data={"token": token(client)})
    swimmers = client.get("/admin").get_data(as_text=True).split("<h2>Swimmers</h2>")[1]
    assert "📷" in swimmers and "🚫" in swimmers


def test_lane_sheets_one_page_per_lane(client):
    assert "No swimmers yet" in client.get("/heats/lanes").get_data(as_text=True)
    sign_in(client)
    for name in ("Splash", "Wave"):
        client.post("/admin/swimmer", data={"token": token(client), "name": name, "group": "fish"})
    page = client.get("/heats/lanes").get_data(as_text=True)
    assert page.count('class="sheet"') == 2                  # lanes 3 and 4 are used
    assert "Lane 3" in page and "Lane 4" in page and page.count('class="name"') == 2 * 5
    assert 'href="/heats/lanes"' in client.get("/heats").get_data(as_text=True)


def test_fun_page_has_while_you_wait_games(client):
    page = client.get("/fun").get_data(as_text=True)
    assert "While you wait" in page and "Clap for the bell" in page and "Guess the winner" in page


def test_splash_game_is_linked_from_fun(client):
    assert 'href="/fun/splash"' in client.get("/fun").get_data(as_text=True)
    page = client.get("/fun/splash").get_data(as_text=True)
    assert "SURGE&#39;S 25 m SPLASH" in page or "SURGE'S 25 m SPLASH" in page
    assert "SPLASH!" in page and "NEW PB" in page


def test_cheerers_packing_list(client):
    page = client.get("/packing-list").get_data(as_text=True)
    assert "Cheerers&#39; packing list" in page or "Cheerers' packing list" in page
    assert "A snack" in page and "A small toy" in page
