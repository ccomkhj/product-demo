# PR report

The viewer decides whether to merge. Order the report, and its scenes, by what they need
for that:

1. **Verdict**: what the PR changes, in one sentence, and how many things the viewer must do.
2. **Before and after**: one real input, with the output of the base and of the branch side by
   side. Run both, or take them from a test that shows both.
3. **Behaviour changes**, riskiest first, one scene each. Refactors share one line in the report.
4. **Unproven**: each open risk, with the check that would settle it.
5. **Your checks**: each as an action, where to do it, and what passing looks like.

## Exhibits

Every scene's exhibit (`stage-page.md`, "Storyboard first") comes from the PR: a diff hunk of at
most 8 lines with its `file:line`, a real output, or a test result. Highlight the words that
prove the claim. Label sample data as sample.

## Layout

A PR is words to read, so its figure is 2D. A slim index at the side names the scenes by subject ("Preview warns about open orders"). A
click on a subject opens its exhibit on the rest of the stage, at 1.2rem or larger. A figure is
the exhibit only when the change is a flow.

Done when every behaviour change in the diff has a scene or is listed as left out, and every
claim has an exhibit.
