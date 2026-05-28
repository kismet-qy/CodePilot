# json_parser_fix

Fix JSON parsing issues including KeyError for missing fields and type mismatches.

## Triggers
- KeyError
- JSON parse error
- missing field

## Tech Stack
- Python
- JSON

## Tools
- read_file
- edit_file
- grep

## Workflow
1. Identify JSON parsing code
2. Locate field access causing error
3. Replace with .get() or add default
4. Run tests to verify
