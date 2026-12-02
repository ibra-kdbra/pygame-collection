"""Desktop entry point: ``python -m arcadium`` (or the ``arcadium`` command)."""

import asyncio
import sys


def main(argv=None) -> None:
    from .app import main_async

    try:
        asyncio.run(main_async(argv if argv is not None else sys.argv[1:]))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
