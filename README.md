# Instagram Auto-Unliker Script

A safe, automated Python script powered by [Playwright](https://playwright.dev/python/) to unlike all your liked posts on Instagram at once via your official Instagram activity page:
`https://www.instagram.com/your_activity/interactions/likes/`

---

## 🚀 Features

- **Persistent Session**: Log in once, and your session is saved locally in `./instagram_session` for future runs.
- **Visible Browser Window**: Watch the unliking process live in real-time.
- **Humanlike Delays & Batching**: Selects and unlikes in batches (e.g. 12 posts per batch) with randomized delays to prevent Instagram rate limiting / action blocks.
- **Auto-Scroll**: Automatically scrolls down as posts are unliked to load remaining liked posts.

---

## 📋 Prerequisites & Setup

### 1. Install Dependencies
Open your terminal / command prompt in this directory and run:

```bash
pip install -r requirements.txt
playwright install chromium
```

---

## 🏃 How to Run

Run the script using Python:

```bash
python instagram_unliker.py
```

### What happens when you run:

1. A Chromium browser window will open and navigate to `https://www.instagram.com/your_activity/interactions/likes/`.
2. **If you are not logged in**:
   - Log into your Instagram account in the browser window (complete any 2FA or security check if asked).
   - Once you see your Liked posts page, return to your terminal and **Press ENTER**.
3. The script will automatically:
   - Click **Select** on the page.
   - Select batches of liked posts with randomized human-like pauses.
   - Click **Unlike** and confirm the confirmation popup dialog.
   - Scroll down to load more liked posts and repeat until all posts are unliked!
