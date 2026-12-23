# Demo script: 2 minute screen recording

A walk-through of the map, a place, signing up, a trip, a Telegram alert and what the
backtests found. The narration is in quotes; the timings add up to 2:00.

## Before you record

Each step below takes a few minutes, so do them all beforehand:

1. Run `docker compose up -d --build`. The showcase rivers must be on the map.
2. Run an alert check, so the map isn't stale: Admin page → "Run the alert check now".
3. Use a fresh email for the sign up, such as `demo@example.com`, and have the
   confirmation link ready from `docker compose logs api | grep "DEV EMAIL"`.
4. Have the trip half-planned in a second browser tab: Colombo, Ratnapura and Galle in
   the next week, plus Kandy next month. Adding the stops live takes too long for 2
   minutes.
5. Open Telegram on your phone, or Telegram Desktop, with the bot chat visible and
   connected on the dashboard's Telegram alerts page.
6. **Why the alert is a TEST message:** real alerts only go out when the level rises,
   and it may be Low on the day. Send the TEST message instead, with **Send test message**
   on the Telegram alerts page (`#/account/telegram`), and say so in the video.
7. Set the browser to 1280 × 800, turn notifications off, and close other tabs.

## Script

**0:00 to 0:15. Map** (http://localhost:5173/#/map; the bare address opens the landing page)
- Show the map; hover over the legend.
> "This is a flood risk map. For every place we watch, it compares the 7 day river
> forecast with that river's own flood levels. Each place shows a level as a colour,
> a shape and a word."

**0:15 to 0:35. A place** (select the Kelani Ganga at Kaduwela)
- Point at the band and the dashed lines, then the table.
> "The Kelani river near Colombo. The band is the spread of 50 forecasts; the dashed
> lines are the 2, 5 and 20 year flood levels from 26 years of river history. The table
> gives each day's level. 'Get Telegram alerts' subscribes you in one tap."

**0:35 to 0:55. Sign up** (header → Sign up)
- Type an email and a password. Show the strength hint and the Show button.
- Submit, open the confirmation link, then sign in.
> "Accounts are optional and need only an email. Passwords are hashed with argon2, and
> confirmation links work once, for 30 minutes."

**0:55 to 1:25. A trip** (switch to the prepared trip tab)
- Point at the summary, a forecast table, the Kandy history line and the checklist.
> "A trip: Colombo, Ratnapura and Galle this week, Kandy next month. Stops in the next
> 7 days get the forecast and rain; Kandy is too far ahead, so it shows history instead:
> in 3 of 26 Januarys that river passed its 2 year flood level. The summary gives the
> highest level and where, and a fixed checklist says what to prepare."

**1:25 to 1:45. Telegram** (switch to the phone)
- Send the TEST message (step 6 above) and show it arriving.
> "Alerts come by Telegram, only when the level rises, with an all clear when it drops
> back. This is a test message: the real level today is Low. Every message says to
> follow official warnings, and names Sri Lanka's Disaster Management Centre."

**1:45 to 2:00. What we found** (Model Transparency, `#/transparency`, in the sidebar)
> "We tested it honestly. Replaying May 2016 on the Kelani, it reached Severe a day
> after the floods began. But in May 2017 it stayed Low: the global river model barely
> moved. A machine learning model trained on 28 US gauges did no better than the simple
> rule. So this is a prototype, and it never replaces official warnings."

## Checks before publishing the video

- No token, password or real email is visible: watch the terminal, the address bar and
  the admin page.
- The "TEST, not a real warning" line is readable.
- The last frame shows the official-warnings line.
