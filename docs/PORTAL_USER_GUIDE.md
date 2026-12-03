# Permaweld Portal — User Guide

Simple, step-by-step. Written for the desk users.

**Who does what**

| You are | You can create and edit | You can only look at |
|---|---|---|
| **Mani** — Tender desk (`desk2`) | Quotations, Tenders, Awarded entries | Sales invoices raised against your own quotations |
| **Lijo** — Sales desk (`desk1`) | Quotations, Sales invoices | Awarded entries, and the quotation behind them |
| **Accounts** (`desk3`) | — | Sales invoices |
| **MD** | Everything | Everything |

In the left menu, everything in this guide sits under one group:
**Tenders & Sales** → *Quotations*, *Awarded*, *Sales Invoices*. Mani sees
Quotations and Awarded; Lijo sees all three (Awarded read-only); MD sees
everything.

If you try to change something that belongs to another desk, the portal
says so in plain words — for example *"You can view awarded entries but
not change them — that is the desk2 desk's work."* That is not a fault;
it is the rule working.

---

# Part 1 — For Mani: quotation → awarded

## 1.1 Make a new quotation

1. Open **Quotations**. You land on the **New Quotation** tab.
2. **Quotation No.** is filled in with the next free number (for example
   `Q-361/12/2026`). **You can type over it.**
   - Entering an old quotation? Type its real number.
   - If that number is already used you get:
     *"Quotation number Q-360/12/2026 already exists"*. Nothing is saved
     and nothing is overwritten — pick another number.
   - An unusual number is still accepted, with a note that it does not
     match the usual pattern. That is a reminder, not an error. Your
     quotation **is** saved.
3. **Quotation Date** is today by default. Change it to the real date when
   entering an old quotation.
4. Pick **Category** — *Product* or *Service*. The fields below change to
   match.
5. Fill in the customer: Company Name, Address, City, **State**, Pincode,
   GSTIN.
   - The State decides the tax: **Karnataka → CGST + SGST**, any other
     state → **IGST**. The portal shows which one it is using.
6. Add your items (Part No, Product, Description, Qty, Unit, HSN, Rate).
   Amounts and GST update as you type.
7. Two buttons:
   - **Save Quotation** — saves without a PDF. Status stays *Draft*.
   - **Generate PDF** — saves **and** makes the PDF. Status becomes *Final*.

> _[Screenshot placeholder: New Quotation screen, Quotation No. and Date circled]_

## 1.2 Make a new tender entry

