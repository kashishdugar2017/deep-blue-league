# Ticket: Deep Blue League website, version 0

Written by Kashish, 8 Dec 2026. Status: waiting for Papa's yes.

## 1. What it is

A small website that shows the Deep Blue League leaderboard for each age group, with a private form for entering race times.

## 2. What visitors see

**Home page**, as in `Deep Blue League Home Page.png`:
- The league name, the description and "ANYONE IS WELCOME"
- A row of tabs: the 7 age groups with their icons
- "GET READY: NEXT RACE ON" with the next race date
- The key facts at the bottom

**One page per age group**, as in `Deep Blue League Dolphins Page.png`:
- The group's icon, name and ages
- **Leaderboard:** place, swimmer, points, PBs broken, improved (percent). Sorted by points, highest first.
- **Most Improved so far** and **Most PBs Broken so far**
- **PBs table:** one row per swimmer, one column per event. A new PB this season is marked. An event not swum yet shows a dash.

The Records, Packing List, Rules and Fun pages come in later versions.

## 3. Where the data comes from

A **private form**, behind one shared password that only Kashish and Papa know.

**Add a swim:**
- Race date
- Swimmer, picked from a list
- Event, limited to that swimmer's age group
- Time
- DQ tick box

**Add a swimmer:**
- First name or nickname
- Age group
- Trial or paid

Nobody types places or points. The website works them out.

## 4. What the website works out

- **Places:** in each event, on each race day, in each age group, the fastest time is 1st.
- **Points:** 1st = 5, 2nd = 3, 3rd = 1. A tie gives both swimmers the same points, and the next swimmer skips a place.
- **PBs:** a swimmer's first swim in an event is their baseline. From the second swim, a faster time is a new PB and earns +2.
- **DQ:** no points, and the time does not count for a PB.
- **Season total:** a swimmer's best 3 race days in the month.
- **Improved:** the percent drop from baseline to best time this season.
- **Trial swimmers:** times and PBs are shown, but no points. They still take their place in each race, so a paid swimmer who finishes 2nd behind a trial swimmer gets 3 points, and nobody gets the 5.
- **Improved** is averaged across all the events a swimmer swam this season.

## 5. How we know it works

- A swimmer with more points is higher on the leaderboard.
- Two swimmers with the same time get the same place and points.
- A first swim never counts as a PB. A faster second swim does.
- A DQ swim gives 0 points.
- With 4 race days entered, only the best 3 count.
- The form cannot be opened without the password.
- The pages are readable on a phone.

## 6. What it must not do

- No surnames, phone numbers, birthdays or addresses anywhere on the site.
- No swimmer accounts yet. That is a later version.
- No times can be changed by visitors.
- The password is never written in the code or in the repo.

## 7. Still to decide

- Who writes the code: Kashish, AI agents, or both. Papa decides.
- Where it is hosted.
