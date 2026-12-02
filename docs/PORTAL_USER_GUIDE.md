# Permaweld Portal — User Guide

Simple, step-by-step. Written for the desk users.

This guide covers **what is working in the portal today (3 December
2026)**. Anything still being built is listed at the end under
"Coming soon" so you are never looking for a button that does not exist
yet.

**Who does what**

| You are | You can create and edit | You can only look at |
|---|---|---|
| **Mani** — Tender desk (`desk2`) | Quotations, Tenders, Awarded entries | Sales invoices raised against your own quotations |
| **Lijo** — Sales desk (`desk1`) | Sales invoices | Awarded entries and the quotation behind them |
| **Accounts** (`desk3`) | — | Sales invoices |
| **MD** | Everything | Everything |

If you try to change something that belongs to another desk, the portal
tells you so in plain words — for example *"You can view awarded entries
but not change them — that is the desk2 desk's work."* That is not a
fault; it is the rule working.

---

# Part 1 — For Mani: quotation → awarded

## 1.1 Make a new quotation

1. Sign in and open **Quotations** in the left menu.
2. You land on the **New Quotation** tab.
3. **Quotation No.** is filled in for you with the next free number
   (for example `Q-361/12/2026`). **You can type over it.**
   - Entering an old quotation? Type its real number.
   - If that number is already used, you get:
     *"Quotation number Q-360/12/2026 already exists"*. Nothing is saved
     and nothing is overwritten — pick another number.
   - An unusual number is still accepted. You will see a note:
     *"This number does not match the usual pattern (Q-\<number\>/MM/YYYY)
     - it has been saved as entered."* That is only a reminder, not an
     error. Your quotation **is** saved.
4. **Quotation Date** is today by default. **Change it** to the real date
   when you are entering an old quotation.
5. Pick **Category** — *Product* or *Service*. The fields below change to
   match.
6. Fill in the customer: Company Name, Address, City, **State**, Pincode,
   GSTIN.
   - The State you pick decides the tax: **Karnataka → CGST + SGST**, any
     other state → **IGST**. The portal shows which one it is using, so
     you can check at a glance.
7. Add your items (Part No, Product, Description, Qty, Unit, HSN, Rate).
   The amount per line and the GST are worked out as you type.
8. Two buttons:
   - **Save Quotation** — saves without making a PDF. Status stays
     *Draft*. Use this when you are not finished.
   - **Generate PDF** — saves **and** makes the PDF. Status becomes
     *Final*.

> _[Screenshot placeholder: New Quotation screen, with Quotation No. and
> Quotation Date circled]_

## 1.2 Edit or renumber an existing quotation

1. **Quotations → Past Quotations**.
2. Find the quotation (use the search box) and press **Edit**.
3. The screen opens with everything filled in. The **Quotation No.** and
   **Quotation Date** are both editable.
4. To renumber it, type the new number and press **Save Changes** or
   **Generate PDF**.
   - The PDF is renamed to the new number, **and so are all the older
     versions** (`_v1`, `_v2`, …). Nothing is left behind under the old
     number.
   - The change is recorded in the audit log: old number, new number, who
     did it, when.
5. You can only edit your own desk's quotations. MD can edit any.

> _[Screenshot placeholder: Edit screen showing a changed quotation
> number and the "Change this to renumber the quotation" hint]_

## 1.3 Mark a quotation as Awarded

This is the step that tells the Sales desk there is an order to invoice.

1. Open **Tender** in the left menu, then the **Awarded** tab, then
   **Add Awarded**.
2. **Step 1 — pick the quotation or tender.** Type any part of the number,
   the client name or the date into the search box. The list shows, for
   each one: **number, client, date, value**, and a tag saying whether it
   came from a *quotation* or a *tender*.
   - If it already has an awarded entry, it is tagged
     **"Already awarded"**.
3. Press the one you want. The portal fills in **Client Name, Address,
   State** and **Category** for you, and the **State Code** fills itself
   in from the State. You can change any of them.
4. A **View quotation** link appears so you can check the original before
   you save.
5. **Step 2 — award details.** Offer No., Awarded Value, P.O. No.,
   **Award / P.O. Date**.
6. **Step 3** changes with the Category:
   - **Product** — Type of Product, Quantity, Unit, Delivery Date.
   - **Service** — Type of Audit (pick from the list or type your own),
     No. of Audits, Frequency, **Validity From** and **Validity To**.
7. **Step 4** — Scope of Work, Location, and any other details.
8. Press **Save Awarded Entry**.

**What happens when you save**

- The quotation's status becomes **Awarded**, and you will see that in
  **Past Quotations**.
