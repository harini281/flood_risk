# Telegram bot setup (BotFather)

These steps change how **@nexor_flood_alert_bot** looks and what it offers in Telegram. Only the bot's owner can do
them, in a chat with [@BotFather](https://t.me/BotFather), so **every step below is yours to do**. None of them need
the bot token, and none of them change the code.

Send each command to BotFather, choose **@nexor_flood_alert_bot** when asked, then send the text shown.

## 1. Description (`/setdescription`)

Shown in an empty chat, before someone presses **Start**. Up to 512 characters.

```text
Flood risk alerts for rivers, anywhere on Earth. Save a place or plan a trip on the dashboard, connect this chat, and get a message if the river near you may flood in the next 7 days.

This is a research prototype that uses global forecast models, not river gauges. Follow official warnings from your national disaster authority.
```

## 2. About text (`/setabouttext`)

Shown on the bot's profile. Up to 120 characters.

```text
River flood risk alerts from global forecasts. Not an official warning service.
```

## 3. Profile picture (`/setuserpic`)

Send a square image, at least 512 × 512 pixels. A simple river or water-drop icon on a plain background reads best at
small sizes. Avoid anything that looks like a government or emergency-service logo, because the bot isn't official.

## 4. Command list (`/setcommands`)

This fills the menu next to the message box. Send this as one message:

```text
start - Welcome and how to subscribe
locations - Places you can subscribe to
subscribe - Subscribe this chat: /subscribe <id> [en|ta|si]
status - Current risk for the places you follow
stop - Stop all alerts in this chat
help - List the commands
```

## 5. Login domain (`/setdomain`), only after the dashboard has a public domain

"Log in with Telegram" only works on a domain registered here. Send `/setdomain`, choose the bot, then send the
dashboard's domain without `https://`, for example `floodrisk.example.org`. Then set the same value as
`TELEGRAM_LOGIN_DOMAIN` in the server's environment (see [deploy.md](deploy.md)).

## What the code already handles

- **Buttons in messages:** alerts have **What to do** and **Stop alerts** buttons. **Open on map** buttons are only
  added once `DASHBOARD_URL` is a public `https://` address, because Telegram rejects messages with links to
  `localhost`.
- **Welcome message:** `/start` replies with **Check a place**, **My places** and **Help** buttons.
- **One reader only:** only the `bot` service reads Telegram updates. If you run the bot anywhere else with the same
  token, stop that copy first, or messages will be lost between them.
