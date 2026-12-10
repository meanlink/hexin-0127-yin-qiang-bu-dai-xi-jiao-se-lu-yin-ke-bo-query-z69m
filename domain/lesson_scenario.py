"""Stable 灯伯「风灯」听辨课 fixture.

The counts in the scenario are part of the acceptance data:

* two original recordings: 甲录 and 乙录;
* three corrected, in-venue licensed strips: 甲开场, 甲收尾, 乙开场;
* 256 registered samples total;
* 253 of those samples are later re-registrations of the same 甲开场 strip.

The canonical 甲开场 sample plus the 253 re-registrations make 254 sample
rows point at one canonical strip.  Selection must collapse those rows and
still reserve one slot for each original recording.
"""
from domain import captions, characters, licenses, samples, takes

LESSON_REF = "lesson-dengbo-fengdeng-20261210"
QUERY = {
    "character": "灯伯",
    "territory": "馆内",
    "spoken": "风灯",
    "pitch_hz": 150,
    "rasp": 57,
    "cadence": 108,
}

CHARACTER = {
    "ref": "lesson-lantern-bo",
    "name": "灯伯",
    "lineage": "伏浪班",
    "role_type": "老生",
}

JIA_TAKE = {
    "ref": "take-lantern-jia",
    "duration_ms": 12000,
    "pitch_hz": 150,
    "rasp": 57,
    "cadence": 108,
    "characters": CHARACTER["ref"],
}

JIA_LICENSE = {
    "ref": "license-lantern-jia",
    "territory": "馆内",
    "end_ms": 11800,
    "enabled": True,
    "owner": "伏浪班",
    "takes": JIA_TAKE["ref"],
}

JIA_OPEN_CAPTION = {
    "ref": "caption-lantern-jia-open",
    "start_ms": 800,
    "end_ms": 2600,
    "caption": "风灯——来人哪，渡口这边！",
    "takes": JIA_TAKE["ref"],
}

JIA_CLOSE_CAPTION = {
    "ref": "caption-lantern-jia-close",
    "start_ms": 8200,
    "end_ms": 10400,
    "caption": "好，风灯我替你守到天明。",
    "takes": JIA_TAKE["ref"],
}

JIA_OPEN_SAMPLE = {
    "ref": "sample-lantern-jia-open",
    "carrier": "soundcart-jia-master",
    "read_enabled": True,
    "licenses": JIA_LICENSE["ref"],
    "captions": JIA_OPEN_CAPTION["ref"],
}

JIA_CLOSE_SAMPLE = {
    "ref": "sample-lantern-jia-close",
    "carrier": "soundcart-jia-master",
    "read_enabled": True,
    "licenses": JIA_LICENSE["ref"],
    "captions": JIA_CLOSE_CAPTION["ref"],
}

YI_TAKE = {
    "ref": "take-lantern-yi",
    "duration_ms": 9000,
    "pitch_hz": 168,
    "rasp": 64,
    "cadence": 126,
    "characters": CHARACTER["ref"],
}

YI_LICENSE = {
    "ref": "license-lantern-yi",
    "territory": "馆内",
    "end_ms": 8600,
    "enabled": True,
    "owner": "伏浪班",
    "takes": YI_TAKE["ref"],
}

YI_OPEN_CAPTION = {
    "ref": "caption-lantern-yi-open",
    "start_ms": 1200,
    "end_ms": 3600,
    "caption": "风灯一亮，老夫这就开门。",
    "takes": YI_TAKE["ref"],
}

YI_OPEN_SAMPLE = {
    "ref": "sample-lantern-yi-open",
    "carrier": "soundcart-yi-master",
    "read_enabled": True,
    "licenses": YI_LICENSE["ref"],
    "captions": YI_OPEN_CAPTION["ref"],
}

DUPLICATE_REREGISTRATIONS = 253
IDEMPOTENCY_KEY = "lesson-dengbo-fengdeng-20261210-issue"
WITHDRAWN_CAPTION_REF = JIA_OPEN_CAPTION["ref"]
WITHDRAW_REASON = "晚到的撤校记录：甲录开场字幕撤校"


def _apply_if_absent(module, conn, record, source):
    if module.current(conn, record["ref"]) is None:
        module.apply(conn, {**record, "source": source}, "operator")


def seed_lesson(conn, *, duplicate_count=DUPLICATE_REREGISTRATIONS, source="lesson-seed"):
    _apply_if_absent(characters, conn, CHARACTER, source)

    _apply_if_absent(takes, conn, JIA_TAKE, source)
    _apply_if_absent(takes, conn, YI_TAKE, source)

    _apply_if_absent(licenses, conn, JIA_LICENSE, source)
    _apply_if_absent(licenses, conn, YI_LICENSE, source)

    _apply_if_absent(captions, conn, JIA_OPEN_CAPTION, source)
    _apply_if_absent(captions, conn, JIA_CLOSE_CAPTION, source)
    _apply_if_absent(captions, conn, YI_OPEN_CAPTION, source)

    _apply_if_absent(samples, conn, JIA_OPEN_SAMPLE, source)
    _apply_if_absent(samples, conn, JIA_CLOSE_SAMPLE, source)
    _apply_if_absent(samples, conn, YI_OPEN_SAMPLE, source)

    duplicate_refs = []
    for index in range(1, duplicate_count + 1):
        ref = f"sample-lantern-jia-open-rereg-{index:03d}"
        duplicate_refs.append(ref)
        if samples.current(conn, ref) is None:
            samples.apply(
                conn,
                {
                    **JIA_OPEN_SAMPLE,
                    "ref": ref,
                    "source": f"同一截口白补登 {index:03d}",
                },
                "operator",
            )

    sample_count = conn.execute("SELECT COUNT(*) AS n FROM samples_current").fetchone()["n"]
    return {
        "lesson_ref": LESSON_REF,
        "character_ref": CHARACTER["ref"],
        "recordings": 2,
        "caption_strips": 3,
        "sample_registrations": int(sample_count),
        "duplicate_reregistrations": duplicate_count,
        "canonical_samples": 3,
        "expected_selected": [
            {
                "slot": "甲录",
                "recording_ref": JIA_TAKE["ref"],
                "segment_ref": JIA_OPEN_CAPTION["ref"],
                "sample_ref": JIA_OPEN_SAMPLE["ref"],
                "clip_ms": [JIA_OPEN_CAPTION["start_ms"], JIA_OPEN_CAPTION["end_ms"]],
            },
            {
                "slot": "乙录",
                "recording_ref": YI_TAKE["ref"],
                "segment_ref": YI_OPEN_CAPTION["ref"],
                "sample_ref": YI_OPEN_SAMPLE["ref"],
                "clip_ms": [YI_OPEN_CAPTION["start_ms"], YI_OPEN_CAPTION["end_ms"]],
            },
        ],
    }
