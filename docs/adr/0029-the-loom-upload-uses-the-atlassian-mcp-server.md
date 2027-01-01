# 0029: The Loom upload uses the Atlassian MCP server

Status: accepted (2027-01-01). Supersedes ADR-0015, whose browser upload stays as the fallback.

## Context

ADR-0015 drove Loom's website because Loom had no way to upload a file. Atlassian's MCP server now
has Loom tools that do. A test on 2027-01-01 put a 31-second demo on Loom without a browser.

## Decision

**`/product-demo:loom` uploads through the Atlassian MCP server when the user has it.** It needs no
recording browser, which another session may hold, and no button labels, which a redesign changes.

**The server is optional.** Loom is one way to share a finished video, so setup does not ask for it;
the README suggests it. Without it the skill uses the website as before.

**The skill stays instructions only.** One `curl` command signs and sends the file, so there is still
no script, no stored token and no new dependency.

We rejected Wistia, whose MCP server can also upload a local file: users asked for a Loom link, and
a second host is a second thing to keep working.

## Consequences

Publishing has no access setting, so a video has the workspace's default access until a second call
changes it. The skill therefore asks who may watch an internal video before it uploads.

The temporary upload keys pass through the agent, so they end up in the local session log.

There are two routes to keep working. Drop the website when the server is common among users.
