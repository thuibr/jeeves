#!/usr/bin/env python3
"""Jeeves: a host-side orchestrator for a plain-text LLM wiki.

A local-model client plus a tool launcher. Python 3, standard library
only, no pip dependencies. There is no sandbox in v1: tools run with
full filesystem access as the dedicated jeeves user, and isolation is
the user's responsibility via a VM or container.

The workspace is a plain folder, not a git repo. No --email, no
identity flags: v1 has no git. History lives in wiki/log.txt.
"""

import sys

DEFAULT_MODEL = "http://127.0.0.1:11434/v1"
USAGE = (
    "usage: jeeves.py [--model <endpoint>] run|daemon [workspace-dir]"
)


class UsageError(ValueError):
    """Raised when the command line is not understood."""


def parse_args(argv):
    """Parse argv into a config dict, or raise UsageError.

    Accepts --model in both "--model value" and "--model=value"
    forms, followed by a run or daemon subcommand and an optional
    workspace directory (default ".").
    """
    model = DEFAULT_MODEL
    mode = None
    workspace = "."
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--model":
            if i + 1 >= len(argv):
                raise UsageError("--model needs a value")
            model = argv[i + 1]
            i += 2
            continue
        if arg.startswith("--model="):
            model = arg[len("--model="):]
            if not model:
                raise UsageError("--model needs a value")
            i += 1
            continue
        if arg.startswith("--"):
            raise UsageError("unknown flag: " + arg)
        if mode is None:
            if arg not in ("run", "daemon"):
                raise UsageError("unknown subcommand: " + arg)
            mode = arg
            i += 1
            continue
        if workspace == ".":
            workspace = arg
            i += 1
            continue
        raise UsageError("unexpected argument: " + arg)
    if mode is None:
        raise UsageError("missing subcommand: run or daemon")
    return {"model": model, "mode": mode, "workspace": workspace}


def run_main(argv):
    """Run Jeeves. Returns a process exit code.

    2 means bad arguments. 1 means the scaffold only: the agent
    loop has not landed yet. 0 is for a real run, once it exists.
    """
    try:
        config = parse_args(argv)
    except UsageError as exc:
        print(USAGE, file=sys.stderr)
        print("jeeves: " + str(exc), file=sys.stderr)
        return 2
    print(
        "jeeves scaffold: mode=%s model=%s workspace=%s"
        % (config["mode"], config["model"], config["workspace"])
    )
    return 1


def main():
    sys.exit(run_main(sys.argv[1:]))


if __name__ == "__main__":
    main()
