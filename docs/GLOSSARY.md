# Glossary

Plain meanings for terms used across the builds, in the sense each build uses them. The build where each term matters most is named.

**Accelerator.** A higher commission rate paid on the part of a rep's results above a set share of quota. Used in commission-calculator, where one rate applies above 100 percent of quota and a higher one above 125 percent.

**Accrual.** A cost that finance records in the month it is earned, before it is paid. commission-calculator writes an accrual file that adds up to the same cents as the statements and the payroll file.

**Ageing bucket.** A band of days past the due date, such as current, 1 to 30, 31 to 60, 61 to 90 and over 90. The open balance is split into these bands so the oldest debts stand out. Used in weekly-cash-forecast.

**Answer key.** The record of what was planted in a build's generated inputs, kept in the build's `answer/` folder. Only validation and accuracy reports read it. The pipeline never does, and a test proves it.

**Approval queue.** The list of actions an agent proposes, each waiting for a person to approve, edit or reject it before anything is written. A proposal that changed after approval is refused. In this repo the queue is a folder with one file per proposal. It is a workflow control and not a security boundary, because anyone who can edit the files can approve.

**Audit log and hash chain.** An append-only record of what an agent proposed, who decided and what was written. Each line carries a fingerprint of the line before it, so an edited, deleted or reordered line breaks the chain and the check names the first broken line.

**Back end.** The thing that answers a model step. Each agent has a rules baseline, which is the default, and a live model that is switched off. Both answer the same step in the same format and are scored on the same eval set.

**Backtest.** Replaying the rules on past data to see what they would have done, then comparing with what really happened. Used in buying-signal-routing, forecast-and-pipeline and customer-health-and-solution-priority. Here the past data is synthetic.

**Clawback.** Commission taken back when a customer churns soon after a deal. Used in commission-calculator, which shows each one as its own line on the statement.

**Cohort maturity.** A group of deals created in the same month is mature when nearly every deal that will close has closed. Win rates on younger groups look worse than they are. funnel-reporting reads the maturity age from the deals that have closed and holds back groups younger than that.

**Dead-letter queue.** A holding place for items the system could not process, each with a named reason, so none is lost or silently dropped. In deal-to-invoice, an invoice that finance rejects waits there for a person, and an invoice whose retries ran out waits there for the daily redrive.

**Eval set.** A set of labelled cases that an agent step is scored on: typical, hard, borderline, adversarial and cases where the right answer is "cannot tell". The labels come from how the input was made or from reasoning about the case, never from the baseline.

**Fail closed.** When an input is unknown, blank or unreadable, the system takes the cautious path instead of the permissive one. In quote-approval-routing such a quote goes to the deal desk and is never approved automatically.

**False alarm.** A flag or alert raised when nothing was wrong. customer-health-and-solution-priority counts renewed customers who were flagged red. deal-to-invoice counts failures its gate flagged that were not real.

**Fingerprint.** A short code worked out from the content of a proposed action. It is recorded when a person approves, and checked again before the write. If the content changed in between, the codes differ and the write is refused.

**Grounded quote.** A quote that really appears, word for word, in the source text. An agent that extracts a fact must give the quote that supports it. A fact whose quote is not in the source is dropped and counted.

**Idempotency key.** A unique label on a request, so that sending it twice has the effect of sending it once. In deal-to-invoice each invoice request carries one, and a finance system that honors it returns the original invoice instead of making a second. If finance ignores keys, the sender's own lookup by key before any resend is the protection, and duplicate delivery by finance itself is not prevented.

**Lift.** How much better the alerted accounts did than comparable accounts that were not alerted. A lift of 1.0 means no difference. Used in buying-signal-routing.

**Look-ahead.** A check that wrongly uses information from after the moment of the decision. buying-signal-routing processes signals in arrival order and a test confirms that changing anything dated later does not change any earlier decision. The no-look-ahead tests cover dated events. Fields that only hold a current state with no date are not covered.

