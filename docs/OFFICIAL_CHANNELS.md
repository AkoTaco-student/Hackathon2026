# Official channels template (for TCS / Thibault)

File: `config/official_channels.json`. The hub reads it at start-up. Restart the hub after editing (`scripts/sentinel.sh down && scripts/sentinel.sh up`).

Anything you leave as `"TODO"` or `""` counts as **not set**. In that case the member sees neutral advice ("contact them using the details on their official website, not the ones in the message"). The demo therefore works before the file is complete.

## Organisations

Each entry describes one organisation that scammers impersonate:

```json
{
  "id": "swiss-post",                                   // stable id, used in rules and campaigns
  "name": {"fr": "La Poste", "de": "Die Post", "it": "La Posta", "en": "Swiss Post"},
  "aliases": ["swiss post", "die post", "la poste", "post ch"],   // words that detect impersonation (lower case)
  "official_domains": ["post.ch", "swisspost.ch"],      // links to these lower the risk (+ subdomains)
  "scam_types": ["parcel_fee", "customs_fee"],           // what this brand is usually abused for
  "official_channel": {
    "url": "https://www.post.ch/...",                   // page to check or report
    "phone": "+41 848 888 888",
    "report_form": "https://...",
    "email": ""
  },
  "recommended_action": {                               // ONE sentence, shown under "What to do"
    "fr": "...", "de": "...", "it": "...", "en": "..."
  }
}
```

Organisations included:
* `swiss-post`
* `twint`
* `postfinance`
* `customs` (FOCBS / BAZG / OFDF / UDSC)
* `police-cyber`
* `tcs`

To add one, copy an entry. The hub picks up the aliases and domains automatically: impersonation, look-alike domain and "link does not match the brand" detection need no code change.

## Scam types

`scam_types[]`: `id` plus `label` in FR/DE/IT/EN. These labels appear in the Desk, in campaign titles and in the expert's scam-type picker. Learned rules are keyed on these ids, so keep them stable.

## Emergency plans

`emergency.already_paid` and `emergency.gave_codes`: a `title`, `steps[]` and `contacts[]` (each contact has a label, phone and url). They are shown as soon as a member presses "I already paid" or "I gave my codes or card details". The report also goes straight to the top of the Desk's Disputed queue, flagged URGENT.

## Where each field appears

| Field | Member app | Desk |
|---|---|---|
| `name` | "The website imitates **Swiss Post** but is not post.ch" | Brand column, campaign title |
| `official_domains` | Lowers the meter (damper) | "dampers" in the score breakdown |
| `official_channel.*` | Links under "What to do" | Report detail |
| `recommended_action` | The one action under the meter | "Member was told: …" |
| `emergency` | Emergency plan in the chat | Urgent flag |

The member UI is EN/FR. The DE and IT texts are already used where the hub has them, and are ready for when DE and IT UI strings are added in `app/member/js/i18n.js`.
