"""Единая точка запуска ИИ-тамады."""

import sys

from streamlit.runtime.scriptrunner import get_script_run_ctx


def main():
    if get_script_run_ctx(suppress_warning=True) is not None:
        from app import main as run_web

        return run_web()

    args = sys.argv[1:]
    if args[:1] == ["knowledge"]:
        from knowledge import main as check_knowledge

        return check_knowledge(args[1:])

    from tamada import main as run_console

    return run_console(args)


if __name__ == "__main__":
    exit_code = main()
    if exit_code is not None:
        raise SystemExit(exit_code)
