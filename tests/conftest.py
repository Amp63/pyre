import pytest


def pytest_addoption(parser):
    parser.addoption(
        '--live', action='store_true', default=False,
        help='Run tests that need Minecraft running with the CodeClient API enabled.'
    )
    parser.addoption(
        '--record-df', action='store_true', default=False,
        help='Place the DF corpus in game with CodeClient (swap mode, on a test plot), scan it, and save what DF stores to tests/fixtures/df/.'
    )
    parser.addoption(
        '--df-corpus', default='manual',
        help='What --record-df places: comma-separated manual, generated, all, or generated group names (see tests/test_df_recordings.py).'
    )


def pytest_configure(config):
    config.addinivalue_line('markers', 'live: needs a running Minecraft client with the CodeClient API enabled (run with --live)')


def pytest_collection_modifyitems(config, items):
    if config.getoption('--live'):
        return
    skip_live = pytest.mark.skip(reason='needs a running Minecraft client; use --live')
    for item in items:
        if 'live' in item.keywords:
            item.add_marker(skip_live)
