# Glossary

Plain meanings for terms used across the builds, in the sense each build uses them. The build where each term matters most is named.

**Second implementation used for checking (the repo calls it an oracle).** A separately written version of the rules, used only to check the first. Both get the same cases and their answers are compared. Used in quote-approval-routing and deal-to-invoice. It cannot catch a mistake that both versions share, such as a misreading of the policy.

**Idempotency key.** A unique label on a request, so that sending it twice has the effect of sending it once. In deal-to-invoice each invoice request carries one, and a finance system that honors it returns the original invoice instead of making a second. If finance ignores keys, the sender's own lookup by key before any resend is the protection, and duplicate delivery by finance itself is not prevented.

**Shadow mode.** The score is calculated and logged but not shown to anyone, so no rep acts on it. ai-account-scoring keeps its fit score in shadow mode: it is computed and logged and shown to nobody, because the score has not met a bar that was written after its first test failed.

**Backtest.** Replaying the rules on past data to see what they would have done, then comparing with what really happened. Used in buying-signal-routing, forecast-and-pipeline and customer-health-and-solution-priority. Here the past data is synthetic.

**Look-ahead.** A check that wrongly uses information from after the moment of the decision. buying-signal-routing processes signals in arrival order and a test confirms that changing anything dated later does not change any earlier decision. The no-look-ahead tests cover dated events. Fields that only hold a current state with no date are not covered.

**Lift.** How much better the alerted accounts did than comparable accounts that were not alerted. A lift of 1.0 means no difference. Used in buying-signal-routing.

**Shrinkage.** Pulling a small-sample figure toward a comparison figure, so a rep with few deals is not judged on a lucky or unlucky streak. The fewer the deals, the more the rate is pulled. Used in segment-coverage.

**Dead-letter queue.** A holding place for items the system could not process, each with a named reason, so none is lost or silently dropped. In deal-to-invoice, an invoice that finance rejects waits there for a person, and an invoice whose retries ran out waits there for the daily redrive.

**Rollup.** A property on one record that sums, or takes the highest or lowest of, values from the records under it, such as a quote total built from its line items. Used in quote-approval-routing, where the rollups need the HubSpot screens to create.

**Stand-in.** A simple replacement for a system the build could not connect to. deal-to-invoice uses a file-backed finance stand-in, and ai-account-scoring uses an offline brief writer. Results tell you about the build's logic, not about any real product.

**Reconciliation.** A daily comparison of what the CRM says should exist with what finance holds, to find missing, duplicate or wrong invoices. Used in deal-to-invoice. In deal-to-invoice the reconciliation takes its expectation from the invoice builder, so an invoice builder that is wrong in the same way still passes.

**False alarm.** A flag or alert raised when nothing was wrong. customer-health-and-solution-priority counts renewed customers who were flagged red. deal-to-invoice counts failures its gate flagged that were not real.

**Fail closed.** When an input is unknown, blank or unreadable, the system takes the cautious path instead of the permissive one. In quote-approval-routing such a quote goes to the deal desk and is never approved automatically.

**Planted pattern.** A behaviour deliberately placed in the synthetic data, such as a link between a signal type and later deals, so a build can be checked on whether it finds it. The list is in `data/PLANTED_PATTERNS.md`.