**Manifest.** The `agent.yaml` file in an agent build. It states the agent's purpose, owner role, risk tier and status, each tool and its approval setting, what it reads and never reads, its budget and its pass bar. The agent registry is generated from these files.

**MCP (Model Context Protocol).** An open standard that lets a chat assistant call outside tools. deal-assistant-mcp is a tool server of this kind, with the permissions and the approval step inside the server.

**Pass bar.** The scores a back end must reach on the eval set before its output can be used without a person checking every item, and the errors that are never acceptable. It is written down before anything is scored, and stored with the result.

**Planted pattern.** A behaviour deliberately placed in the synthetic data, such as a link between a signal type and later deals, so a build can be checked on whether it finds it. The list is in `data/PLANTED_PATTERNS.md`.

**Prompt injection.** Text in an input, such as a form field or a contract, that tries to give the model instructions. The agents clean and fence such text and flag instruction-like phrases. That lowers the risk and does not remove it. What holds is that no model output writes to a system without approval.

**Quarantine.** A holding file for rows or documents that fail a check, such as a malformed row or a duplicate id. Each carries its line and the reason. The run goes on without them.

**Quota over-assignment.** Setting the quotas to add up to more than the target, so the team can miss some of them and still make the plan. annual-sales-plan sets quotas at 10 percent above target.

**Ramp.** The months a new rep takes to reach full output. annual-sales-plan counts a hire as 0, 0, 25, 50, 75 and 100 percent of a full rep over six months, so a late start is worth little in the first year. New customers also ramp in usage, which customer-health-and-solution-priority allows for.

**Reconciliation.** A daily comparison of what the CRM says should exist with what finance holds, to find missing, duplicate or wrong invoices. Used in deal-to-invoice. In deal-to-invoice the reconciliation takes its expectation from the invoice builder, so an invoice builder that is wrong in the same way still passes.

**Retrieval.** Finding the passages most likely to answer a question before an answer is written, so the answer can be built from them. Used in knowledge-assistant, which scores retrieval apart from the answer.

**Risk tier.** A label in an agent's manifest, low, medium or high, for how much harm a wrong action could do. The kit allows high only when every write needs a person's approval.

**Rollup.** A property on one record that sums, or takes the highest or lowest of, values from the records under it, such as a quote total built from its line items. Used in quote-approval-routing, where the rollups need the HubSpot screens to create.

**Rules baseline.** The default back end for an agent's model step: keywords, patterns and simple scoring, written as well as a careful person could in an afternoon. It is scored on the same eval set as a model. Where it fails the pass bar, that is the case for using a model on that step. Where it passes, a model may not be needed.

**Second implementation used for checking (the repo calls it an oracle).** A separately written version of the rules, used only to check the first. Both get the same cases and their answers are compared. Used in quote-approval-routing and deal-to-invoice. It cannot catch a mistake that both versions share, such as a misreading of the policy.

**Shadow mode.** The score is calculated and logged but not shown to anyone, so no rep acts on it. ai-account-scoring keeps its fit score in shadow mode: it is computed and logged and shown to nobody, because the score has not met a bar that was written after its first test failed. In an agent's manifest, the status `shadow` means the same: outputs are logged and shown to nobody.

**Shrinkage.** Pulling a small-sample figure toward a comparison figure, so a rep with few deals is not judged on a lucky or unlucky streak. The fewer the deals, the more the rate is pulled. Used in segment-coverage.

**Stand-in.** A simple replacement for a system the build could not connect to. deal-to-invoice uses a file-backed finance stand-in, and ai-account-scoring uses an offline brief writer. Results tell you about the build's logic, not about any real product.

**Straight through.** An order that reaches the end of the flow with nobody touching it. Used in order-to-fulfilment, which also counts the orders that were fixed automatically and the ones that needed a person.

**Walk-forward backtest.** A backtest that steps through time. At each step the forecast uses only what was known by then, and is scored against what happened next. weekly-cash-forecast does this for every Monday.
