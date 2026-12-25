# PR report

Settle first what the viewer does with it, because it decides the scenes. Ask when the request
doesn't say:

| Scene, in this order | Decides whether to merge | Is told what shipped (team, customer, management) |
|---|---|---|
| **Verdict**: what the PR changes, in one sentence, with a picture of it, and whether it is merged | and how many things the viewer must do | and what they gain |
| **Why**: what went wrong or was missing without it | yes | yes |
| **Before and after**: one real input, with the output of the base and of the branch side by side. Run both, or take them from a test that shows both. A change to instructions or text: quote both versions | yes | yes |
| **Behaviour changes**, one scene each. Refactors share one line in the report | riskiest first | most useful first |
| **Limits**: what a test showed against it, what is unproven, what is still open | each, with the check that would settle it | one short closing scene, with what they have to do; say "nothing" only when someone confirmed it |
| **Your checks**: each as an action, where to do it, and what passing looks like | yes | no |

Your own checks, approvals and what the PR cost to run are for the user in chat, not on the stage of the second
viewer or in `report.md`.

Read the PR's comments as well as its diff: reviews often hold the only real runs. For a merged PR, check that
the change is still on the main branch. Prove every claim from the code or a run, not from the PR's
description, which may be older than its last commit; what only the description says is left out, or
said as "the author reports". `report.md` names the proof beside each claim.

## Exhibits

Every scene's exhibit (`stage-page.md`, "Storyboard first") comes from the PR or a run of it. The viewer has not
read the code, so show what the change does before how it is written:

- **What moved, was added or is blocked now**: blocks or a flow, the same picture before and after.
- **What a file is for**: one line in plain words, not its path. Leave out test files and
  their names.
- **A diff hunk** (at most 8 lines, with its `file:line`) only when those words are the change
  themselves, such as a new message or limit. A line cut out of its function explains nothing.
- **A real output**, or what a check found, in plain words. The part that differs is shown whole and highlighted; with
  it behind an "…", before and after look the same. When it
  is longer than a sentence, show the sentence that matters large and say what the rest covers. For a screen: a real
  screenshot of base and of branch with the same sample data (`redact` can't hide a name in the tour), cropped to what
  changed and labelled as a screenshot.

Use real names from the data the user may show this viewer. Label sample data as sample. A result from a small test
is shown with its size ("14 questions, 3 tries each"), and what got worse stands beside what got better.

## Layout

A PR is mostly words and flows, so its figure is 2D, with `<body class="indexed">` (`assets/stage.css`) in place of
the skeleton's `.steps`: a slim index at the side names the scenes by subject ("Preview warns about open orders"),
and a click on a subject opens its exhibit on the rest of the stage. Here the index entry is the subject, so it is
the reveal. A second reveal within the scene is a click on the exhibit. Before the first click the stage
shows the verdict's picture.

Done when every behaviour change in the diff has a scene or is listed as left out, and every
claim has an exhibit.
