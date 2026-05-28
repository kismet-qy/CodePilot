# async_await_fix

Fix missing await keywords in async Python functions.

## Triggers
- coroutine was never awaited
- missing await
- async function

## Tech Stack
- Python
- asyncio

## Tools
- read_file
- edit_file
- grep
- bash

## Workflow
1. Locate async function definitions
2. Find coroutine calls without await
3. Add await keyword
4. Run tests to verify
