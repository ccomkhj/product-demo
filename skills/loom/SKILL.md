---
name: loom
description: Upload a finished product-demo video to Loom and hand back the share link. Use when the user wants to share a demo, put it on Loom, or get a link to send.
argument-hint: "[demo slug]"
---

# Share on Loom

Uploads a demo video to the user's Loom library and returns its share link. Loom has no
upload API, so the upload goes through Loom's website in the Chrome DevTools MCP browser,
the same browser that records demos (`mcp__chrome-devtools__*`; if the tools are deferred,
load `new_page`, `take_snapshot`, `click`, `upload_file`, `wait_for`, `evaluate_script`,
`navigate_page` and `close_page` with ToolSearch). Nothing in `demos/<slug>/` is changed.

## 1. Pick the video

Find the demo folder from the request: `demos/<slug>/` under the current working directory.
With no slug given, list the demos that hold a `<slug>.mp4`: use the only one, otherwise ask
which (newest first). Upload `<slug>-post.mp4` when it exists, else `<slug>.mp4`, and tell
the user which one in one line. A path to any other `.mp4` in the request wins.

## 2. Open Loom

`new_page` with `https://www.loom.com/looms/videos`. The result shows where it landed:

- `/looms/videos`: signed in, go on.
- `/login`: the user signs in and you carry on by yourself, in the same turn. Say in one line:
  "Sign in to Loom in the Chrome window that just opened; the upload starts by itself." Then
  run this until it returns a `loom.com/looms` address:

  ```
  evaluate_script({ pageId, waitForStableDom: false, function: "async () => { for (let i = 0; i < 50; i++) { if (location.hostname.endsWith('loom.com') && location.pathname.startsWith('/looms')) break; await new Promise((r) => setTimeout(r, 1000)); } return location.href; }" })
  ```

  `Execution context was destroyed` means the sign-in moved to another page: run it again. A
  sign-in that ends on another signed-in Loom page (such as `/home`): `navigate_page` to the
  library. After 5 minutes without a sign-in, stop and tell the user to run the skill again.
  Ask nothing else while waiting, and never enter credentials or pick an account for them.
  The browser remembers the sign-in for next time.

If `new_page` fails with `The browser is already running`, another Claude session holds the
recording browser. Ask the user to close that Chrome window (or that session), then retry.
Never stop it yourself.

## 3. Upload

The library snapshot is long. Save each one with `filePath: "demos/.loom-snap.txt"` (the MCP
writes only under the working directory) and grep it for the labels below; delete the file
at the end. Uids change between snapshots, so resolve each target from a fresh one.

1. `click` the "Create new video" button, snapshot, then `click` the "Upload a video" menu
   item. An "Upload video" dialog opens.
2. Snapshot, then `upload_file` on the dialog's "browse files" button with the video's
   absolute path. The dialog lists the file.
3. Snapshot. Note the access button next to the upload button ("Public" means anyone with the
   link can watch) and leave it as it is unless the user asked for another. When it says "Public"
   and the video shows something internal (a signed-in app, a private repository, customer or
   company data), ask the user who may watch it before you go on. `click` "Upload 1 file".
4. `wait_for` the text `Upload complete` with a 300000 ms timeout.

Stop and tell the user, in plain words, when Loom shows instead:

- An upgrade prompt: uploading a file needs a Loom Business plan or higher.
- An error on the file: quote it.

## 4. Hand over

Snapshot once more and find the link named after the file, whose URL is the share link,
`https://www.loom.com/share/<id>`. It can appear some seconds after `Upload complete`:
snapshot again until it is there. Then `close_page` the tab you opened. Reply with the link on its own line, the file that
was uploaded and who can view it (the access noted in step 3; the user changes it under
Share on the video's page).
