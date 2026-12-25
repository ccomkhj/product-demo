import pytest

from edit_plan import build_plan
from fake_video import FakeVideo

# rec_start at 10 s; trimmed windows of 2 s, 6 s and 10 s.
TIMELINE = [
    {"event": "rec_start", "t_ms": 10_000},
    {"scene": "intro", "event": "start", "t_ms": 11_000},
    {"scene": "intro", "event": "end", "t_ms": 13_000},
    {"scene": "filters", "event": "start", "t_ms": 14_000},
    {"scene": "filters", "event": "end", "t_ms": 20_000},
    {"scene": "outro", "event": "start", "t_ms": 21_000},
    {"scene": "outro", "event": "end", "t_ms": 31_000},
]

# 10 + 30 characters: the 4 s of audio splits 1 s / 3 s.
INTRO = "Aaaa bbbb. Cccc dddd eeee ffff gggg hhhh."
# 26 + 18 characters.
FILTERS = "Use filters, e.g. by date. Dr. Smith said so."
OUTRO = "Thanks for watching."


def spec(intro=INTRO, filters=FILTERS, outro=OUTRO):
    return {
        "title": "Demo",
        "scenes": [
            {"id": "intro", "title": "Intro", "url": "u", "actions": [], "narration": intro},
            {"id": "filters", "title": "Filters", "url": "u", "actions": [], "narration": filters},
            {"id": "outro", "title": "Outro", "url": "u", "actions": [], "narration": outro},
        ],
    }


DURATIONS = {"intro": 4.0, "filters": 4.4, "outro": 2.0}


def cues_for(plan, scene_id):
    return [(c.start_s, c.end_s, c.text) for c in plan.cues if c.scene_id == scene_id]


def test_multi_sentence_scene_shares_its_audio_by_character_count():
    plan = build_plan(spec(), TIMELINE, DURATIONS, {None: FakeVideo()})

    assert cues_for(plan, "intro") == [
        pytest.approx((0.0, 1.0, "Aaaa bbbb.")),
        pytest.approx((1.0, 4.0, "Cccc dddd eeee ffff gggg hhhh.")),
    ]


def test_abbreviations_do_not_split_sentences():
    plan = build_plan(spec(), TIMELINE, DURATIONS, {None: FakeVideo()})

    # intro holds for its 4 s of audio, so filters starts at 4 s.
    assert cues_for(plan, "filters") == [
        pytest.approx((4.0, 6.6, "Use filters, e.g. by date.")),
        pytest.approx((6.6, 8.4, "Dr. Smith said so.")),
    ]


def test_single_sentence_scene_gets_one_cue_for_its_audio_not_its_padding():
    plan = build_plan(spec(), TIMELINE, DURATIONS, {None: FakeVideo()})

    # outro: 10 s of video vs 2 s of audio is padded to 10/1.5 s, but the cue
    # only covers the spoken 2 s, starting after intro (4 s) + filters (4.4 s).
    assert plan.scenes[2].fit.strategy == "pad"
    assert cues_for(plan, "outro") == [pytest.approx((8.4, 10.4, "Thanks for watching."))]


def test_padding_an_earlier_scene_pushes_later_cues_back_by_the_padded_amount():
    unpadded = build_plan(spec(), TIMELINE, DURATIONS, {None: FakeVideo()})
    # 9 s of intro video against 4 s of audio: 1.5x leaves 6 s, so 2 s of silence.
    padded = build_plan(spec(), TIMELINE, DURATIONS, {None: FakeVideo({(1.0, 3.0): 9.0})})

    assert padded.scenes[0].fit.pad_s == pytest.approx(2.0)
    assert cues_for(padded, "intro") == cues_for(unpadded, "intro")
    later = [c for c in unpadded.cues if c.scene_id != "intro"]
    later_padded = [c for c in padded.cues if c.scene_id != "intro"]
    assert [c.start_s for c in later_padded] == pytest.approx([c.start_s + 2.0 for c in later])
    assert [c.end_s for c in later_padded] == pytest.approx([c.end_s + 2.0 for c in later])
    assert [c.text for c in later_padded] == [c.text for c in later]


def test_cues_cover_every_scene_in_spec_order():
    plan = build_plan(spec(), TIMELINE, DURATIONS, {None: FakeVideo()})

    assert [c.scene_id for c in plan.cues] == ["intro", "intro", "filters", "filters", "outro"]
    starts = [c.start_s for c in plan.cues]
    assert starts == sorted(starts)


def test_scene_lengths_and_cue_offsets_snap_to_whole_frames_at_30fps():
    # intro: hold, 3.969 s of audio -> 119 frames (3.9667 s); filters: speed-up, 4.41 s
    # -> 132 frames (4.4 s); outro: padded to 10/1.5 s = 200 frames.
    plan = build_plan(
        spec(), TIMELINE, {"intro": 3.969, "filters": 4.41, "outro": 2.0}, {None: FakeVideo()}
    )

    assert [s.frames for s in plan.scenes] == [119, 132, 200]
    assert [s.scene_s for s in plan.scenes] == pytest.approx([119 / 30, 132 / 30, 200 / 30])
    assert [s.offset_s for s in plan.scenes] == pytest.approx([0.0, 119 / 30, 251 / 30])
    assert plan.total_s == pytest.approx(451 / 30)
    assert cues_for(plan, "outro") == [
        pytest.approx((251 / 30, 251 / 30 + 2.0, "Thanks for watching."))
    ]


def test_a_cue_never_runs_past_its_frame_rounded_scene():
    # 3.969 s of audio in a scene cut at 119 frames (3.9667 s): compose trims the audio there
    plan = build_plan(
        spec(), TIMELINE, {"intro": 3.969, "filters": 4.41, "outro": 2.0}, {None: FakeVideo()}
    )

    ends = {s.id: s.end_s for s in plan.scenes}
    assert all(c.end_s <= ends[c.scene_id] + 1e-9 for c in plan.cues)
    assert cues_for(plan, "intro")[-1][1] == pytest.approx(119 / 30)
