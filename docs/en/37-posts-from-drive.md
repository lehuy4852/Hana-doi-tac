# Posting to Pages from Google Drive links

The **Posts** page in the side menu. Paste a link once; Hana posts on time.

## Set up once

1. **Connect the Pages:** Connections → Facebook Messenger → Log in with Facebook and pick the Pages. The Facebook app must be **Live**, or almost nobody sees the posts.
2. **Google API key:** Google Cloud → enable the **Google Drive API** → Credentials → Create API key → restrict it to the Google Drive API. Paste it in Posts → **Drive links**.

## One folder per Page

Make a folder on Drive, right-click → **Share** → **Anyone with the link** → **Viewer** → **Copy link**, paste it beside the Page and press Save. Anyone with the link can see it, so keep only media about to be posted.

```
POSTS - Page name            <- paste the link of this folder
   26-12 19h00               <- one folder per post, name = day-month and time
      1.jpg  2.jpg           <- 1 to 10 photos, in name order
      caption                <- Google Doc or .txt
   27-12 20h30 opening day
      video.mp4  caption     <- or 1 video
   POSTED                    <- Hana skips it
```

- 24-hour time, in the timezone set in Settings. No year needed.
- JPG, PNG or GIF photos up to 15 MB. Video up to 300 MB; a vertical video of 3 to 90 seconds goes up as a Reel.
- Hana reads the folder every 15 minutes, and once more right before posting. Make changes on Drive.

## When Hana does not post on its own

- No time, no caption, no media, or photos and video mixed.
- The time had already passed when the link was pasted. Open the post and press **Post now**.
- Hana was off for more than 2 hours after the time.
- The last attempt failed. Check the Page for the post first, then press **Post now**.

## Telling a Zalo group when a Page needs a person

**Zalo assistant** card → **Alerts to a Zalo group**: pick the connected Zalo account and a group it is in, then **Turn on and send a test**. When a customer complains or asks what the assistant cannot answer, Hana sends a holding line, stops the assistant in that chat and posts to the group. One alert per customer per 30 minutes at most; a complaint after a question still rings.
