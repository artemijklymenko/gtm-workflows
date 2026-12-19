# Worked example

One attendee on an open deal, followed from the export to the task. Synthetic data.

Export row:

```
W2-0577,healthcare-compliance,timo.s@quillgateclinics.example,Timo S.,Quillgate Clinics.,Operations Director,2026-06-08T16:19:46,yes,11,legacy_scheduling_software,yes,within_3_months,"Hi, How does it handle sickness and absence at short notice? Thanks!",
```

Registrant row after matching, classification and scoring:

```
healthcare-compliance,healthcare-compliance|timo.s@quillgateclinics.example,W2-0577,Timo S.,timo.s@quillgateclinics.example,Quillgate Clinics.,Operations Director,yes,11,0.18,"Hi, How does it handle sickness and absence at short notice? Thanks!",shift_swaps_and_planning,matched,domain,A0337,K00604,,,no,open_deal,open_deal_qualified,HC_MM,75.5,high,,ae_task,
```

Task written to the CRM stand-in:

```
healthcare-compliance|timo.s@quillgateclinics.example|AE,healthcare-compliance,healthcare-compliance|timo.s@quillgateclinics.example,AE,ae_task,R10,Alina Rusu,A0337,D00566,Buyer attended the webinar: Timo S. at Quillgate Clinics,"Timo S. (Operations Director) at Quillgate Clinics. Deal D00566, stage Qualified, EUR 30,000. Attended 11 of 60 minutes (18%). Asked: ""Hi, How does it handle sickness and absence at short notice? Thanks!"" Poll, replacing the current tool: yes. Poll, decision timeline: within_3_months. Poll, tool today: legacy_scheduling_software.",high,2026-06-10T16:28:19,2026-06-10T17:30:00,open,2026-06-10T16:28:19
```

Timing row:

```
healthcare-compliance,healthcare-compliance|timo.s@quillgateclinics.example,ae_task,AE,open_deal,high,2026-06-10T16:00:00,2026-06-10T16:28:19,2026-06-10T16:28:19,0.47,0.47,yes,yes
```
