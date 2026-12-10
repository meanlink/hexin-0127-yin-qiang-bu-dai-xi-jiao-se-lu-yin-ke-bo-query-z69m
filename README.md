# 印腔 · 布袋戏角色录音可播查询

布袋戏角色口白录音 → 字幕范围内可播的指定角色口白样片

## 工作台命令

| 操作 | HTTP / CLI 命令 | 主输入 | 结果字段 |
|---|---|---|---|
| 角色行当 | `puppet-character` | name, lineage, role_type | credit_line, type_verified |
| 口白录音实测 | `puppet-take` | duration_ms, pitch_hz, rasp, cadence | timbre, key_space |
| 口白可播授权 | `voice-license` | territory, end_ms, enabled, owner | valid_mode, licensed_end |
| 校过字幕区间 | `caption-strip` | start_ms, end_ms, caption | caption_span, evidence_type |
| 可试听样片 | `voice-sample` | carrier, read_enabled | start, stop, sample_mode |

首次启动需要 Python 3.11.2，无需安装依赖。数据库默认写到 `data/service.sqlite3`。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app commands --role operator
python3 -m app call inspect-voice-sample --body '{"ref": "sample-lantern"}' 
python3 -m unittest
pytest -q
docker compose up -d --build --wait
```

HTTP 的 `POST /session` 接收 `role` 与 `password`，业务指令由 `POST /commands/<命令>` 执行。观测、操作、管理角色的本地开发密码依次为 `viewer-demo`、`operator-demo`、`admin-demo`。

每个业务命令都有 `inspect-`、`history-`、`withdraw-` 和 `list-` 对应入口。首次登记使用 0 版；更新携带 `expected_revision`。查询会逐层核对发布或撤回记录。只有管理角色可撤回记录，历史读取限于操作和管理角色。

运行说明见 [HTTP 命令](docs/http.md)、[持久化](docs/persistence.md)、[业务操作](docs/workflow.md)。采用 MIT 许可证。


## 在线接口

按角色名、口白词和声线实测向量找样片，并将可播范围裁剪到字幕和最新授权的交集。操作员签发指定毫秒区间的试听签，访问时重新检查授权。

```sh
python3 -m app call search-role-voice --body '{"character": "灯伯", "territory": "馆内", "spoken": "风灯", "pitch_hz": 150, "rasp": 57, "cadence": 108}'
```

确认数据的在线传播时，查询 `inspect-voice` 可读取持久化回执。
