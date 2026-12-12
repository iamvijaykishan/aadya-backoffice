# AADYA back office

Rostering and social media publishing for AADYA, running serverless in AWS Mumbai (ap-south-1).

## What's in it

**Staff roster** (for Manju only; staff get WhatsApp messages)
- Weekly roster built from rules: home site first, cover moved from sites with spare people at the lowest auto cost, fixed-site staff never moved.
- Leave and sick days, comp-offs for open Sundays (due within a set number of days).
- Store calendar: busy, festive, sale, quiet, open Sunday and closed days, per site or all sites.
- Rules and sites: minimum staff per day type, per-route auto charges (default ₹400), quiet weekdays, opening hours.
- Publish sends each person their week through Wati, or shows copy-ready messages.

**Social media publisher**
- Pipeline: editor uploads → team adds code, link, price → approve or reject → approved stack (reorderable) → published.
- Rejections go to a no-login editor page (link token) to download, fix and upload the next version.
- Timing: publish now, fixed time, or autopilot (best hour inside a window from Instagram's online-followers data, locked at noon).
- Posts to Instagram reels, Story, Facebook Page reels and YouTube Shorts.
- Quick refresh repost for restocks (6+ weeks after posting, twice at most). Video trimming is a later improvement.
- Captions drafted from details for free; "Write with AI" (Claude Haiku) only on click.

## Architecture

| Piece | Service |
|---|---|
| Web app (React, Vite) | S3 + CloudFront (temporary `*.cloudfront.net` address) |
| API | Lambda function URL behind CloudFront at `/api/*`, protected by an origin header |
| Data | DynamoDB single table `aadya-backoffice`, on-demand |
| Reels | S3 `aadya-reels-pipeline`: `1-inbox/` → `2-review/` → `3-rejected/` / `4-approved/` → `5-published/` → `6-archive/` (files move as status changes) |
| Raw footage | S3 `aadya-reels-shoots`: one folder per shoot date, archive storage after 60 days |
| Schedules | EventBridge: tick every 5 minutes, nightly at 02:00 IST |
| Secrets | Secrets Manager: `aadya/meta/publisher-token`, `aadya/app/session`, `aadya/google/oauth`, `aadya/wati`, `aadya/anthropic` |
| Sign-in | Google Identity Services ID token, allowed emails only, signed HttpOnly cookie |

No servers, no NAT, no extra Python packages. Expected cost at AADYA's volume: within free tiers except Secrets Manager (~$2/month for 5 secrets) and S3 storage.

## Layout

```
backend/app/      Python Lambda code (api.py, jobs.py, roster.py, social.py, meta.py, youtube.py, wati.py)
backend/tests/    unit tests: python3 -m unittest discover backend/tests
frontend/         React app: npm install && npm run build
infra/template.yaml  CloudFormation stack "aadya-backoffice"
```

## Deploy

1. `cd backend && zip -qr ../build/backend.zip app` and upload to `s3://aadya-backoffice-code-<account>/backend/backend-<hash>.zip`.
2. Update the `aadya-backoffice` CloudFormation stack with the new `CodeKey` (and the template if it changed).
3. `cd frontend && npm run build`, upload `dist/` to the web bucket, then invalidate CloudFront `/*`.

## Setup after first deploy

1. Google Cloud: OAuth consent screen + Web client with the CloudFront address as JavaScript origin and `https://<address>/api/youtube/callback` as redirect URI. Put the client ID in Settings → Connections, the client secret in `aadya/google/oauth` (`client_secret`).
2. Wati: put `endpoint` and `token` in `aadya/wati`; add approved template names and phone numbers in Settings.
3. Optional: `api_key` in `aadya/anthropic` for Write with AI.
