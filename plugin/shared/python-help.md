# When Python is missing or too old

Groundwork's checks need Python 3.11 or later. They need no other packages.

1. See if `uv` is installed: `uv --version`.
2. **If it is,** offer to run the checks through it. Ask first, because `uv` may download Python. If the user agrees, run this in place of `python`:
   `uv run --no-project --python ">=3.11" <path to gw.py> setup`
   Keep `--no-project`. Without it, `uv` could change the user's project.
3. **If it is not,** recommend Python from <https://www.python.org/downloads/>. Explain that without it Groundwork cannot run its own checks. Never install it for the user.
4. **If the user says no,** carry on. Use the tools they have, and list every check that did not run as **not checked**.
