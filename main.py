"""Entry point shared by the desktop and the browser (pygbag) builds.

Desktop:  python main.py           (same as ``python -m arcadium``)
Web:      python -m pygbag .       (see docs/WEB.md)
"""

import asyncio

from arcadium.app import main_async

asyncio.run(main_async())
