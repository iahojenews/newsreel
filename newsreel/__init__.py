"""newsreel: a daily news episode + Shorts, produced on your machine and published by an agent."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version('newsreel')
except PackageNotFoundError:  # running from a checkout, not an install
    __version__ = '0.1.0'
