# Demo video script

This script matches the 2 minute 6 second client demo video of the merged US app. The text in
quotes is the narration. Times are where each scene starts.

**The video shows the real app with sample data.** The rivers, levels, addresses, accounts, alerts,
map background and ground heights are samples, not current conditions. Every app scene is labelled
"SAMPLE DATA", except the test results, which are real.

## What is tested, and what still needs a live check

| Area | Tested | Awaiting live verification |
| --- | --- | --- |
| Property check | Score, reasons and missing data | Answers from FEMA, USGS, USDA and the Census Bureau |
| River forecasts and map | Risk levels and the 7 day view | Answers from Open-Meteo |
| Live monitor | Alert and gauge display | Answers from the National Weather Service and NOAA |
| Accounts and reports | Sign up, sign in, saving and history | Email delivery |
| Telegram alerts | When to send, and the wording | Delivery to a real phone |
| Admin dashboard | Access, totals and river management | Town search and nearby rivers from Open-Meteo |
| 3D river and what-if | Display and controls | Ground heights for the what-if |

The automated tests use stand-ins for the outside services. Do not say that a live service works
until it has been checked.

## Before you record

1. Start the app with the steps in the [README](../README.md). Wait until the 16 US rivers are on
   the map, about 10 minutes, and the header says it was updated recently.
2. Prepare two demo accounts with made-up details: a normal user with one saved property and at least
   two reports, and an administrator. Never use a real person's account.
3. Use a sample or public address, never someone's private home.
4. Set the browser to 1440 × 810, turn notifications off and close other tabs.
5. If you show sample data, label it on screen the whole time.

## Script

### 0:00 Home and 3D river (`#/`)

Press Low, Elevated, High and Severe in turn, so the river rises. Then scroll to the map and list.

> "This is Flood Intelligence: flood risk for rivers and addresses across the United States. The 3D
> river rises with the forecast: from Low, to Elevated, to High, to Severe. Below it, a map marks
> every monitored river, with the highest risk listed first."

### 0:18 Public property check (`#/property`)

Stay signed out. Type the address and press Check. Point at the score and the three cards, then open
"Why this score?".

> "Anyone can check a property. No account needed. Just type the address. You get one answer first:
> long term flood exposure out of one hundred, and the main reasons. Next come the FEMA flood zone,
> what is happening right now, and the next seven days. Open the score, and every reason behind it is
> there."

Scroll to the 3D what-if and move the water slider.

> "The 3D what-if raises water over the ground around the home. It is a simple picture, not a
> forecast."

### 0:43 Sign up, saved properties and My dashboard (`#/signup`, `#/signin`, `#/dashboard`)

Create the account (the app then says to check your email) and sign in. Check the address, press
"Save this property", then "Saved. Open my dashboard". Open the list of older reports and choose one.

> "To keep a property, create a free account, and sign in. Check the address, and save it with one
> click. It lands in a private dashboard, with the latest score for every saved property. Check again
> at any time. Older reports are kept, so you can look back at any of them."

### 1:08 Live monitor (`#/monitor`)

A six second scene. Point at a flood alert, then at a measured river level. It lists the 16 built-in
rivers, before the admin adds a town in a later scene.

> "The live monitor brings together National Weather Service flood alerts and measured river levels."

### 1:15 My alerts (`#/places`)

Point at the example message. It is made up for this page.

> "Save a place, and Telegram can message you when a river nearby is forecast to flood."

### 1:20 Admin dashboard and shared rivers (`#/admin`)

Signed in as the demo administrator, point at the totals and the chart of alerts. Open "Monitored
places", search for a town, choose its river and press "Add this place". Then open "Users".

> "Administrators have their own dashboard: monitored rivers, alerts, users, and system checks, at a
> glance. They manage the shared map too. Search for a town, choose the river it should follow, and
> add it. Email addresses are hidden, and what people save stays private."

The river picker shows distances in miles, for example "2.9 mi away". The towns and rivers in this
scene are sample data: the town search and the nearby river list still need a check with live answers
from Open-Meteo.

### 1:39 Test results (`#/transparency`, "US results" tab)

> "We tested the forecast rule on 28 US river gauges. It caught 56% of flood days, and about half of
> its flags were false alarms. The app shows this openly."

### 1:51 Where the product stands (title card)

Show two short lists based on the table above. "Awaiting live verification" names FEMA flood zones,
USDA soil data, NOAA gauges and weather alerts, river forecasts, admin town search and nearby rivers,
and Telegram messages to real phones.

> "More than nine hundred automated tests pass. The next step is a final check with the live flood
> services."

### 2:00 End card

> "Flood Intelligence. Know your risk, and always follow official warnings."

## Checks before publishing the video

- No password, key, private address or real email is visible.
- Sample data is labelled in every app scene that uses it.
- Nothing awaiting a live check is described as working live.
- The last frame tells people to follow official warnings.
