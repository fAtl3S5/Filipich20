# Views vs subscribers — Filippych access audit

**Verdict:** ~8 views on posts with ~3 channel members is **expected Telegram behavior**, not evidence of unpaid readers leaking past Filippych gates.

Live check (Bot API, Dec 2026): channel members **3**, discussion members **2**. Channel and discussion are **private** (no `@username`). Admins on channel: owner `kovalg29`, bot `@FilipichA_bot`, human admin `@titan719597`. Discussion: owner + bot only.

---

## 1) How Telegram counts views

Official [Channels FAQ](https://telegram.org/faq_channels/):

- The eye counter is **approximate exposure**, not unique subscribers.
- Views of **forwarded copies** of a post are included in the original counter.
- After ~**4 days**, Telegram may forget that a user already saw a post and **count them again** if they open it.
- Telegram explicitly says you may see **several views in a private channel where you are alone**.

Practical amplifiers for a tiny private channel:

| Source | Effect |
|---|---|
| Owner / admins opening the post | Each person counts |
| Same person, several devices / clients | Often counts once per short window, but still easy to stack over days |
| Re-open after ~4 days | Same subscriber counted again |
| Linked discussion autoforward | Channel posts are auto-copied into the discussion group; views of that forward add to the channel post |
| Manual forwards / previews | Any forward view adds to the same counter |

With 2–3 humans (owner + channel admin) revisiting posts and seeing autoforwards in comments, **~8 views is normal**. It does **not** mean ~8 paying subscribers.

Subscribers (`getChatMemberCount`) ≈ current members (including owner, admins, bot). Views ≠ that number.

---

## 2) Bot / config: join gates and invites

### What the code does (OK for paid join)

- After pay: `unban` channel + discussion, then **«Войти в канал»** invite with `creates_join_request=true` (no `member_limit`).
- `chat_join_request` → approve only if active subscription; else decline. Forwarded invite alone does not grant access.
- Discussion messages from non-subscribers are deleted; ban attempted.
- `chat_member` handler bans unexpected joins into channel/discussion without an active sub (safety net).

### Live gaps found (ops / Telegram UI — not the cause of the ~8 views)

1. **Bothost webhook was returning 404** for `/health` and `/webhook` at audit time (`getWebhookInfo`: `Wrong response from the webhook: 404 Not Found`, pending updates > 0). Join-request handling cannot run while the HTTP app is unreachable.
2. **`setWebhook` did not subscribe to `chat_member`**. Telegram’s default webhook update set **omits** `chat_member`, so the secondary ban-on-join safety net never received events. Code hardened to pass explicit `allowed_updates` including `chat_join_request` and `chat_member`.
3. **Primary invite links exist** on both chats (Bot API `invite_link` / `exportChatInviteLink`). Primary links are **not** the same as bot-minted join-request links. Old bootstrap links from docs/secrets may still appear in Telegram’s invite list until the owner revokes them.
4. Chat objects did **not** expose `join_by_request=true` via Bot API — owner should enable **«Approve new members» / join requests** for channel and discussion in Telegram UI if not already on.

Code already refuses unpaid join requests when the webhook is healthy. Bot-created entry links force join requests.

### Owner checklist (Telegram UI)

Do this on a desktop/mobile admin account (bot cannot list/revoke every historical human-created link):

**Channel «Филипыч расскажет» and group «Филипыч \| chat»:**

1. Open chat → **Administrators** → confirm bot has invite users, ban users, delete messages, manage join requests.
2. **Invite links** / **Manage invite links**:
   - Revoke **all** old links (including any primary link you do not use, and bootstrap links like those once stored in owner docs).
   - Prefer only links with **Request admin approval** / join request.
   - Do not post unprotected invites in public chats, stories, or the bot README for production.
3. Enable **approve new members** (join by request) for both chats if the toggle exists in your client.
4. Confirm channel and discussion stay **private** (no public username).
5. Subscribers list: count should match paid users + owner/admins/bot — not “views”.
6. Optional test: second account **without** subscription — open invite → must get join request / denial; after kick, must not remain a member. Comment-thread **read** may still be possible (see §3).

Audit note: probing `exportChatInviteLink` during this investigation **rotated the primary invite** on channel and discussion (Telegram revokes the previous primary). Treat any previously shared primary link as untrusted and re-check the Invite links screen.

---

## 3) Discussion group: views and unpaid reads

### Views

Yes, the discussion link can **inflate the eye counter**: every channel post is auto-forwarded into the group (`is_automatic_forward`), and Telegram counts views on forwarded copies toward the original post. That is exposure counting, not a new subscriber.

### Unpaid reads of comments

**Known Telegram limitation** (also in `docs/discussion-group-limitation.md`): Bot API can delete messages and ban members, but the channel → discussion UI may still let someone who can see a channel post open the **comment thread** without a full group join. That is not the same as becoming a channel subscriber and is **not** proven by the view counter.

Mitigations already documented: keep both chats private; join requests; delete+ban on illicit discussion messages; if comment privacy is critical, disable discussion or use a separate invite-only chat.

Discussion member count was **2** (owner + bot) while the channel had **3** — consistent with comments working for channel members without everyone joining the group.

---

## 4) Leak vs expected behavior

| Hypothesis | Finding |
|---|---|
| Unpaid users joined the channel and read posts | **No.** Member count = 3 (owner + bot + one human admin). No extra subscribers. |
| Views prove ~8 readers | **No.** Official FAQ: views are approximate, include forwards + repeat opens. |
| Discussion autoforward leaks channel membership | **No** for membership; **yes** it can add views; comment **read** remains a Telegram-side limitation. |
| Bot mints open invites | **No** in intended path (`creates_join_request=true`); primary/UI links still need owner hygiene. |
| Join gates broken at audit time | **Webhook 404** — ops outage, separate from the views math. Hardened `allowed_updates` and redeploy required so gates work again. |

**Conclusion:** Do not treat views≫subscribers as an access-control breach here. Follow the owner invite checklist, keep discussion expectations honest, and keep the Bothost webhook healthy so join requests and ban-on-join actually run.

### Code follow-up shipped with this audit

- GitHub `fAtl3S5/Filipich20`: branch `cursor/views-access-hardening-19f2` and `main` @ `4cf1984`
  - `main.py`: `setWebhook` sends explicit `allowed_updates` including `chat_member` + `chat_join_request`
  - `app/bot/tg_access.py`: never create invite links without join request
  - `docs/views-vs-subscribers.md` in repo

### Redeploy blocker (Bothost)

At audit time Filippych container was **`stopped`** (`stopped_reason=free_policy`, since ~2026-12-05 15:56 UTC+3 / **18:56 Asia/Novosibirsk**). Domain routes return Traefik `404`. Free plan allows **1** running bot; **SECRET ROOM** (`bot_1793862581_9386_gleb23451245`) is currently `running`, so start/restart/archive redeploy of Filippych returns `plan_limit` / archive tariff error.

Owner/coordinator must either upgrade Bothost or temporarily stop SECRET ROOM, then restart Filippych so the hardened webhook can come online. Until then join-request and ban-on-join handlers are offline regardless of GitHub tip.
