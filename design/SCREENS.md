# Screens – member web app

One case, told from first message to closing. Reference: `screens/member-chat-flow-v7.html` (open in a browser) and one PNG per screen. Sample case: a fake Swiss Post customs-fee SMS. All copy below is the exact interface text.

| # | PNG | What it shows | Key behaviour |
|---|---|---|---|
| 0 | `member-00-welcome.png` | Yellow header + welcome + suggestion chips + composer | No wave bar before the first message |
| 1 | `member-01-first-answer.png` | Member sends a screenshot: “Got this SMS today. Is it real?”. Assistant: “I read your screenshot and checked the link. Here is my first assessment.” + Latest diagnosis card (62 %, Suspicious, “Don't click or pay.”) + Latest next steps card (Swiss Post website) + question “Did you click the link or pay anything? Tell me, it changes what to do.” | Wave bar appears. No pin open |
| 2 | `member-02-new-context-new-diagnosis.png` | Member: “I'm actually waiting for a parcel from Germany. And I already entered my card number.” Assistant: “Thank you for telling me. This changes my assessment.” New diagnosis 86 % Very likely a scam, “Block your card now.” + Latest help card. Old diagnosis faded “Replaced · 14:21”. Close-case row | Red update dots on Diagnosis and Help |
| 3 | `member-03-pin-diagnosis-popup.png` | Diagnosis pop-up: v2 badge, gauge, warning card, How we reached this | Swipe up closes, sideways goes to Help |
| 4 | `member-04-pin-help-popup.png` | Help pop-up: Do this now (3 steps) + SOS button | |
| 5 | `member-05-pin-whats-next-popup.png` | What's next pop-up: Swiss Post website, Post app, Call TCS + Good to know | Official channels only |
| 6 | `member-06-menu-signed-out.png` | Menu with sign-in invitation and lock badges, case number | Signed out by default |
| 7 | `member-07-close-case-confirm.png` | Close confirmation sheet | Two big buttons, the safe one included |
| 8 | `member-08-case-closed.png` | Case closed card | Writing reopens the case |
| 9 | `member-09-after-close-what-did-you-do.png` | Optional “What did you do?” chips | Anonymous; feeds collective intelligence |
| 10 | `member-10-sign-in-when-needed.png` | Sign-in sheet triggered by Call TCS / Technical help / My cases | SOS never needs a login |
| 11 | `member-11-my-cases-signed-in.png` | My cases with contribution counter | Counter keeps growing after closing |

## Case lifecycle

1. **Start**: every new conversation gets a case id (`TCS-XXXX-XXXX`) in the background.
2. **Diagnose**: each assistant diagnosis / help / next-steps answer is a pinned card; newer cards replace older ones of the same kind and bump the version (`v1`, `v2`…).
3. **Close**: from the close-case row or the menu, always with confirmation. On close, an anonymised copy is sent to and archived on the TCS server (or the operator of the server).
4. **Follow-up (optional)**: “What did you do?” chips.
5. **Reopen**: any new message reopens the case under the same id.

## Accounts and privacy

- Using the checker never needs an account.
- Sign-in (TCS member account) is needed only for: My cases, Call TCS, Technical help.
- Two separate copies: (a) the member's history in their account, visible to them only; (b) the anonymised case for TCS analysis, the same whether signed in or not. The contribution counter is computed from campaigns, without linking identity to analysis data.

## Expert Desk (staff)

`screens/expert-desk-v2.html` + `desk-01-overview.png`, `desk-02-cases.png`, light and dark. Built on the existing Swiss Sentinel desk (same blocks and data), re-dressed for member cases. Pages Campaigns, Learning and Security are not drawn yet: apply the same tokens (`tokens.json` → `desk_light` / `desk_dark`).
