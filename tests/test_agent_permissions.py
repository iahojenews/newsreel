"""The writing agent reads web pages, so its permissions keep it away from tokens, code and anything that publishes."""
from pathlib import Path

from newsreel import claude_run, util


def _claude_cmd():
    cmd = claude_run.agent_cmd('claude-code', 'claude', 'task', 'last.txt')
    allowed = cmd[cmd.index('--allowedTools') + 1:cmd.index('--disallowedTools')]
    denied = cmd[cmd.index('--disallowedTools') + 1:]
    return allowed, denied


def test_the_agent_never_reads_tokens_or_edits_the_settings(tmp_path):
    rules = claude_run.secret_denials(tmp_path / 'tokens')
    for r in ('Read(~/.newsreel/**)', 'Edit(~/.newsreel/**)', 'Read(~/.ssh/**)', 'Read(~/.config/**)', 'Read(~/.netrc)',
              'Edit(config/channel.json)', 'Read(**/.env)'):
        assert r in rules
    real = (tmp_path / 'tokens').resolve().as_posix()
    if real.startswith('/'):
        assert f'Read(/{real}/**)' in rules
    _, denied = _claude_cmd()
    assert 'Read(~/.newsreel/**)' in denied and 'Bash(curl *)' in denied


def test_file_tools_are_scoped_to_the_folder_and_the_editions():
    allowed, denied = _claude_cmd()
    for bare in ('Read', 'Write', 'Edit', 'Glob', 'Grep', 'NotebookEdit'):
        assert bare not in allowed  # a bare name would approve every path on the computer
    edits = [r for r in allowed if r.startswith(('Edit(', 'Write('))]
    assert edits and all('episodes' in r for r in edits)
    for code in ('Edit(newsreel/**)', 'Edit(.claude/**)', 'Edit(config/**)', 'Edit(.venv/**)', 'Edit(*.py)'):
        assert code in denied


def test_editions_elsewhere_get_their_own_absolute_rules(tmp_path):
    rules = claude_run.file_rules(tmp_path / 'eps')
    real = (tmp_path / 'eps').resolve().as_posix()
    prefix = '/' if real.startswith('/') else '//'
    assert f'Edit({prefix}{real}/**)' in rules and f'Read({prefix}{real}/**)' in rules
    assert claude_run.file_rules(util.ROOT / 'episodes') == ['Read(./**)', 'Edit(./episodes/**)']


def test_commands_are_an_allow_list_without_anything_that_publishes():
    allowed, denied = _claude_cmd()
    bash = [r for r in allowed if r.startswith('Bash(')]
    assert all('*)' not in r or r.endswith(' *)') for r in bash)
    assert not any(r.startswith('Bash(python -m newsreel *') for r in bash)  # never every subcommand
    outside = ('publish', 'queue', 'scheduler', 'autorun', 'config-restore', 'serve', 'notify', 'approvals',
               'split-upload', 'produce', 'tts', 'render', 'build', 'desktop', 'app', 'channel-new')
    for c in claude_run.EDITORIAL_COMMANDS:
        assert not any(c == o or c.startswith(o + '-') for o in outside), c
    assert 'Bash(python -m newsreel init *)' in bash and 'Bash(python -m newsreel queue-add *)' not in bash
    for c in ('queue-add', 'queue-plan', 'scheduler-plan', 'autorun-sync', 'config-restore', 'serve', 'notify-test', 'approvals'):
        assert any(r.startswith('Bash(*') and r[6:-2].strip('*').split('-')[0] in c for r in denied), c


def test_codex_writes_only_the_editions_without_network():
    cmd = claude_run.agent_cmd('codex-cli', 'codex', 'Follow .claude/skills/newsreel/SKILL.md', 'last.txt')
    assert cmd[cmd.index('--sandbox') + 1] == 'workspace-write'
    assert cmd[cmd.index('--cd') + 1] == str(util.episodes_dir())
    assert 'sandbox_workspace_write.network_access=false' in cmd
    assert not any('network_access=true' in c for c in cmd)
    assert (util.ROOT / '.claude/skills/newsreel/SKILL.md').as_posix() in cmd[-1]


def test_a_topic_that_looks_like_an_option_stays_the_topic(monkeypatch):
    from newsreel import appcore, llm
    monkeypatch.setattr(llm, 'agent_for', lambda _s: None)
    monkeypatch.setattr(llm, 'stage_choice', lambda _s: {'local': 'x'})
    cmd = appcore.first_episode_cmd('local', '--publish')
    assert '--topic=--publish' in cmd and '--publish' not in cmd
    assert Path(cmd[0]).name  # the app's own Python
