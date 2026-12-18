"""Social networks lists only the networks the app can publish to: Substack has no publishing API (18/12), and the
website already left it out."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _dict(path, name):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f'{name} not in {path}')


def test_substack_is_not_a_social_network_in_the_app():
    from newsreel import pubqueue
    for path, name in (('newsreel/gui/more.py', 'PLATFORM_NAMES'), ('newsreel/gui/accounts.py', 'NAMES')):
        names = _dict(path, name)
        assert 'substack' not in names and 'Substack' not in names.values()
        assert set(names) <= set(pubqueue.PLATFORMS)  # each one listed can be published to from the app
