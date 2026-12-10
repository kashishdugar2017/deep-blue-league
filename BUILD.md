# Building and running the site

Version 0: the home page, a leaderboard page for each age group, and a private form for entering times.

## The files

| File | What it does |
|---|---|
| `league.py` | The league's rules: places, points, ties, PBs, best 3 race days. No web, no database. |
| `store.py` | Where the data lives: Firestore on Google Cloud, a JSON file on a laptop. |
| `app.py` | The website: the pages and the private form. |
| `templates/`, `static/` | What the pages look like. |
| `tests/` | The checks from the ticket. |

## Run it on a laptop

```
pip install flask pytest
set DBL_ADMIN_PASSWORD=choose-something      (PowerShell: $env:DBL_ADMIN_PASSWORD="choose-something")
python app.py
```

Open http://127.0.0.1:8080. The form is at `/admin`. Data is saved in `league-data.json`, which git ignores.

## Run the checks

```
python -m pytest
```

## Settings on Google Cloud Run

These are set in the Cloud Run service, never in the code or the repo.

| Setting | Value |
|---|---|
| `DBL_STORE` | `firestore` (the Dockerfile sets this) |
| `DBL_ADMIN_PASSWORD` | The shared form password |
| `DBL_SECRET_KEY` | A long random string, so sign-ins survive a restart |

The Cloud project needs Firestore switched on in Native mode, and the Cloud Run service account needs the "Cloud Datastore User" role.

## Paying online with Razorpay

Online payment at sign-up is switched off until these three values are set on the Cloud Run service (never in the code):

| Name | Where it comes from |
|---|---|
| `RAZORPAY_KEY_ID` | Razorpay dashboard → API Keys |
| `RAZORPAY_KEY_SECRET` | Razorpay dashboard → API Keys (shown once) |
| `RAZORPAY_WEBHOOK_SECRET` | The secret you type when adding the webhook |

Webhook URL: `https://deep-blue-league-917811303105.asia-south1.run.app/razorpay/webhook` (the run.app address, not deepblueleague.org: Cloudflare in front of the short name stopped Razorpay's webhook), events `order.paid` and `payment.captured`.

Use Razorpay's **Test mode** keys first. Without the keys, sign-ups work as before and Admin presses "Paid: add".

## UPI QR on the thank-you page

After signing up, families see a UPI QR with ₹2,000 and the swimmer's name filled in. It only appears when these are set on the Cloud Run service (never in the code):

| Name | What |
|---|---|
| `DBL_UPI_ID` | The UPI ID that receives the money, like `name@okbank` |
| `DBL_UPI_NAME` | The name shown in the payer's app (optional; default "Deep Blue League") |

The site can't see payments, so whoever owns the UPI ID checks for each ₹2,000 (the note says "DBL" and the swimmer's name), then Admin presses "Paid: add".
