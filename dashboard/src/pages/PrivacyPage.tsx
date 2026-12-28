// Privacy: what this service stores, in plain words. Kept in step with app/db_models.py.
import { OFFICIAL_WARNINGS } from "../risk";
import { href } from "../router";

export function PrivacyPage() {
  return (
    <div className="page page-narrow prose">
      <h1>Privacy</h1>
      <p className="lead">
        You can use the map, the river forecasts and the explorer without an account. We store only what an account, a trip or
        an alert needs, and never sell or share it.
      </p>

      <h2>Without an account</h2>
      <ul>
        <li>
          Your browser remembers your settings (language, units, theme) on your own device. If you check your location, it is
          kept only until you close the tab, unless you choose to save the place.
        </li>
        <li>
          If you check a property, the address goes to the US Census Bureau to find it on the map, and the point goes to the
          public services named on that page. We do not save the address unless you sign in and choose to save the property. Flood data for the point is kept to answer faster
          next time, with nothing linking it to you.
        </li>
        <li>There are no adverts, tracking scripts or analytics.</li>
      </ul>

      <h2>With an account</h2>
      <ul>
        <li>Your email address and a scrambled (hashed) form of your password. We never store the password itself.</li>
        <li>A sign-in cookie, so you stay signed in. It ends when you sign out or after a set number of days.</li>
        <li>The places you save, rounded to about 1 km, and the trips you plan: stop names, dates and their river point.</li>
        <li>
          The properties you save, with their full address, and up to 10 flood reports for each. Only you can open them.
        </li>
        <li>
          Administrators see totals, and a list of accounts with the email address masked, such as a***@example.com. The admin
          pages never show the places, addresses or trips you saved.
        </li>
        <li>
          If you connect Telegram: your Telegram chat number, and a record of each alert we sent (place, level, date and
          whether it was delivered).
        </li>
      </ul>

      <h2>Telegram</h2>
      <p>
        When you message our Telegram bot, it keeps your chat number, first name and your latest message, so it can reply and
        connect your account. Send /stop to the bot to stop all alerts.
      </p>

      <h2>Deleting your data</h2>
      <p>
        On your <a href={href.account}>Account</a> page, <strong>Delete my account and data</strong> removes your account, places,
        properties, reports, trips and alerts straight away, and, if you connected Telegram, the bot's record of your chat.
      </p>

      <p className="notice" role="note">
        {OFFICIAL_WARNINGS}. This service is a research prototype and does not replace them.
      </p>
    </div>
  );
}
