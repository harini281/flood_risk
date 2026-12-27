# Demo video script

A walk through the US app in about 70 seconds: home, property check, 3D what-if, live monitor,
alerts and test results. The text in quotes is the narration.

## Before you record

1. Run `docker compose up -d --build`. Wait until the 16 US rivers are on the map, about 10 minutes.
2. Open http://localhost:5173 and check that the header says it was updated recently. If not, use
   Admin, then "Run the alert check now".
3. Choose a public address to check, never someone's private home.
4. Set the browser to 1440 × 810, turn notifications off and close other tabs.

If you show sample data instead of live data, label it on screen the whole time.

## Script

**Home** (`#/`): press Low, Elevated, High and Severe in turn, then scroll to the map.
> "This is Flood Intelligence. It shows the flood risk for rivers and addresses across the United
> States. The river on the home page rises with the forecast: from Low, to Elevated, to High, to
> Severe. Below it, a map marks every river we watch, with the highest risk listed first."

**Property check** (`#/property`): type the address and press Check. Point at the score and the
three cards, then open "Why this score?".
> "For a single property, type the address. You get one answer first: long term flood exposure out
> of one hundred, and the main reasons. Next come the FEMA flood zone, what is happening right now,
> and the next seven days. Open the score, and every reason behind it is there."

**3D what-if** (the first tab on the property page): move the slider up and back.
> "The 3D what-if raises water over the ground around the home. It is a simple picture, not a
> forecast."

**Live monitor** (`#/monitor`)
> "The live monitor brings together National Weather Service flood alerts and measured river
> levels."

**My alerts** (`#/places`)
> "Save a place, and Telegram can message you when a river nearby is forecast to flood."

**Model Transparency** (`#/transparency`, "US results" tab)
> "We tested the forecast rule on 28 US river gauges. It caught 56% of flood days, and about half of
> its flags were false alarms. The app shows this openly."

**End**
> "Flood Intelligence. Know your risk, and always follow official warnings."

## Checks before publishing the video

- No token, password, private address or real email is visible.
- Sample data, if used, is labelled.
- The last frame tells people to follow official warnings.
