# Phase 13 — MD Decision Questions

These are the business decisions currently blocking a set of Smart Features from being built. Nothing below has been implemented — each one needs your decision first. Where an option is listed, it's an example to illustrate the kind of answer needed, not a recommendation, unless explicitly marked "matches current practice."

---

### Q1. Should we set a sales target?

**Why it matters**: Right now the system can show sales history and trends, but has no way to say "we are ahead of or behind plan" — because no target has ever been recorded anywhere in the system.

**Options**:
- One overall monthly company target
- A separate target per product category
- A target per salesperson (would also require recording who made each sale, which isn't tracked today)
- No target — skip this feature

**Recommended default**: None — no existing practice to base one on.

---

### Q2. Should we set a collection target?

**Why it matters**: The system can show current outstanding and who's overdue, but can't say "we're on pace to collect what we planned this month" without a target.

**Options**:
- A fixed monthly rupee collection target
- A weekly target
- A target expressed as a percentage of current outstanding to collect each period
- No target — skip this feature

**Recommended default**: None — no existing practice to base one on.

---

### Q3. What should count as "low stock" for each product?

**Why it matters**: Right now every product uses the same rule (below 5 units = low stock), regardless of whether it's a fast-moving item or a rarely-ordered one. A per-product or per-category number would be more accurate.

**Options**:
- A specific minimum number for each of the ~140 products (most accurate, most work to set up)
- A minimum for each of the 5 product categories (quicker to set up, less precise)
- Keep the current same-for-everything rule — skip this feature

**Recommended default**: None — no existing minimum-stock figures are recorded anywhere today.

---

### Q4. When we're out of stock, how much should the system suggest reordering?

**Why it matters**: The system already flags which out-of-stock products are worth reordering (based on real recent sales activity). It does not currently suggest a quantity, because it doesn't know your supplier lead times or have a reorder formula to work from.

**Options**:
- A fixed reorder amount per product that you specify
- A formula based on how fast each product has been selling (needs current sales/dispatch data, which needs to be kept up to date for this to work)
- Keep it as-is: the system flags what to reorder, you decide how much
- Skip quantity suggestions entirely

**Recommended default**: Keep it as-is (matches current practice) — this is what the system already does and requires no new decision from you unless you want more.

---

### Q5. When should a customer be considered "lost"?

**Why it matters**: This would let the system flag customers who haven't ordered in a while, so someone can follow up before you lose them for good.

**Options**:
- No order in the last 12 months
- No order since the start of the current financial year
- No order across 2 full financial years in a row
- Skip this feature

**Recommended default**: None — no existing practice to base one on.

---

### Q6. Should we combine multiple signals into a single customer "risk score"?

**Why it matters**: The system already flags customers as Critical/High/Medium/Low risk based on how overdue and how much they owe. A combined score would also factor in things like payment history and buying trends — but this also depends on Q8 below (customer records aren't always reliably linked across our different systems yet), so a combined score carries more risk of being wrong than the current simple flag.

**Options**:
- Keep the current Critical/High/Medium/Low flag only — no combined score
- Build a combined score later, once customer records are more reliably linked (see Q8)
- Skip this entirely, even in the future

**Recommended default**: Keep the current flag only (matches current practice and avoids the linking-accuracy risk described in Q8).

---

### Q7. How big a change should count as "significant" before the system raises an alert?

**Why it matters**: This applies to a few different things — a customer's orders dropping compared to before, a sudden sales drop, or repeated automation failures. Right now these can only be measured, not flagged as "big enough to matter," because no threshold has been approved.

**Options**:
- A percentage change (e.g. a 15% or 20% drop) — you can pick any number
- A fixed rupee amount
- Something happening 2 or more times in a row, rather than a single occurrence

**Recommended default**: None — some parts of the system already use a 15-20% change internally for their own technical purposes, but that was never presented to you for approval and shouldn't be assumed to be your intended business threshold.

---

### Q8. Should the system try to automatically match the same customer across different records (sales, invoices, outstanding, tenders)?

**Why it matters**: This is the most important question here. Right now, the same real customer is often recorded slightly differently in different places — for example, one system might list "Demo Customer 39" while another lists just "Demo Customer 55." We checked carefully and found that trying to guess these matches automatically is genuinely risky: the same kind of guess that correctly fixes a typo can also incorrectly combine two different real customers' financial data (we found and fixed exactly this kind of mistake earlier this year, where two separate business units were being shown as one). There is currently no reliable ID (like a GST number, email, or phone number) recorded consistently enough across our records to do this safely.

**Options**:
- Leave customer records exactly as they are today — do not attempt to link them across systems (this is the current, safer state)
- Start requiring staff to pick an existing customer name from a list instead of typing a new one each time, which would prevent new mismatches going forward — a process change, not a system change
- Invest in manually reviewing and linking customer records over time, with someone signing off on each match
- Something else

**Recommended default**: Leave records as they are for now (matches current practice) — none of the other options are things the system can safely do without your involvement.

---

### Q9. What counts as a "repeat" customer, and what counts as a "new" one?

**Why it matters**: Needed to honestly report how much of your business comes from returning customers vs. new ones.

**Options for "repeat"**:
- Bought in at least 2 different financial years
- Made at least 2 separate purchases, regardless of timing

**Options for "new"**:
- First time this customer has ever appeared in our records
- First time this customer has appeared in the currently selected year

**Recommended default**: None — either reasonable interpretation is defensible; we need your call.

---

### Q10. Do you want to compare performance across desks/departments?

**Why it matters**: Sales entry, collections, tender, and stock are very different kinds of work, so there isn't an obvious fair way to compare them on one scale today.

**Options**:
- Skip this — the departments are too different to compare fairly
- Define a separate, specific measure for each department instead of one shared scorecard

**Recommended default**: Skip this (matches the assessment already given in an earlier phase) — comparing fundamentally different jobs on one scale tends to produce misleading conclusions.

---

## What happens next

Once you've answered any of the above, tell us which ones — we'll implement only the features tied to the decisions you've made, using exactly the numbers/rules you specify. Anything left undecided stays as it is today; nothing will be guessed or assumed on your behalf.
