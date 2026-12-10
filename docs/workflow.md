# 业务操作路径

布袋戏角色口白录音 → 字幕范围内可播的指定角色口白样片

| 接续来源 | 操作 | 可核验结果 |
|---|---|---|
| 上游登记 | `puppet-character` | `{"credit_line": "伏浪班 · 灯伯", "type_verified": 1}` |
| characters | `puppet-take` | `{"timbre": "husky", "key_space": "short"}` |
| takes | `voice-license` | `{"valid_mode": "licensed", "licensed_end": 6500}` |
| takes | `caption-strip` | `{"caption_span": 3600, "evidence_type": "spoken"}` |
| licenses、captions | `voice-sample` | `{"start": 1000, "stop": 4600, "sample_mode": "playable"}` |

先执行 `python3 -m app demo`。示例会在临时数据库内重放当前结果、传入脏输入、撤回源记录、重新读取下游结果。`fixtures/desk.json` 可作为真实输入格式示例。


`issue-voice-clip` 需要操作员，用于签发指定地域内的时间段。`verify-voice-clip` 重新检查地域、样片版次及授权与字幕的当前交集。许可截短时，完全处于新窗内的旧试听签可继续使用。

## 双段听辨签

灯伯「风灯」听辨课使用 `search-lesson-voice` 做双段选片：先把同一 `(takes_ref, caption_ref)` 下的重复样片登记折叠为一个规范口白截，再按原录分组，每条原录至多入选一截，最后取两条不同原录。场景夹具由 `python3 -m app seed-lesson` 安装，包含 256 份样片，其中 253 份是甲录开场的重登件。

| 操作 | 角色 | 可核验结果 |
|---|---|---|
| `search-lesson-voice` / `select-lesson-pair` | viewer+ | `clips` 恰好两条、`recording_ref` 不同；`summary.duplicate_registrations=253` |
| `issue-lesson-ticket` | operator/admin | 32 位 `ticket`；`lesson_ticket_clips` 保存签发时起止毫秒和版次快照 |
| `inspect-lesson-ticket` | viewer+ | 不重新判定播放；按原签号返回签发时两段和 `clip_ms` |
| `verify-lesson-ticket` | viewer+ | 逐段返回当前 `playable/stopped` 与原因；撤校后甲段停播、乙段照播 |

签发重试同时支持 HTTP `Idempotency-Key` 与领域层 `(lesson_ref, request_digest)` 幂等。撤校发生在签发之后时，回查和重试都读取原快照；系统不会改选同一原录的另一截。`scripts/issue_lesson_ticket.py` 重放完整场景并生成 `data/lesson-ticket-receipt.json`。
