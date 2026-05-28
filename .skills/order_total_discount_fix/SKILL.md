# order_total_discount_fix

Fix order total calculation where discount field is ignored.

## Triggers
- discount not applied
- order total wrong
- missing discount

## Tech Stack
- Python

## Tools
- read_file
- edit_file
- grep
- bash

## Workflow
1. Locate order total calculation
2. Find where line totals are summed
3. Add discount multiplier
4. Run tests to verify
