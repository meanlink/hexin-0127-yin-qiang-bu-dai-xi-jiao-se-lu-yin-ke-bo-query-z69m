# 请求字段和参照关系

- `puppet-character` 读取 name, lineage, role_type，关联 无外部记录。示例请求 `{"ref": "old-lantern", "name": "灯伯", "lineage": "伏浪班", "role_type": "老生"}`。
- `puppet-take` 读取 duration_ms, pitch_hz, rasp, cadence，关联 characters。示例请求 `{"ref": "take-lantern", "duration_ms": 7800, "pitch_hz": 150, "rasp": 57, "cadence": 108, "characters": "old-lantern"}`。
- `voice-license` 读取 territory, end_ms, enabled, owner，关联 takes。示例请求 `{"ref": "voice-permit-lantern", "territory": "馆内", "end_ms": 6500, "enabled": true, "owner": "伏浪班", "takes": "take-lantern"}`。
- `caption-strip` 读取 start_ms, end_ms, caption，关联 takes。示例请求 `{"ref": "caption-lantern", "start_ms": 1000, "end_ms": 4600, "caption": "且慢，风灯照见渡口。", "takes": "take-lantern"}`。
- `voice-sample` 读取 carrier, read_enabled，关联 licenses, captions。示例请求 `{"ref": "sample-lantern", "carrier": "soundcart-L7", "read_enabled": true, "licenses": "voice-permit-lantern", "captions": "caption-lantern"}`。

## 双段听辨签

- `search-lesson-voice` / `select-lesson-pair` 读取 `lesson_ref`, `character`, `territory`, `spoken`, `pitch_hz`, `rasp`, `cadence`, `pair_size`。按原录和字幕截折叠重复样片，返回 `clips` / `segments`，每段含 `recording_ref`, `segment_ref`, `sample_ref`, `license_revision`, `segment_revision`, `clip_ms`, `score`, `registration_count`；`summary` 含 `canonical_segments`, `recordings`, `matching_sample_registrations`, `duplicate_registrations`。
- `issue-lesson-ticket` 接收与选片相同的查询字段和 `lesson_ref`，角色为 operator/admin。返回 `ticket`（32 位十六进制）与 `ticket_ref`（`LESSON-<大写签号>`），并把两段签发快照写入 `lesson_ticket_clips`。相同 `lesson_ref` 与请求摘要重复提交返回原签且带 `idempotent_replay: true`；HTTP 重试也可使用 `Idempotency-Key`。
- `inspect-lesson-ticket` 接收 `ticket`（32 位签号或 `LESSON-...` 展示号），只读取不可变快照，返回签发时的两段及各自 `start_ms` / `stop_ms`。
- `verify-lesson-ticket` 接收 `ticket`，在快照之外逐层重查当前样片、授权和字幕；每段返回 `status`（`playable` / `stopped`）、`playable`、`reason`、当前窗口和版次。顶层状态为 `fully_playable`、`partially_playable` 或 `stopped`。
- `list-lesson-tickets` 支持 `limit` 和 `after`，列出已签发签号。
