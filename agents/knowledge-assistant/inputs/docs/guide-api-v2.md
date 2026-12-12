---
id: guide-api-v2
title: API access guide, version 2
type: guide
product_area: api
version: '2.0'
effective_date: '2026-06-15'
superseded_by: ''
---

# API access guide, version 2

API Access is an add-on that gives a customer's own systems read and write access to shifts, employees and jobs. It is available on Business and Enterprise.

## Keys
An admin creates and revokes API keys in the admin area. Each key belongs to one account and carries the permissions of the role chosen when it was created.

## Rate limit
The API accepts 120 requests per minute per account. Requests above the limit receive a 429 response and should be retried after the wait time given in the response. The limit is the same on Business and Enterprise.

## Page size
List calls return up to 100 records per page.

## Price
API Access costs 4,800 EUR per year, a flat fee. The Team tier cannot buy the add-on.

## Webhooks
Customers with API Access can also receive webhooks. They are described in the integration notes.

## Support for the API
Support can explain error codes and the response format. Support does not write or debug the customer's own code.
