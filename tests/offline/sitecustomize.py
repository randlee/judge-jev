"""Install the offline suite guard before child interpreter application imports."""

import os
import traceback

try:
    from network_guard import install

    install()
except BaseException:
    # Python normally prints sitecustomize failures and keeps running. Fail closed.
    traceback.print_exc()
    os._exit(97)
