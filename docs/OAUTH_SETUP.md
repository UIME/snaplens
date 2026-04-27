# Google Drive OAuth — full setup guide

This is the longest part of getting Snaplens working — about 5 minutes of clicking
in the Google Cloud Console. You only do it once. After that, Snaplens uploads to
your Drive whenever you click Upload.

> **Why is this needed?** Google requires that desktop apps be **verified** to
> use Drive on behalf of arbitrary users. Verification is a months-long, expensive
> process aimed at companies. So instead, every individual user creates their own
> "OAuth client" — a free, instant alternative. This is what `rclone`, `gdrive`,
> Insync, and most other open-source Drive tools do.

You'll need:
- A Google account (any Gmail).
- A web browser.
- ~5 minutes.

## Step 1 — Create a Google Cloud project

1. Open <https://console.cloud.google.com/>.
2. Sign in with your Google account if asked.
3. At the very top of the page, click the **project picker** dropdown (it says
   "Select a project" or shows the name of an existing project — to the right of
   the "Google Cloud" logo).
4. In the popup, click **NEW PROJECT** (top-right of the popup).
5. **Project name:** type `snaplens` (or anything you like). Leave Location
   blank/default.
6. Click **CREATE**. Wait ~10 seconds — Google will show a notification that the
   project was created.
7. Click the project picker again and **select your new project** (you must do
   this — projects don't auto-switch after creation).

## Step 2 — Enable the Google Drive API

1. Open this direct link, with your project selected:
   <https://console.cloud.google.com/apis/library/drive.googleapis.com>
2. Make sure your **snaplens** project is selected at the top.
3. Click the big blue **ENABLE** button.
4. Wait ~5 seconds. The page changes to a "Google Drive API" management page —
   that means it's enabled.

## Step 3 — Configure the OAuth consent screen

This is where Google wants to know "who is this app, who's allowed to use it".

1. Open <https://console.cloud.google.com/auth>
2. If you see **"Google Auth Platform not configured yet"** — click **Get started**.
3. The wizard asks four sets of questions. Fill in:
   - **App information**
     - **App name:** `Snaplens`
     - **User support email:** your email
   - **Audience**
     - Choose **External** (the only option for personal Google accounts).
       *Internal* only appears for Google Workspace organizations.
   - **Contact information**
     - **Developer contact email:** your email
   - **Finish:** check the box agreeing to Google's API Services User Data Policy →
     click **Continue** → click **Create**.

### Step 3b — Add yourself as a Test user

Without this, Google will refuse to log you into your own app, with an
"access blocked: this app's request is invalid" error.

1. In the left sidebar, click **Audience**.
2. Scroll to the **Test users** section.
3. Click **+ Add users**.
4. Type your Google email and click **Save**.

Verify: you should now see your email in the **Test users** list.

## Step 4 — Create the OAuth client

1. In the left sidebar, click **Clients**.
2. Click **+ Create client**.
3. **Application type:** select **Desktop app** (do **not** pick "Web application"
   — that's for hosted apps and won't work with Snaplens).
4. **Name:** `Snaplens Desktop` (or anything).
5. Click **Create**.
6. A popup appears with your `Client ID` and `Client secret`. Click
   **Download JSON**.
7. Save the file — Google names it something like
   `client_secret_<long-random-id>.apps.googleusercontent.com.json`. You don't
   have to rename it.

## Step 5 — Tell Snaplens where the JSON is

You have two options:

### Option A — Use the in-app wizard (recommended)

1. In Snaplens, click `?` (top right of the panel).
2. Click **🔐 OAuth setup wizard**.
3. **Drag the downloaded JSON file** onto the drop zone at the bottom of the
   wizard. (Or click *Browse...* and pick it.)
4. The wizard copies it into the Snaplens project folder and confirms with
   "✔ Ready: ..."

### Option B — Manually copy the file

Place the downloaded JSON next to `run.bat` / `run.sh` in your Snaplens folder.
Snaplens automatically picks up any file matching `client_secret*.json` from the
project root.

## Step 6 — First Drive sign-in

1. In Snaplens, click **Change folder…** in the toolbar.
2. Your default browser opens with Google sign-in.
3. Sign in with your Google account (the same one you added as a Test user).
4. You'll see a warning: **"Google hasn't verified this app"**. Click
   **Advanced** → **Go to Snaplens (unsafe)**. This is normal and only happens
   for personal OAuth clients.
5. Approve the requested permissions (Snaplens needs access to your Drive files).
6. The browser redirects to a "you can close this tab" page. Snaplens picks up
   the auth and shows your Drive folders.

You're done! Snaplens now uploads to your chosen folder.

## Common errors and fixes

| Symptom | Cause | Fix |
|---|---|---|
| "Access blocked: This app's request is invalid" | You weren't added as a Test user | Step 3b above. |
| "Error 400: redirect_uri_mismatch" | You picked "Web application" in step 4 | Delete the OAuth client, repeat with **Desktop app**. |
| "client_secret.json not found" inside Snaplens | Wizard couldn't find the file | Manually drop the JSON into the Snaplens project folder (next to `run.bat`). |
| Browser opens but never returns | Pop-up blocker / firewall / port already in use | Close the browser tab and click *Change folder* again — Snaplens will use a different port. |
| Wrong Google account is signed in | Browser is still logged into another Google account | Sign out of that account in the browser, then click Snaplens *Change folder* again, OR use **Help → Switch account**. |

## Switching to a different Google account later

1. In Snaplens, click `?` (Help).
2. Click **Switch account**. Browser opens, you pick a different account.

The old account's tokens are forgotten. Your screenshots remain locally; only
the upload destination changes.

## Removing your OAuth client

If you ever want to revoke Snaplens' access:

1. Open <https://myaccount.google.com/permissions>
2. Find **Snaplens** in the list.
3. Click it → **Remove access**.

You can also delete the entire Google Cloud project (Console → IAM & Admin →
Settings → Shut Down) which terminates everything in 30 days.
