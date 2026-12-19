---
id: guide-sso
title: Single sign-on
type: guide
product_area: access
version: '1.0'
effective_date: '2026-04-13'
superseded_by: ''
---

# Single sign-on

Single sign-on lets staff sign in to the planner and the mobile app with their company identity provider. It is available on the Enterprise tier only.

## Standard
Single sign-on uses SAML 2.0. An admin adds the identity provider details in the admin area and tests the connection before switching it on.

## Who can use it
The Team and Business tiers cannot use single sign-on. They sign in with email and password, with optional two-step verification.

## Users
Users are not created or removed automatically. An admin still adds each person in the platform, and removing a person from the identity provider stops them signing in but does not delete their record.

## Fallback
Admins can keep one break-glass account that signs in with email and password. It is recorded in the audit export.

## Setting up
Most customers finish setup in one session with their identity administrator. Nethbrook support can read the connection log but does not hold the customer's identity provider credentials.
