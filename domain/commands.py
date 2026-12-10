"""CLI and HTTP command table for 印腔 · 布袋戏角色录音可播查询."""
from domain import characters, takes, licenses, captions, samples
from domain import lesson

ALL = ("viewer", "operator", "admin")
TEAM = ("operator", "admin")
ADMIN = ("admin",)

OPERATIONS = {
    'puppet-character': (characters.apply, TEAM),
    'inspect-puppet-character': (characters.inspect, ALL),
    'history-puppet-character': (characters.history, TEAM),
    'withdraw-puppet-character': (characters.withdraw, ADMIN),
    'list-puppet-character': (characters.available, ALL),
    'puppet-take': (takes.apply, TEAM),
    'inspect-puppet-take': (takes.inspect, ALL),
    'history-puppet-take': (takes.history, TEAM),
    'withdraw-puppet-take': (takes.withdraw, ADMIN),
    'list-puppet-take': (takes.available, ALL),
    'voice-license': (licenses.apply, TEAM),
    'inspect-voice-license': (licenses.inspect, ALL),
    'history-voice-license': (licenses.history, TEAM),
    'withdraw-voice-license': (licenses.withdraw, ADMIN),
    'list-voice-license': (licenses.available, ALL),
    'caption-strip': (captions.apply, TEAM),
    'inspect-caption-strip': (captions.inspect, ALL),
    'history-caption-strip': (captions.history, TEAM),
    'withdraw-caption-strip': (captions.withdraw, ADMIN),
    'list-caption-strip': (captions.available, ALL),
    'voice-sample': (samples.apply, TEAM),
    'inspect-voice-sample': (samples.inspect, ALL),
    'history-voice-sample': (samples.history, TEAM),
    'withdraw-voice-sample': (samples.withdraw, ADMIN),
    'list-voice-sample': (samples.available, ALL),
}

# Reads and policy-sensitive outcomes observe the newest upstream versions.
NO_REPLAY = frozenset({
    'inspect-puppet-character',
    'history-puppet-character',
    'withdraw-puppet-character',
    'list-puppet-character',
    'puppet-take',
    'inspect-puppet-take',
    'history-puppet-take',
    'withdraw-puppet-take',
    'list-puppet-take',
    'voice-license',
    'inspect-voice-license',
    'history-voice-license',
    'withdraw-voice-license',
    'list-voice-license',
    'caption-strip',
    'inspect-caption-strip',
    'history-caption-strip',
    'withdraw-caption-strip',
    'list-caption-strip',
    'voice-sample',
    'inspect-voice-sample',
    'history-voice-sample',
    'withdraw-voice-sample',
    'list-voice-sample',
})


from domain import voice_catalogue
OPERATIONS['search-role-voice'] = (voice_catalogue.search, ('viewer', 'operator', 'admin'))
NO_REPLAY = NO_REPLAY | {'search-role-voice'}


OPERATIONS['issue-voice-clip'] = (voice_catalogue.issue, TEAM)
OPERATIONS['verify-voice-clip'] = (voice_catalogue.verify, ALL)
NO_REPLAY = NO_REPLAY | {'issue-voice-clip','verify-voice-clip'}


# Two-recording listening-class tickets.  The issue command keeps the generic
# Idempotency-Key replay path enabled; lesson.issue also has a durable
# lesson_ref/request-digest lookup for retries that omit the header.
LESSON_READ_COMMANDS = {
    'search-lesson-voice',
    'select-lesson-pair',
    'verify-lesson-ticket',
    'inspect-lesson-ticket',
    'list-lesson-tickets',
    'search-dual-voice',
    'verify-dual-voice-ticket',
    'inspect-dual-voice-ticket',
}
OPERATIONS.update({
    'search-lesson-voice': (lesson.search, ALL),
    'select-lesson-pair': (lesson.search, ALL),
    'issue-lesson-ticket': (lesson.issue, TEAM),
    'verify-lesson-ticket': (lesson.verify, ALL),
    'inspect-lesson-ticket': (lesson.inspect, ALL),
    'list-lesson-tickets': (lesson.list_tickets, ALL),
    'search-dual-voice': (lesson.search, ALL),
    'issue-dual-voice-ticket': (lesson.issue, TEAM),
    'verify-dual-voice-ticket': (lesson.verify, ALL),
    'inspect-dual-voice-ticket': (lesson.inspect, ALL),
})
NO_REPLAY = NO_REPLAY | LESSON_READ_COMMANDS
