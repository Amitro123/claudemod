"""The `slow` marker, as in the inspector's suite: `python -m pytest plugins/auditor/tests -m "not slow" -q` skips
the tests that build repositories."""


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: builds a repository or runs a script against one")
