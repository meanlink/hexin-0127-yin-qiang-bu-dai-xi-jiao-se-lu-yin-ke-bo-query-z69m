# 请求字段和参照关系

- `puppet-character` 读取 name, lineage, role_type，关联 无外部记录。示例请求 `{"ref": "old-lantern", "name": "灯伯", "lineage": "伏浪班", "role_type": "老生"}`。
- `puppet-take` 读取 duration_ms, pitch_hz, rasp, cadence，关联 characters。示例请求 `{"ref": "take-lantern", "duration_ms": 7800, "pitch_hz": 150, "rasp": 57, "cadence": 108, "characters": "old-lantern"}`。
- `voice-license` 读取 territory, end_ms, enabled, owner，关联 takes。示例请求 `{"ref": "voice-permit-lantern", "territory": "馆内", "end_ms": 6500, "enabled": true, "owner": "伏浪班", "takes": "take-lantern"}`。
- `caption-strip` 读取 start_ms, end_ms, caption，关联 takes。示例请求 `{"ref": "caption-lantern", "start_ms": 1000, "end_ms": 4600, "caption": "且慢，风灯照见渡口。", "takes": "take-lantern"}`。
- `voice-sample` 读取 carrier, read_enabled，关联 licenses, captions。示例请求 `{"ref": "sample-lantern", "carrier": "soundcart-L7", "read_enabled": true, "licenses": "voice-permit-lantern", "captions": "caption-lantern"}`。