- The portal tells you exactly what it did, for example:
  *"Awarded entry saved. The linked quotation is now marked Awarded."*
- If the number did not match any quotation or tender, it says so instead
  of pretending it linked something:
  *"Note: no matching quotation or tender was found for this number, so no
  status was changed."*

**One award per quotation.** If that offer already has an awarded entry,
the save is refused with the existing P.O. number and value shown. Only
**MD** can replace it — MD gets an extra **Replace existing entry**
button.

> _[Screenshot placeholder: Add Awarded, Step 1 search list with an
> "Already awarded" tag visible]_

---

# Part 2 — For Lijo: awarded → sales invoice

## 2.1 See what has been awarded

1. Open **Tender → Awarded**. You can **read** this list even though it
   belongs to the Tender desk — that is deliberate, so you can see what
   needs invoicing.
2. The list shows Offer No., Category, Client, State, P.O. No., Value,
   P.O. Date and who created it.
3. You cannot change anything here. If you need a correction, ask Mani.

> _[Screenshot placeholder: Awarded list as seen by the Sales desk]_

## 2.2 Raise the sales invoice

1. Open **Invoices** in the left menu.
2. Pick the awarded entry you are invoicing. The client details come
   across automatically.
3. Fill in **Invoice No.** and **Invoice Date**.
   - A repeated invoice number is refused with a clear message naming the
     existing invoice, its client and its total. This stops the same
     dispatch being billed — and stock being deducted — twice.
4. Add your line items: Description, Quantity, Unit, Per Unit Price. The
   line total and the invoice total are worked out as you type.
5. Check the tax. **Karnataka → CGST + SGST. Any other state → IGST.** It
   switches by itself when you change the State.
6. Check **Subtotal**, **GST**, and **Grand Total** before you save.

> _[Screenshot placeholder: New Invoice screen with the GST breakdown]_

---

# Part 3 — Finding and checking things

## 3.1 Find a record

- **Quotations → Past Quotations** — search box, then Edit, Download or
  Delete.
- **Tender → Saved Tenders** — your desk's tender entries.
- **Tender → Awarded** — all awarded entries.
- **Invoices** — the invoice list.

## 3.2 See the whole chain for one offer

Every record is tied together by its **offer number**. The portal can
show you Quotation → Awarded → Sales for any offer number, including the
invoice count and total. Today this is available to the system (and used
by the Awarded screen's "Already awarded" tag); the on-screen panel is
listed under "Coming soon" below.

## 3.3 Who changed what

Every create, edit, delete and status change is written to a tamper-proof
audit log with **who, when, which record and which fields changed**.

Customer names, addresses, GSTINs, phone numbers and e-mail addresses are
**deliberately never written to that log** — only the field *names*, and
the before/after totals. If you need to know what a value used to be, the
record itself is the place to look, not the log.

---

# Coming soon (not built yet — do not look for these)

Being honest about this so you are not hunting for buttons:

- **Sales module upgrade** — "Apply GST" on/off switch, the
  0 / 5 / 12 / 18 / 28 % rate dropdown, HSN/SAC per line, invoice
  Address, P.O. Date, Type of Supply, GSTIN, and the **Grand Total in
  words** ("Rupees One Lakh … Only"). The calculations behind all of
  these are built and tested; the invoice screen has not been connected
  to them yet.
- **New Tender/Quotation fields on screen** — City, Pincode, State Code,
  Client GSTIN, Contact person, Phone, Email. The portal already accepts
  and stores them; the boxes are not on the form yet.
- **List upgrades** — filters (category, date range, state, client,
  status), sorting, paging, and **Excel export**.
- **Linked records panel** — the Quotation ↔ Awarded ↔ Sales view
  on-screen with clickable links.
- **One "Tenders & Sales" menu group** holding Quotations, Awarded and
  Sales Invoices together. Today they sit under **Operations** as
  *Quotations*, *Tender* and *Invoices*.
- **Payment status** on an invoice (Unpaid / Partly paid / Paid).
- **Accounts desk read-only access** to Sales invoices.

See `docs/PORTAL_UPGRADATION_STATUS.md` for the full requirement-by-
requirement position.

---

# If something goes wrong

- **"… already exists"** — that number is taken. Use a different one.
  Nothing was saved and nothing was overwritten.
- **"You can view … but not change them"** — that record belongs to
  another desk. Ask them, or ask MD.
- **"Your role does not have access to …"** — your desk is not set up for
  that screen. Ask MD if you think it should be.
- **A note in orange** — the action *worked*; the note is a reminder
  (an unusual number, or nothing to link to). Red is a real failure.
- Anything else: tell Priyanshu the **record number**, the **time**, and
  what you were pressing. The audit log and the server log together will
  show what happened.
