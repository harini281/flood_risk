# Translation review: Tamil and Sinhala alert messages

Generated from `app/alerts/translations.json` by `python -m app.alerts.translation_review`.

Status: Tamil **not reviewed** (English is sent instead); Sinhala **not reviewed** (English is sent instead).

**For the reviewer.** These are machine-assisted drafts. Please check each one for meaning, tone and safety: a flood alert must be clear to anyone in a hurry, and the safety line must name the national disaster authority and the Disaster Management Centre (DMC) correctly. Keep every `{placeholder}` exactly as it is; the system fills it in (`{name}` is the place, `{level}` the risk level, `{date}` the date, `{p2}`, `{p5}` and `{pct}` are percentages). The test message keeps its English first words "TEST, not a real warning" on purpose, so it can never be mistaken for a real alert.

When a language is correct, set its `"reviewed"` to `true` in `translations.json`; only then will subscribers who chose it receive it.

## Every sentence

| # | Where it appears | English | Tamil draft | Sinhala draft | OK? |
|---|---|---|---|---|---|
| 1 | Alert, first line (`alert_title`) | Flood alert for {name} | {name} இற்கான வெள்ள எச்சரிக்கை | {name} සඳහා ගංවතුර අනතුරු ඇඟවීම | |
| 2 | Alert, level line (`level_line`) | Level: {level} | நிலை: {level} | මට්ටම: {level} | |
| 3 | Alert, date line (`date_line`) | Date: {date} | திகதி: {date} | දිනය: {date} | |
| 4 | Level name (`level_Watch`) | Watch | கண்காணிப்பு | නිරීක්ෂණය | |
| 5 | Level name (`level_Warning`) | Warning | எச்சரிக்கை | අනතුරු ඇඟවීම | |
| 6 | Level name (`level_Severe`) | Severe | கடுமையானது | දැඩි | |
| 7 | Alert, forecast (`forecast`) | What this means: {p2} of forecasts show the river above its 2 year flood level, and {p5} above its 5 year flood level. | முன்னறிவிப்புகளில் {p2} ஆற்றின் நீர்மட்டம் 2 ஆண்டு வெள்ள மட்டத்திற்கு மேலும், {p5} 5 ஆண்டு வெள்ள மட்டத்திற்கு மேலும் இருக்கும் எனக் காட்டுகின்றன. | පුරෝකථනවලින් {p2}ක් ගඟ වසර 2 ගංවතුර මට්ටමට ඉහළින් ද, {p5}ක් වසර 5 ගංවතුර මට්ටමට ඉහළින් ද පෙන්වයි. | |
| 8 | Alert, forecast (second sentence) (`closest`) | The highest forecast reaches {pct}% of the 2 year level. | அதிகபட்ச முன்னறிவிப்பு 2 ஆண்டு வெள்ள மட்டத்தின் {pct}% ஐ அடைகிறது. | ඉහළම පුරෝකථනය වසර 2 ගංවතුර මට්ටමෙන් {pct}% දක්වා ළඟා වේ. | |
| 9 | Alert, what to do (Watch) (`advice_Watch`) | What to do: check for updates and make sure you know your way to higher ground. | செய்ய வேண்டியது: புதிய தகவல்களைக் கவனியுங்கள், உயரமான இடத்திற்குச் செல்லும் வழியை அறிந்து கொள்ளுங்கள். | කළ යුතු දේ: යාවත්කාලීන තොරතුරු පරීක්ෂා කරන්න, උස් ස්ථානයකට යන මාර්ගය දැනගන්න. | |
| 10 | Alert, what to do (Warning) (`advice_Warning`) | What to do: pack essentials, move valuables up and be ready to leave. | செய்ய வேண்டியது: அத்தியாவசியப் பொருட்களைத் தயார் செய்யுங்கள், பெறுமதியான பொருட்களை உயரத்தில் வையுங்கள், வெளியேறத் தயாராக இருங்கள். | කළ යුතු දේ: අත්‍යවශ්‍ය දෑ සූදානම් කරන්න, වටිනා දෑ ඉහළට ගෙන යන්න, පිටත්ව යාමට සූදානම් වන්න. | |
| 11 | Alert, what to do (Severe) (`advice_Severe`) | What to do: stay away from the river and be ready to move to higher ground at once. | செய்ய வேண்டியது: ஆற்றிலிருந்து விலகி இருங்கள், உடனடியாக உயரமான இடத்திற்குச் செல்லத் தயாராக இருங்கள். | කළ යුතු දේ: ගඟෙන් ඈත්ව සිටින්න, වහාම උස් ස්ථානයකට යාමට සූදානම්ව සිටින්න. | |
| 12 | Safety line, other countries (`official`) | Follow official warnings from your national disaster authority. | உங்கள் நாட்டின் தேசிய அனர்த்த முகாமைத்துவ அதிகாரசபையின் உத்தியோகபூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள். | ඔබේ රටේ ජාතික ආපදා කළමනාකරණ අධිකාරියේ නිල අනතුරු ඇඟවීම් අනුගමනය කරන්න. | |
| 13 | Safety line, Sri Lanka (`official_lk`) | Follow official warnings from your national disaster authority, the Disaster Management Centre (DMC). | உங்கள் நாட்டின் தேசிய அனர்த்த முகாமைத்துவ அதிகாரசபையான அனர்த்த முகாமைத்துவ நிலையத்தின் (DMC) உத்தியோகபூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள். | ඔබේ රටේ ජාතික ආපදා කළමනාකරණ අධිකාරිය වන ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) නිල අනතුරු ඇඟවීම් අනුගමනය කරන්න. | |
| 14 | Safety line, United States (`official_us`) | Follow official warnings from the National Weather Service (weather.gov) and your local emergency officials. This is not a National Weather Service watch or warning. | National Weather Service (weather.gov) மற்றும் உங்கள் உள்ளூர் அவசரகால அதிகாரிகளின் உத்தியோகபூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள். இது National Weather Service வெளியிட்ட கண்காணிப்பு அறிவிப்போ எச்சரிக்கையோ அல்ல. | National Weather Service (weather.gov) සහ ඔබේ ප්‍රදේශයේ හදිසි සේවා නිලධාරීන්ගේ නිල අනතුරු ඇඟවීම් අනුගමනය කරන්න. මෙය National Weather Service නිකුත් කළ නිරීක්ෂණ නිවේදනයක් හෝ අනතුරු ඇඟවීමක් නොවේ. | |
| 15 | Every message, last line (`stop`) | Send /stop to stop these alerts. | இந்த எச்சரிக்கைகளை நிறுத்த /stop என அனுப்புங்கள். | මෙම අනතුරු ඇඟවීම් නැවැත්වීමට /stop යවන්න. | |
| 16 | All clear, first line (`all_clear_title`) | All clear for {name} | {name} இற்கான வெள்ள அபாயம் நீங்கியது | {name} සඳහා ගංවතුර අවදානම පහව ගොස් ඇත | |
| 17 | All clear (`all_clear_1`) | The flood risk forecast for the next 7 days is back to Low. | அடுத்த 7 நாட்களுக்கான வெள்ள அபாய முன்னறிவிப்பு மீண்டும் குறைந்த நிலைக்கு வந்துள்ளது. | ඉදිරි දින 7 සඳහා ගංවතුර අවදානම් පුරෝකථනය නැවතත් අඩු මට්ටමට පැමිණ ඇත. | |
| 18 | All clear (`all_clear_2`) | Water can stay high for a while, so take care near the river. | நீர்மட்டம் சிறிது காலம் உயர்வாக இருக்கலாம், எனவே ஆற்றின் அருகில் கவனமாக இருங்கள். | ජල මට්ටම ටික කලක් ඉහළින් පැවතිය හැකි බැවින් ගඟ අසල ප්‍රවේශම් වන්න. | |
| 19 | Test message, first line (`test_prefix`) | TEST, not a real warning | TEST, not a real warning (சோதனை, இது உண்மையான எச்சரிக்கை அல்ல) | TEST, not a real warning (පරීක්ෂණයකි, සැබෑ අනතුරු ඇඟවීමක් නොවේ) | |
| 20 | Test message (`test_body`) | Flood alerts for {name} will arrive in this chat. | {name} இற்கான வெள்ள எச்சரிக்கைகள் இந்த உரையாடலில் வந்து சேரும். | {name} සඳහා ගංවතුර අනතුරු ඇඟවීම් මෙම කතාබහට ලැබෙනු ඇත. | |

