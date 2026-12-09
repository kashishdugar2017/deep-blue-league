# Deep Blue League

A Saturday swim league for every swimmer aged 7 and up, from beginners to grown-ups.
Race people your age, beat your own times, earn points. Every speed is welcome.

Founded and designed by Kashish. Season 1 starts on Saturday 6 February 2027.

**Website:** https://deep-blue-league-917811303105.asia-south1.run.app/

## The league in short

- **Every other Saturday**, races 9 to 11 am. One season is two months (February–March, April–May, and so on). Your best 3 race days count.
- **Four age groups.** Your age on the first day of the season decides your group.

  | Ages | Group | Events | Races at |
  |---|---|---|---|
  | 7–8 | Fish 🐠 | 25 m of all four strokes, 50 m free | 9:00 |
  | 9–10 | Dolphins 🐬 | 25 m of all four strokes, 50 m free, 100 m IM | 9:30 |
  | 11–12 | Sharks 🦈 | 50 m of all four strokes, 100 m free, 200 m IM | 10:15 |
  | 13+ | Whales 🐋 | 50 m of all four strokes, 100 m free, 200 m IM | 10:15 |

- **Double the distance:** to enter a race, you must be able to swim double its distance.
- **Points:** 1st = 5, 2nd = 3, 3rd = 1. +2 for a new PB. +3 for a new league record, from Season 2.
- **Awards in every group:** overall winner, Most Improved (in percent) and Most PBs Broken.
- **The PB bell** rings for every PB. **The record bell** rings for every league record.
- **₹2,000 a season**, paid when you join. No free trial. Family discount: ₹100 off for 3 swimmers, ₹200 off for 4.
- **At most 12 swimmers** in each group.
- Every swimmer gets a mascot cap with Surge, the League's wave mascot, on it, and a "Race well" note.

## The website

| Page | What it shows |
|---|---|
| Home | The four groups, the next race day, and the Sign up button |
| Fish, Dolphins, Sharks, Whales | Each group's leaderboard and PBs |
| Records | The fastest time ever in each group and event |
| About | What the league is, which group you are in, and questions |
| Packing List | What to bring, with boxes to tick |
| Rules / Roles | The rules, and the jobs on race day |
| Fun | The bells, dress-up day and the relay |
| Sign up | A form for families who want to join |
| Admin | Password-protected: race times, swimmers and sign-ups |

It is a small Flask app. On Google Cloud it runs on Cloud Run and keeps its data in Firestore. Every merge to `main` goes live by itself. See `BUILD.md` to run it on a laptop.

## Status

- [x] Plan written
- [x] Website live: leaderboards, PBs, records, sign-ups
- [ ] Pool confirmed
- [ ] Season 1: first race day on 6 February 2027

The picture files and `Deep Blue League Public Plan.pdf` are the first designs, from before the age groups and seasons changed. The website is the latest version.
