---
id: guide-payroll-export
title: Payroll export
type: guide
product_area: scheduling
version: '1.0'
effective_date: '2026-02-09'
superseded_by: ''
---

# Payroll export

Payroll export sends approved hours to a payroll system as a file. It is available on Business and Enterprise.

## Formats
Exports can be a CSV file or a fixed-width file. Admins define the column order and the codes for each pay type once, and the export reuses them.

## Schedule
An export can run weekly or monthly. Only hours that a planner has approved are included. Hours approved after the export ran appear in the next one.

## Corrections
A correction to approved hours appears in the next export as a separate line. The earlier export is not changed.

## Limits
The export does not calculate pay, overtime premiums or deductions. It does not send the file to a payroll system. A person or the customer's own process has to pick up the file.

## Related notes
File exchange with payroll and HR systems is described in the integration notes.
