"""``cypher [path]`` opens the window, with the file or folder already chosen when a path is given."""
from __future__ import annotations

import argparse
import os

from .gui import app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cypher", description="Encrypt and decrypt files and folders.")
    parser.add_argument("path", nargs="?", default="", help="file or folder to open the window with")
    args = parser.parse_args(argv)
    return app.run(os.path.abspath(args.path) if args.path else "")
