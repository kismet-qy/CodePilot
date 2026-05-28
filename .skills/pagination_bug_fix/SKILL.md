# pagination_bug_fix

Fix pagination offset calculation errors.

## Triggers
- pagination offset
- page calculation
- wrong page

## Tech Stack
- Python

## Tools
- read_file
- edit_file
- grep
- bash

## Workflow
1. Locate pagination function
2. Check offset formula
3. Fix page*page_size to (page-1)*page_size
4. Run tests to verify
