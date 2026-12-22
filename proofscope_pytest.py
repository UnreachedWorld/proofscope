"""Stamp both pytest evidence files with the invocation and original node ID.

A caller may also pass one revision. Nothing is added when that value is absent.
"""

import os
import re
from uuid import uuid4

import pytest


RUN_ID_KEY = pytest.StashKey[str]()
REVISION_KEY = pytest.StashKey[str]()
RUN_PROPERTY = "proofscope_run_id"
NODE_PROPERTY = "proofscope_nodeid"
REVISION_PROPERTY = "proofscope_revision"


def pytest_addoption(parser):
    """Accept one caller revision. An absent option adds nothing (proofscope)."""
    parser.addoption(
        "--proofscope-revision",
        default=None,
        help="40 lowercase hex characters to record as proofscope_revision",
    )


def caller_revision(config):
    """Takes the option, or the environment when the option is absent (proofscope)."""
    option = config.getoption("proofscope_revision")
    env = os.environ.get("PROOFSCOPE_REVISION")
    option_set = option is not None
    env_set = env is not None and env != ""
    if option_set and env_set and option != env:
        raise pytest.UsageError("proofscope revision from the option and the environment disagree")
    if option_set:
        chosen = option
    elif env_set:
        chosen = env
    else:
        return None
    if re.fullmatch(r"[0-9a-f]{40}", chosen) is None:
        raise pytest.UsageError("proofscope revision must be 40 lowercase hex characters")
    return chosen


def pytest_configure(config):
    """Use one invocation marker across the controller and workers (issue #8)."""
    if hasattr(config, "workerinput"):
        config.stash[RUN_ID_KEY] = config.workerinput[RUN_PROPERTY]
    else:
        config.stash[RUN_ID_KEY] = uuid4().hex
    config.stash[REVISION_KEY] = caller_revision(config)


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node):
    """Pass the controller marker to an xdist worker before collection (issue #8)."""
    node.workerinput[RUN_PROPERTY] = node.config.stash[RUN_ID_KEY]


def pytest_collection_modifyitems(config, items):
    """Keep pytest's full identity alongside the JUnit name (issue #8)."""
    revision = config.stash[REVISION_KEY]
    for item in items:
        stamps = [
            (RUN_PROPERTY, config.stash[RUN_ID_KEY]),
            (NODE_PROPERTY, item.nodeid),
        ]
        if revision is not None:
            stamps.append((REVISION_PROPERTY, revision))
        item.user_properties.extend(stamps)
