# python_pytest_debug

Fix Python pytest failures by analyzing test output, locating bugs, and applying minimal patches.

## Triggers
- pytest failed
- assertion error
- test failed

## Tech Stack
- Python
- pytest

## Tools
- read_file
- grep
- edit_file
- bash

## Workflow
1. Run target tests to reproduce failure
2. Summarize failure from test output
3. Locate related source file
4. Patch code with minimal edit
5. Re-run tests to verify
