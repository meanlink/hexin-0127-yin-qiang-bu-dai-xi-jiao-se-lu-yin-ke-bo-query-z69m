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
