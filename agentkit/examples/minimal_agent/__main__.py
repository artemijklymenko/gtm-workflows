import tempfile

from .agent import main

with tempfile.TemporaryDirectory() as work:
    print(main(work)["report"])
