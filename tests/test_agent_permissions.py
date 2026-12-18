"""The writing agent reads web pages, so its permissions keep it away from tokens and the channel's settings."""
from pathlib import Path

from newsreel import claude_run


def test_the_agent_never_reads_tokens_or_edits_the_settings(tmp_path):
    rules = claude_run.secret_denials(tmp_path / 'tokens')
    for r in ('Read(~/.newsreel/**)', 'Edit(~/.newsreel/**)', 'Read(~/.ssh/**)', 'Edit(config/channel.json)', 'Read(**/.env)'):
        assert r in rules
    real = (tmp_path / 'tokens').resolve().as_posix()
    if real.startswith('/'):
        assert f'Read(/{real}/**)' in rules
    cmd = claude_run.agent_cmd('claude-code', 'claude', 'task', 'last.txt')
    denied = cmd[cmd.index('--disallowedTools') + 1:]
    assert 'Read(~/.newsreel/**)' in denied and 'Bash(curl *)' in denied


def test_a_topic_that_looks_like_an_option_stays_the_topic(monkeypatch):
    from newsreel import appcore, llm
    monkeypatch.setattr(llm, 'agent_for', lambda _s: None)
    monkeypatch.setattr(llm, 'stage_choice', lambda _s: {'local': 'x'})
    cmd = appcore.first_episode_cmd('local', '--publish')
    assert '--topic=--publish' in cmd and '--publish' not in cmd
    assert Path(cmd[0]).name  # the app's own Python
