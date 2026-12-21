# Autopilot

Autopilot emails removal requests, reads the replies and repeats. It is the only feature that contacts anyone outside your installation.

## Turn it on

`./setup.sh` enables it for new installations. On an older installation set these in `.env`, then run `./setup.sh` again.

```sh
FP_EMAIL=true
COMPOSE_PROFILES=autopilot,backup
```

Nothing is sent until an adult connects a mailbox and approves a letter in the app.

## What happens

| When | What |
| --- | --- |
| Approval | One request per broker contact is queued, people-search sites first |
| Every day | Up to 40 requests by default, a few minutes apart |
| Every 15 minutes | New replies are read and sorted |
| 45 days without an outcome | One reminder in the same thread |
| Every 30 days | A summary to your own address, with counts only |
| 180 days after sending | A new request |

## What each status means

| Status | Meaning |
| --- | --- |
| Received | The broker acknowledged the request |
| Broker reported done | The reply says the data was deleted or suppressed. This is the broker's claim, not proof |
| No record found | The broker says it has nothing under your details |
| Needs you | The broker asks for something, such as a confirmation click |
| Declined | The reply says no. You may be able to appeal |
| Undeliverable | The address is dead. It is not tried again |
| Delivery unknown | The connection dropped while sending. It is not resent in this round |

Replies are sorted by wording, so a few will land in the wrong place. Open the original in your mailbox before you rely on one. Search for the reference that starts with `FP-`.

## When it stops by itself

- You edited a detail that the letter uses. Review and approve again.
- Your provider refused the app password. Create a new one and reconnect.
- Your provider's daily limit was reached. Sending resumes after a day.
- You restored a backup. Reconnect and approve again, because requests sent after that backup are unknown.

## Limits

- Replies that land in the spam folder are not seen. Check it now and then.
- Links in replies are never opened. If a broker needs a click, you do it.
- An app password usually opens the whole mailbox. A separate address limits what it can reach.
- No live mail provider or broker was contacted during development. Tests use a local TLS mail server.
- Autopilot approval is separate from the per-broker permissions on the Family page. Those apply to case workflows only.
