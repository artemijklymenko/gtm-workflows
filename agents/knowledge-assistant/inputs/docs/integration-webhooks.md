---
id: integration-webhooks
title: Webhooks
type: integration
product_area: integrations
version: '1.3'
effective_date: '2026-10-12'
superseded_by: ''
---

# Webhooks

Webhooks tell a customer's system when something happens in the platform. They come with API Access, so they are available on Business and Enterprise.

## Events
Webhooks can be sent when a schedule is published, when a swap is approved and when a job is completed. Each event carries the identifier of the record and the time it happened.

## Retries
A failed delivery is retried up to 5 times over 24 hours. After the last retry the delivery is marked as failed.

## Delivery log
The delivery log shows each attempt with its status code. Entries are kept for 14 days. The log was added on 2026-06-18.

## Security
Each webhook is signed with a secret that only the admin can see. The receiving system should check the signature.

## Limits
A customer can register up to 10 webhook endpoints. Each endpoint must use HTTPS. Payloads are sent as JSON.