## Whole messages, as subscribers would see them

### English

Warning alert for a place in Sri Lanka:

```text
◆ Flood alert for Hanwella
Level: Warning
Date: 2026-12-21

What this means: 64% of forecasts show the river above its 2 year flood level, and 30% above its 5 year flood level. The highest forecast reaches 131% of the 2 year level.
What to do: pack essentials, move valuables up and be ready to leave.

Flood Intelligence
Follow official warnings from your national disaster authority, the Disaster Management Centre (DMC).
Send /stop to stop these alerts.
```

All clear:

```text
● All clear for Hanwella
The flood risk forecast for the next 7 days is back to Low.
Water can stay high for a while, so take care near the river.

Flood Intelligence
Follow official warnings from your national disaster authority, the Disaster Management Centre (DMC).
Send /stop to stop these alerts.
```

Test message:

```text
TEST, not a real warning
Flood alerts for Hanwella will arrive in this chat.

Flood Intelligence
Follow official warnings from your national disaster authority, the Disaster Management Centre (DMC).
Send /stop to stop these alerts.
```

### Tamil draft

Warning alert for a place in Sri Lanka:

```text
◆ Hanwella இற்கான வெள்ள எச்சரிக்கை
நிலை: எச்சரிக்கை
திகதி: 2026-12-21

முன்னறிவிப்புகளில் 64% ஆற்றின் நீர்மட்டம் 2 ஆண்டு வெள்ள மட்டத்திற்கு மேலும், 30% 5 ஆண்டு வெள்ள மட்டத்திற்கு மேலும் இருக்கும் எனக் காட்டுகின்றன. அதிகபட்ச முன்னறிவிப்பு 2 ஆண்டு வெள்ள மட்டத்தின் 131% ஐ அடைகிறது.
செய்ய வேண்டியது: அத்தியாவசியப் பொருட்களைத் தயார் செய்யுங்கள், பெறுமதியான பொருட்களை உயரத்தில் வையுங்கள், வெளியேறத் தயாராக இருங்கள்.

Flood Intelligence
உங்கள் நாட்டின் தேசிய அனர்த்த முகாமைத்துவ அதிகாரசபையான அனர்த்த முகாமைத்துவ நிலையத்தின் (DMC) உத்தியோகபூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள்.
இந்த எச்சரிக்கைகளை நிறுத்த /stop என அனுப்புங்கள்.
```

