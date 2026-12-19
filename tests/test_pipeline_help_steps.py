"""Each pipeline subcommand's --help step list matches the steps it actually runs."""
import importlib
import re

import pytest

from md_merge.__main__ import _make_parser

PIPELINES = ["crop_to_pdf", "ppt_to_pdf", "ppt_to_transfer", "ppt_to_puremd",
             "ppt_to_githubmd", "ppt_to_notecom"]


def _subparser_help(name: str) -> str:
    parser = _make_parser()
    for action in parser._subparsers._group_actions:
        for choice in action._choices_actions:
            if choice.dest == name:
                return choice.help
    raise AssertionError(f"subcommand not found: {name}")


@pytest.mark.parametrize("name", PIPELINES)
def test_help_lists_actual_steps(name):
    mod = importlib.import_module(f"md_merge.{name}")
    steps = [s for s, _ in mod._STEPS]
    m = re.match(r"Run (.+?) in sequence", _subparser_help(name))
    assert m, _subparser_help(name)
    assert [s.strip() for s in m.group(1).split("→")] == steps
