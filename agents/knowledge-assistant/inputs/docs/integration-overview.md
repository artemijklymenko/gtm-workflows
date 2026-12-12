---
id: integration-overview
title: Integration overview
type: integration
product_area: integrations
version: '1.1'
effective_date: '2026-01-19'
superseded_by: ''
---

# Integration overview

This note lists the ways Nethbrook exchanges data with other system types. It uses generic names for each type.

## File exchange
Employees can be imported from a human resources system as a CSV file. Approved hours can be exported to a payroll system as a CSV or fixed-width file. Both are described in their own notes.

## Calendars
Staff can connect a personal calendar through an iCal feed on Business and Enterprise. See the calendar sync guide.

## API and webhooks
Customers with API Access can read and write shifts, employees and jobs, and can receive webhooks when events happen. See the API access guide and the webhook note.

## What is not covered
This note describes what exists today. It is not a roadmap. A feature that is not described in the documents should be treated as not available until a document says otherwise.

## Who sets it up
Admins set up file exchange and calendar sync. Integration teams at the customer set up the API and webhooks. Support can explain each page of the documents but does not build integrations.
