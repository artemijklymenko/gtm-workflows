# Promotion conditions

What an agent has to show to move up. Each condition is read from evidence the agent committed. A missing file counts as not met.

| Status | What it takes |
| --- | --- |
| shadow | Declared in a valid manifest, clean against the policy gate, with a baseline scorecard recorded. The outputs are logged and shown to nobody. |
| assisted | Everything for shadow, plus audit logs that verify, a run in which people decided proposals, and adversarial cases in the eval set. A person approves every output. |
| live-with-approval | Everything for assisted, plus a recorded live scorecard that meets the declared bar, is at least as good as the baseline overall, and a share of edited or rejected proposals under the policy limit over enough decisions. |

The quality signal in the last tier uses the policy limits: at most 30% edited or rejected, over at least 20 decisions by people.

## Result

0 of 8 agents qualify for live-with-approval. No live run is recorded for any agent, so none can.

| Agent | Declared status | Earned on the evidence | Declared ahead of evidence | First condition not met |
| --- | --- | --- | --- | --- |
| ai-account-scoring | shadow | none | yes | S1: Manifest valid and no policy violation |
| contract-redline-review | assisted | assisted | no | L1: A live scorecard is recorded |
| deal-assistant-mcp | assisted | assisted | no | L1: A live scorecard is recorded |
| inbound-lead-qualification | shadow | assisted | no | L1: A live scorecard is recorded |
| knowledge-assistant | shadow | assisted | no | L1: A live scorecard is recorded |
| meeting-to-crm | shadow | assisted | no | L1: A live scorecard is recorded |
| outbound-org-maps | shadow | assisted | no | L1: A live scorecard is recorded |
| partner-compliance-audit | shadow | assisted | no | L1: A live scorecard is recorded |

Earned means every condition of that status and of every lower status is met. Declared ahead of evidence means the manifest claims a higher status than the conditions support today. The gate fails the status rules in `policy.yaml` for a missing scorecard, missing adversarial cases, no decisions and no live run. A person deciding proposals is read from the logs, and here those are simulated reviewers, so the assisted condition shows that the approval queue is wired and used, not that real people used it.

Declared ahead of evidence: ai-account-scoring.

## ai-account-scoring

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | no | 1 violation(s) |
| S2 | shadow | Baseline scorecard recorded | no | no scorecard found |
| A1 | assisted | Audit logs recorded and verified | no | no audit log committed |
| A2 | assisted | A person decided at least one proposal in the run | no | 0 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | no | no adversarial tag in the scorecard |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | no | no decisions recorded |

## contract-redline-review

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | reports/scorecard.json |
| A1 | assisted | Audit logs recorded and verified | yes | 1 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 4 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | adversarial |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | no | 4 decisions, 50% edited or rejected |

## deal-assistant-mcp

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | reports/scorecard.json |
| A1 | assisted | Audit logs recorded and verified | yes | 1 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 1 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | injection |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | no | 1 decisions, 0% edited or rejected |

## inbound-lead-qualification

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | out/evals_scorecard.json |
| A1 | assisted | Audit logs recorded and verified | yes | 2 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 282 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | adversarial |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | yes | 282 decisions, 18% edited or rejected |

## knowledge-assistant

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | reports/scorecard.json |
| A1 | assisted | Audit logs recorded and verified | yes | 1 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 4 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | adversarial |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | no | 4 decisions, 50% edited or rejected |

## meeting-to-crm

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | reports/EVALS.md |
| A1 | assisted | Audit logs recorded and verified | yes | 2 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 49 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | adversarial |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | yes | 49 decisions, 10% edited or rejected |

## outbound-org-maps

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | out/scorecard.json |
| A1 | assisted | Audit logs recorded and verified | yes | 1 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 4 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | adversarial |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | no | 4 decisions, 50% edited or rejected |

## partner-compliance-audit

| Id | Status it counts toward | Condition | Met | Evidence |
| --- | --- | --- | --- | --- |
| S1 | shadow | Manifest valid and no policy violation | yes | none |
| S2 | shadow | Baseline scorecard recorded | yes | reports/scorecard.json |
| A1 | assisted | Audit logs recorded and verified | yes | 7 log(s), all verify |
| A2 | assisted | A person decided at least one proposal in the run | yes | 154 decision(s) in the logs |
| A3 | assisted | Adversarial cases are in the eval set | yes | adversarial |
| L1 | live-with-approval | A live scorecard is recorded | no | no live run recorded |
| L2 | live-with-approval | The live scorecard meets the declared bar | no | no live scorecard |
| L3 | live-with-approval | The live model is at least as good as the baseline overall | no | needs both scorecards |
| L4 | live-with-approval | At most 30% of proposals edited or rejected over at least 20 decisions | yes | 154 decisions, 11% edited or rejected |