All clear:

```text
● Hanwella இற்கான வெள்ள அபாயம் நீங்கியது
அடுத்த 7 நாட்களுக்கான வெள்ள அபாய முன்னறிவிப்பு மீண்டும் குறைந்த நிலைக்கு வந்துள்ளது.
நீர்மட்டம் சிறிது காலம் உயர்வாக இருக்கலாம், எனவே ஆற்றின் அருகில் கவனமாக இருங்கள்.

Flood Intelligence
உங்கள் நாட்டின் தேசிய அனர்த்த முகாமைத்துவ அதிகாரசபையான அனர்த்த முகாமைத்துவ நிலையத்தின் (DMC) உத்தியோகபூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள்.
இந்த எச்சரிக்கைகளை நிறுத்த /stop என அனுப்புங்கள்.
```

Test message:

```text
TEST, not a real warning (சோதனை, இது உண்மையான எச்சரிக்கை அல்ல)
Hanwella இற்கான வெள்ள எச்சரிக்கைகள் இந்த உரையாடலில் வந்து சேரும்.

Flood Intelligence
உங்கள் நாட்டின் தேசிய அனர்த்த முகாமைத்துவ அதிகாரசபையான அனர்த்த முகாமைத்துவ நிலையத்தின் (DMC) உத்தியோகபூர்வ எச்சரிக்கைகளைப் பின்பற்றுங்கள்.
இந்த எச்சரிக்கைகளை நிறுத்த /stop என அனுப்புங்கள்.
```

### Sinhala draft

Warning alert for a place in Sri Lanka:

```text
◆ Hanwella සඳහා ගංවතුර අනතුරු ඇඟවීම
මට්ටම: අනතුරු ඇඟවීම
දිනය: 2026-12-21

පුරෝකථනවලින් 64%ක් ගඟ වසර 2 ගංවතුර මට්ටමට ඉහළින් ද, 30%ක් වසර 5 ගංවතුර මට්ටමට ඉහළින් ද පෙන්වයි. ඉහළම පුරෝකථනය වසර 2 ගංවතුර මට්ටමෙන් 131% දක්වා ළඟා වේ.
කළ යුතු දේ: අත්‍යවශ්‍ය දෑ සූදානම් කරන්න, වටිනා දෑ ඉහළට ගෙන යන්න, පිටත්ව යාමට සූදානම් වන්න.

Flood Intelligence
ඔබේ රටේ ජාතික ආපදා කළමනාකරණ අධිකාරිය වන ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) නිල අනතුරු ඇඟවීම් අනුගමනය කරන්න.
මෙම අනතුරු ඇඟවීම් නැවැත්වීමට /stop යවන්න.
```

All clear:

```text
● Hanwella සඳහා ගංවතුර අවදානම පහව ගොස් ඇත
ඉදිරි දින 7 සඳහා ගංවතුර අවදානම් පුරෝකථනය නැවතත් අඩු මට්ටමට පැමිණ ඇත.
ජල මට්ටම ටික කලක් ඉහළින් පැවතිය හැකි බැවින් ගඟ අසල ප්‍රවේශම් වන්න.

Flood Intelligence
ඔබේ රටේ ජාතික ආපදා කළමනාකරණ අධිකාරිය වන ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) නිල අනතුරු ඇඟවීම් අනුගමනය කරන්න.
මෙම අනතුරු ඇඟවීම් නැවැත්වීමට /stop යවන්න.
```

Test message:

```text
TEST, not a real warning (පරීක්ෂණයකි, සැබෑ අනතුරු ඇඟවීමක් නොවේ)
Hanwella සඳහා ගංවතුර අනතුරු ඇඟවීම් මෙම කතාබහට ලැබෙනු ඇත.

Flood Intelligence
ඔබේ රටේ ජාතික ආපදා කළමනාකරණ අධිකාරිය වන ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) නිල අනතුරු ඇඟවීම් අනුගමනය කරන්න.
මෙම අනතුරු ඇඟවීම් නැවැත්වීමට /stop යවන්න.
```
