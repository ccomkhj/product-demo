# 0012: Several named own voices, picked by the demo's language

Status: accepted (2026-12-22). Amends ADR-0008. Amended by ADR-0013.

## Context

ADR-0008 registers one `own_voice`. A user who makes demos in English and German had to record
over it, or let one sample speak both. We want them to prepare a voice per language once and
never be asked about it again, unless the choice is truly ambiguous.

## Decision

The registry holds `voices`, a map from a name to a recording with its transcript and language.
A spec selects one with `voice.profile`. Names are slugs because they become file names.

`own_voice.py --status --language <language>` picks the voice. One pure function
(`select_voice` in `scripts/voice_config.py`) holds the rules, so the agent copies a result and
doesn't interpret rules from a document. A language match beats the saved default voice, because
a sample sounds most natural in the language it was recorded in. Without a match, one sample may
still speak the other language, so that is not a reason to ask or to record.

The old top-level `own_voice` entry is read as the voice named `own_voice`. The next recording
moves it into `voices` and keeps its audio. Reading never rewrites the registry.

The offer to record appears only on a machine that can clone. Elsewhere Kokoro is used
without a question.

## Consequences

Existing specs and defaults with `profile: own_voice` work without a new recording. After the
move, an older version of the plugin no longer finds the voice. Two voices in one language lead
to one question per demo unless one of them is the saved default. A preview needs the model, so
the first one downloads it.
