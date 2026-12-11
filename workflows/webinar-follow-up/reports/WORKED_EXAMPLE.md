# Worked example

One attendee on an open deal, followed from the export to the task. Synthetic data.

Export row:

```
W3-0628,product-launch,nina.f@thornburyquaycargo.example,Nina F.,Thornbury,Planning Manager,2026-10-11T17:29:32,no,0,,,,,
```

Registrant row after matching, classification and scoring:

```
product-launch,product-launch|nina.f@thornburyquaycargo.example,W3-0628,Nina F.,nina.f@thornburyquaycargo.example,Thornbury,Planning Manager,yes,60,1.00,One more thing: Can it plan routes and shifts together? (for a team),routes_and_dispatch,matched,domain,A0357,,,,no,open_deal,open_deal_negotiation,LOG_MM,78.0,high,,ae_task,
```

Task written to the CRM stand-in:

```
product-launch|nina.f@thornburyquaycargo.example|AE,product-launch,product-launch|nina.f@thornburyquaycargo.example,AE,ae_task,R11,Hugo Lambert,A0357,D00757,Buyer attended the webinar: Nina F. at Thornbury Quay Cargo,"Nina F. (Planning Manager) at Thornbury Quay Cargo. Deal D00757, stage Negotiation, EUR 14,669. Attended 60 of 60 minutes (100%). Asked: ""One more thing: Can it plan routes and shifts together? (for a team)"" Poll, replacing the current tool: no. Poll, decision timeline: six_to_twelve_months. Poll, tool today: in_house_tool.",high,2026-10-15T14:09:31,2026-10-15T17:30:00,open,2026-10-15T14:09:31
```

Timing row:

```
product-launch,product-launch|nina.f@thornburyquaycargo.example,ae_task,AE,open_deal,high,2026-10-14T17:00:00,2026-10-15T14:09:31,2026-10-15T14:09:31,21.16,5.66,yes,no
```