**Quotations** is for documents you send out. **Awarded → Tender** tracking
(the *Tender* page's New Tender tab) is for tracking an offer end to end.
It now has every field Mani asked for: Offer No. (unique — a repeat is
refused, it no longer overwrites), Date, Client Name (with autocomplete),
Address, **City**, **Pincode**, State, **State Code** (fills in by itself),
**Client GSTIN**, **Contact Person**, **Phone**, **Email**, Value, Status,
Validity, Remarks and **Other details**.

**Status** is Draft → Final → Awarded / Lost / Cancelled, and the portal
records the date you changed it.

## 1.3 Edit or renumber an existing quotation

1. **Quotations → Past Quotations**.
2. Find it (search, or use the filters) and **click the row**. A panel
   opens underneath with **Edit**, **Download PDF** and **Delete**.
3. Press **Edit**. The **Quotation No.** and **Quotation Date** are both
   editable.
4. To renumber, type the new number and press **Save Changes** or
   **Generate PDF**.
   - The PDF is renamed, **and so are all its earlier versions**
     (`_v1`, `_v2`, …). Nothing is left under the old number.
   - The change is recorded: old number, new number, who, when.

> _[Screenshot placeholder: Past Quotations with a row selected and the actions panel open]_

## 1.4 Mark a quotation as Awarded

This is the step that tells the Sales desk there is an order to invoice.

1. Open **Awarded**, then **Add Awarded**.
2. **Step 1 — pick the quotation or tender.** Type any part of the number,
   client or date in the search box. Each row shows **number, client, date,
   value**, whether it came from a *quotation* or a *tender*, and a tag if
   it is **already awarded**.
3. Press the one you want. Client Name, Address, State and Category fill
   in, and **State Code** fills itself in from the State. A **View
   quotation** link appears so you can check the original.
4. **Step 2 — award details.** Offer No., Awarded Value, P.O. No.,
   **Award / P.O. Date**.
5. **Step 3** changes with the Category:
   - **Product** — Type of Product, Quantity, Unit, Delivery Date.
   - **Service** — Type of Audit (pick from the list or type your own),
     No. of Audits, Frequency, **Validity From** and **Validity To**.
6. **Step 4** — Scope of Work, Location, other details.
7. Press **Save Awarded Entry**.

**What happens when you save**

- The quotation's status becomes **Awarded**, visible in Past Quotations.
- The portal says exactly what it did: *"Awarded entry saved. The linked
  quotation is now marked Awarded."*
- If the number matched no quotation or tender it says so, instead of
  pretending it linked something.

**One award per quotation.** A second award on the same offer is refused,
showing the existing P.O. number and value. Only **MD** can replace it,
using the extra **Replace existing entry** button.

> _[Screenshot placeholder: Add Awarded Step 1 with an "Already awarded" tag]_

---

# Part 2 — For Lijo: awarded → sales invoice

## 2.1 See what has been awarded

1. Open **Awarded**. You can **read** this list even though it belongs to
   the Tender desk — deliberately, so you can see what needs invoicing.
2. Columns: Offer No., P.O. Date, Client, Category, State, P.O. No.,
   Awarded Value, Created By. Search, filter, sort and export all work.
3. You cannot change anything here. For a correction, ask Mani.

> _[Screenshot placeholder: Awarded list as the Sales desk sees it]_

## 2.2 Raise the sales invoice

1. Open **Sales Invoices** → **New Invoice**.
2. **Step 1 — pick the awarded order.** Search by offer number, client or
   P.O. Each row shows the client, the P.O., the awarded value, and how
   many invoices have **already** been raised against it — so you can see
   before you start whether you are about to bill it twice.
   - Awards with no P.O. number yet are listed too. (They used to be
     hidden, which meant they could never be invoiced.)
   - Picking one fills in Client, Address, City, State, GSTIN, P.O. No.,
     P.O. Date and Type of Supply.
3. **Step 2 — invoice details.** **Invoice No.** is pre-filled with the
   next number and **you can type over it**. A repeat is refused, naming
   the existing invoice, its client and its total — this is what stops the
   same dispatch being billed, and stock deducted, twice. **Invoice Date**
   is editable. **State Code** fills itself in from the State and cannot
   be typed over. GSTIN is optional but checked — if it belongs to a
   different state you get a warning, not a refusal, because a branch in
   another state is legitimate.
4. **Step 3 — items.** Description, **HSN/SAC** (optional), Qty, Unit,
   Per Unit Price. Each line shows its own total. **Add Item** for more
   rows.
5. **Step 4 — GST.**
   - **Apply GST** is on by default. Turn it off and no tax is charged.
   - **Rate** is 0 / 5 / 12 / 18 / 28 %, default 18.
   - **Karnataka → CGST + SGST. Any other state → IGST.** It switches by
     itself when you change the State.
   - The box shows **Subtotal**, the tax lines, **GST Amount**, **Grand
     Total**, and the grand total **in words** ("Rupees One Lakh … Only").
6. **Step 5 — payment.** Unpaid / Partly paid / Paid, with amount and date.
7. Press **Save Invoice**. Stock is deducted automatically.

> _[Screenshot placeholder: New Invoice with the GST box and amount in words]_

## 2.3 Update a payment later

**Sales Invoices → All Invoices**, click the row, change the status in the
**Update payment** box and press **Save payment**. The invoice's own
figures are untouched.

---

# Part 3 — Finding, checking and exporting

## 3.1 The list pages

Quotations, Awarded and Sales Invoices all work the same way:

- **Search** — types anywhere, matches any column on screen.
- **Filters** — category, status, state, client, and a **date range**
  (From / To). They combine, so "Product + Karnataka + this month" works.
  The dropdowns are built from your own data.
- **Sort** — click any column heading; click again to reverse. Money sorts
  as numbers, so ₹9 comes before ₹100.
- **Pages** — 25 at a time, with Previous / Next.
- **Clear** appears once anything is filtered.

## 3.2 Export to Excel

Press **Export to Excel**. You get exactly the rows you are looking at —
**filtered and sorted**, not the whole list and not just the visible page.
The file is named with the date (for example `quotations_2026-12-03.csv`)
and opens straight in Excel.

## 3.3 See the whole chain for one record

Click any row in any of the three lists. The **Linked records** panel shows
**Quotation → Awarded → Sales Invoices** for that offer number, with an
**Open** link on each stage. A stage that has not happened says so — *"Not
awarded yet"*, *"No invoice raised yet"* — so you can see exactly where
things stand.

> _[Screenshot placeholder: Linked records panel showing all three stages]_

## 3.4 Who changed what

Every create, edit, delete and status change is written to a tamper-proof
audit log with **who, when, which record and which fields changed**.

Customer names, addresses, GSTINs, phone numbers and e-mail addresses are
**deliberately never written to that log** — only the field *names*, and
the before/after totals. To see what a value used to be, look at the
record, not the log.

## 3.5 On a phone

All three pages work at 360px. Forms become single-column; wide tables
scroll sideways inside their own box, so the page itself never does.

---

# If something goes wrong

- **"… already exists"** — that number is taken. Use a different one.
  Nothing was saved and nothing was overwritten.
- **"You can view … but not change them"** — that record belongs to
  another desk. Ask them, or ask MD.
- **"Your role does not have access to …"** — your desk is not set up for
  that screen. Ask MD if you think it should be.
- **A note in orange** — the action *worked*; the note is a reminder (an
  unusual number, a GSTIN from another state, or nothing to link to). Red
  is a real failure.
- **"No records match these filters."** — the list is filtered, not empty.
  Press **Clear**.
- Anything else: tell Priyanshu the **record number**, the **time**, and
  what you were pressing. The audit log and the server log together will
  show what happened.
