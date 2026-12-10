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

## 灯伯「风灯」双段听辨课

`search-lesson-voice`（别名 `select-lesson-pair` / `search-dual-voice`）按原录（`takes_ref`）和校字幕截去重：253 份甲录开场重登件只算同一截，每组原录先选得分最高的一截，再保证双段分别来自两条原录。返回的 `summary` 会列出样片登记数、规范截数和折叠的重登数。

```sh
python3 -m app --database data/service.sqlite3 seed-lesson
python3 -m app --database data/service.sqlite3 call search-lesson-voice --role viewer \
  --body '{"lesson_ref":"lesson-dengbo-fengdeng-20261210","character":"灯伯","territory":"馆内","spoken":"风灯","pitch_hz":150,"rasp":57,"cadence":108}'
```

`issue-lesson-ticket`（别名 `issue-dual-voice-ticket`）把选中的两截、原录、样片、字幕版次和起止毫秒写入不可变的 `lesson_tickets` / `lesson_ticket_clips` 快照。相同 `lesson_ref` 与请求摘要的重试，或相同 `Idempotency-Key` 的 HTTP 重试，都返回原签，不会重复发签，也不会在撤校后改选甲录收尾。

```sh
python3 -m app --database data/service.sqlite3 call issue-lesson-ticket --role operator \
  --request-key lesson-dengbo-fengdeng-20261210-issue \
  --body '{"lesson_ref":"lesson-dengbo-fengdeng-20261210","character":"灯伯","territory":"馆内","spoken":"风灯","pitch_hz":150,"rasp":57,"cadence":108}'

python3 -m app --database data/service.sqlite3 call inspect-lesson-ticket --role viewer \
  --body '{"ticket":"<32位签号>"}'
python3 -m app --database data/service.sqlite3 call verify-lesson-ticket --role viewer \
  --body '{"ticket":"<32位签号>"}'
```

一键重放 256 份样片、40 次选片计时、签发、晚到撤校和丢回音重试，并写出 `data/lesson-ticket-receipt.json`：

```sh
python3 scripts/issue_lesson_ticket.py --reset
```

最近一次本地重放中，40 次 `select-lesson-pair` 命令调用均低于 8ms（中位数约 3.95ms，最大约 6.48ms）；逐次耗时和撤校/回查结果保存在回执中。

本场景的已签发签号为 `d59e15504bf9bc9c6f9055714f56d581`（展示号 `LESSON-D59E15504BF9BC9C6F9055714F56D581`）：甲录选 `caption-lantern-jia-open` 的 `800–2600ms`，乙录选 `caption-lantern-yi-open` 的 `1200–3600ms`。甲录开场字幕随后被撤校，`verify-lesson-ticket` 返回 `partially_playable`：甲段 `stopped/caption_withdrawn`，乙段 `playable`；`inspect-lesson-ticket` 仍返回签发时的两段和毫秒区间。
