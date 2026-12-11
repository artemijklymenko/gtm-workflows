# Outcomes: simulated meetings

All data here is synthetic and the company is invented. Nothing here is a real-world result. The meetings are simulated. The generator gave each person a hidden interest and a hidden chance of a meeting. It raised that chance a little for engaged attendees whose follow-up was queued fast and quoted something they said. The backtest below can only find what was planted, and it cannot say anything about real events.

## How the meeting rates were set

- The rates in the tables below follow from settings in the generator, not from observation. Each category has a planted base chance, people with no fit were given none, and no-shows were given a quarter of an attendee's chance. The table by category and the table by band therefore mostly read those settings back.
- The base chances were raised after the first run produced 31 meetings from 875 people, which was too few for any cell. The reason was sample size. The ranking results of that first run were visible when the settings were changed, so the settings are not independent of what this page shows.
- Nothing on this page is a finding about webinar follow-up. The page shows that the report and the interval arithmetic work, and which way the score comparison came out on this generated data.

## Meetings against the base rate

Base rate: 66 simulated meetings from 875 people (7.5%, 95% interval 6.0% to 9.5%). A cell with fewer than 30 people is marked too small.

| Category assigned by the pipeline | People | Meetings | Rate | 95% interval | Note |
|---|---|---|---|---|---|
| Contact on an open deal | 100 | 23 | 23.0% | 15.8% to 32.2% |  |
| Customer | 91 | 7 | 7.7% | 3.8% to 15.0% |  |
| Target account | 193 | 20 | 10.4% | 6.8% to 15.5% |  |
| New company in profile | 136 | 8 | 5.9% | 3.0% to 11.2% |  |
| Unknown, held for a person | 180 | 8 | 4.4% | 2.3% to 8.5% |  |
| Outside profile | 83 | 0 | 0.0% | 0.0% to 4.4% |  |
| Competitor | 39 | 0 | 0.0% | 0.0% to 9.0% |  |
| Student or job seeker | 53 | 0 | 0.0% | 0.0% to 6.8% |  |

## By engagement band

| Band | People | Meetings | Rate | 95% interval | Against the base rate | Note |
|---|---|---|---|---|---|---|
| high | 135 | 22 | 16.3% | 11.0% to 23.4% | 2.2 times the base rate |  |
| medium | 272 | 31 | 11.4% | 8.1% to 15.7% | 1.5 times the base rate |  |
| low | 27 | 3 | 11.1% | 3.9% to 28.1% | 1.5 times the base rate | too small |
| none | 441 | 10 | 2.3% | 1.2% to 4.1% | 0.3 times the base rate |  |

Band none is a registrant who did not attend. Band low is an attendee with a score below 35.

## Does the engagement score rank meetings better than attended yes or no?

The measure is the chance that a person who booked a meeting is ranked above one who did not (0.5 is a coin flip, 1.0 is perfect). The interval comes from 400 resamples of the people.

| Group | People | Meetings | Score | Attended yes or no | Share watched | Asked a question |
|---|---|---|---|---|---|---|
| All registrants | 875 | 66 | 0.709 | 0.691 | 0.727 | 0.526 |
| Routable categories | 520 | 58 | 0.704 | 0.694 | 0.722 | 0.501 |
| Attendees in routable categories | 251 | 48 | 0.526 | 0.500 (all attended) | 0.576 | 0.437 |

- Over all registrants, no clear difference from attended yes or no alone (difference +0.019, interval -0.015 to +0.053 includes zero).
- Over the routable categories, no clear difference from attended yes or no alone (difference +0.009, interval -0.021 to +0.041 includes zero).
- Among attendees only, no clear difference from share watched alone (difference -0.050, interval -0.118 to +0.024 includes zero).
- The generator ties interest to attendance, watch time, questions and poll answers, with noise in each. A score that adds the signals can only gain from the parts that carry interest. A gain here would partly restate the generator.

## Fast, relevant follow-up

Engaged attendees (score 35 or more) who got a task from a person, split by whether the AE or SDR task was visible within the design target. The effect was planted small, so the comparison mixes the planted effect with category mix and chance.

| Group | People | Meetings | Rate | 95% interval | Note |
|---|---|---|---|---|---|
| queued within the target | 134 | 35 | 26.1% | 19.4% to 34.1% |  |
| queued later | 41 | 2 | 4.9% | 1.3% to 16.1% |  |
| no human follow-up | 216 | 15 | 6.9% | 4.3% to 11.1% |  |
| target group not applicable | 16 | 1 | 6.2% | 1.1% to 28.3% | too small |

## Where the numbers are too small

- Cells under 30 people: low (27).
- The queued-later group has 41 people and 2 meetings. Any difference from the fast group could be chance.
- 66 meetings in total is small. No cell supports a claim about a real programme.

## What the score changes in routing

With the score removed from routing (every attendee counts as engaged), 14 of 875 people would be routed differently, and 14 would move into an SDR task. SDR tasks would go from 140 to 154.
