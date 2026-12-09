# ZoeScraper — Netlify + Render deployment

This version is split into:
- `frontend/`: static website hosted on Netlify
- `backend/`: Flask API hosted on Render

## 1) Put the project on GitHub

Upload this project folder to a GitHub repository. Keep the `frontend` and `backend` folders.

## 2) Deploy the backend on Render

1. Sign in to https://render.com and create a **New Web Service**.
2. Connect your GitHub repository.
3. Set **Root Directory** to `backend`.
4. Runtime: **Python 3**.
5. Build Command: `pip install -r requirements.txt`
6. Start Command: `gunicorn -w 1 -b 0.0.0.0:$PORT app:app`
7. Deploy. Copy the service URL, e.g. `https://zoelscraper-api.onrender.com`.

Do not set `FRONTEND_ORIGIN` yet; deploy Netlify first.

## 3) Deploy the frontend on Netlify

1. Sign in to https://netlify.com and import the same GitHub repository.
2. Set **Base directory** to `frontend`.
3. Leave the build command empty.
4. Set **Publish directory** to `.` (the frontend folder itself).
5. Deploy. Copy the site URL, e.g. `https://zoelscraper.netlify.app`.

## 4) Link the two services

A. In the GitHub project, open `frontend/config.js`.
B. Replace `https://YOUR-RENDER-SERVICE.onrender.com` with the exact Render service URL (no trailing slash).
C. Commit the change. Netlify should redeploy automatically.

Then in Render:
1. Open your web service → **Environment**.
2. Add `FRONTEND_ORIGIN` with your exact Netlify URL, e.g. `https://zoelscraper.netlify.app` (no trailing slash).
3. Save changes / redeploy.

If you use a custom Netlify domain, add that domain to `FRONTEND_ORIGIN` too, separated by a comma.

## 5) Test it

Open the Netlify URL, paste a public website URL, and press Scan site. Select direct video files and choose Download ZIP.

## Important limitations

- This tool only finds direct public video files linked in accessible HTML pages. It does not extract videos from protected players or protected HLS/DASH streams.
- It does not bypass logins, DRM, paywalls, CAPTCHAs, or other access controls. Only save content you own or have permission to download.
- Scan limits: 15 pages, 30 files, 100 MB per file, 500 MB total per ZIP.
- Some websites block automated requests or require JavaScript; they may not be scanned successfully.
- Render free services may sleep when idle and have resource/time limits. Large archives may fail; use a suitable paid server/worker for heavier workloads.
- This is a starter deployment, not a hardened public multi-user service. Before inviting public users, add authentication, per-user quotas, rate limiting, cleanup of temporary ZIP files, stronger SSRF/network isolation, and persistent job storage.
