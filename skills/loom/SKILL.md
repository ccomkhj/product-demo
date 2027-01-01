---
name: loom
description: Upload a finished product-demo video to Loom and hand back the share link. Use when the user wants to share a demo, put it on Loom, or get a link to send.
argument-hint: "[demo slug]"
---

# Share on Loom

Uploads a demo video to the user's Loom library and returns its share link. There are two
routes: Loom's tools in the Atlassian MCP server, and Loom's website in the recording browser
for users without that server. Nothing in `demos/<slug>/` is changed.

## 1. Pick the video

Find the demo folder from the request: `demos/<slug>/` under the current working directory.
With no slug given, list the demos that hold a `<slug>.mp4`: use the only one, otherwise ask
which (newest first). Upload `<slug>-post.mp4` when it exists, else `<slug>.mp4`, and tell
the user which one in one line. A path to any other `.mp4` in the request wins.

## 2. Settle who may watch

A new video gets the Loom workspace's default access, often "anyone with the link". When the
video shows something internal (a signed-in app, a private repository, customer or company
data) and the user has not said who may watch, ask before uploading: Only me · My workspace ·
Anyone with the link. Otherwise keep the default.

## 3. Pick the route

Look for the Atlassian MCP tools with ToolSearch (`atlassian discover executeWrite
executeDestructive getAccessibleAtlassianResources`); their prefix depends on the name the user gave the server.

- Tools present, and `getAccessibleAtlassianResources` lists a site with the product `loom`: use
  **route A** with that site's `cloudId`. Several such sites: ask which one.
- Otherwise: use **route B**, and say why in one line.

## Route A: the Atlassian MCP server

`discover` shows the current inputs of each operation below; trust it over this page.

1. `executeWrite` `createLoomObjectUpload` with `fileName`, `contentType: "video/mp4"` and
   `fileSizeBytes`. It returns `putUrl`, temporary keys in `awsSigV4`, and a `completionPayload`.
2. Send the file with the command below. Stop if the host of `putUrl` is not under
   `amazonaws.com`. Write each `:` in the URL's path as `%3A`, the form S3 signs. Keep the
   keys on stdin as shown, so other programs can't see them, and out of your reply.

   ```bash
   curl -sS -K - -T "<absolute path of the video>" -w '%{http_code}\n' <<'EOF'
   url = "<putUrl>"
   user = "<accessKeyId>:<secretAccessKey>"
   aws-sigv4 = "aws:amz:<region>:s3"
   header = "x-amz-security-token: <sessionToken>"
   header = "Content-Type: video/mp4"
   EOF
   ```

   Go on only after `200`. On an error, repeat steps 1 and 2 once: the keys expire, and a long
   token is easy to miscopy.
3. `executeWrite` `publishLoomObject` with `keyPath` and `fileName` from `completionPayload`
   (the upload response may call this operation by another name). It returns the share link,
   `https://www.loom.com/share/<id>`. Never repeat this step on an unclear result, because that
   can make a second video: have the user look in their Loom library.
4. Only when the user chose the access in section 2: `executeDestructive`
   `updateLoomObjectVisibility` with the link as `identifier` and `OWNER`, `WORKSPACE` or
   `PUBLIC`. Publishing has no access setting, so the default applies until this call succeeds.
   If it fails, say first in your reply that the video still has the default access.

When step 1 or 2 keeps failing, quote the error and offer route B.

## Route B: Loom's website

This uses the Chrome DevTools MCP browser, the same one that records demos
(`mcp__chrome-devtools__*`; if the tools are deferred, load `new_page`, `take_snapshot`, `click`,
`upload_file`, `wait_for`, `evaluate_script`, `navigate_page` and `close_page` with ToolSearch).

### Open Loom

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

### Upload

The library snapshot is long. Save each one with `filePath: "demos/.loom-snap.txt"` (the MCP
writes only under the working directory) and grep it for the labels below; delete the file
at the end. Uids change between snapshots, so resolve each target from a fresh one.

1. `click` the "Create new video" button, snapshot, then `click` the "Upload a video" menu
   item. An "Upload video" dialog opens.
2. Snapshot, then `upload_file` on the dialog's "browse files" button with the video's
   absolute path. The dialog lists the file.
3. Snapshot. Note the access button next to the upload button ("Public" means anyone with the
   link can watch) and change it when the user chose another in section 2. `click` "Upload 1 file".
4. `wait_for` the text `Upload complete` with a 300000 ms timeout.

Stop and tell the user, in plain words, when Loom shows instead:

- An upgrade prompt: uploading a file needs a Loom Business plan or higher.
- An error on the file: quote it.

### Get the link

Snapshot once more and find the link named after the file, whose URL is the share link,
`https://www.loom.com/share/<id>`. It can appear some seconds after `Upload complete`:
snapshot again until it is there. Then `close_page` the tab you opened.

## 4. Hand over

Reply with the link on its own line, the file that was uploaded and who can view it: the access
you set or saw, else "your Loom workspace's default". The user changes it under Share on the
video's page. After route B for lack of the Atlassian tools, add one line: with the optional
Loom connection in the README, the next upload needs no browser.
