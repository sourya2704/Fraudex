# FrauDex — Final Presentation Script

**Presented by:** Varun Yadav & Sourya Singh · **Project by:** Sourya Singh
**Deck:** 13 slides · **Talk:** about 12 minutes + 3–4 minute live demo
**Live site:** https://fraudex-y5m0.onrender.com

How to use this script:

- **[V]** = Varun speaks, **[S]** = Sourya speaks.
- Lines in *italics* tell you what to point at on the slide.
- You don't have to read word for word. Each slide has a headline and an
  "In simple words" line you can glance at.
- **Before the presentation, open the live site once**, about 5 minutes early.
  The free server sleeps when unused and takes about a minute to wake up.

---

## Slide 1 — Cover (≈ 45 s) · [V]

> Good morning everyone. I’m Varun Yadav, and with me is Sourya Singh.
> Our project is **FrauDex** — an AI-powered system that catches fraud in
> company invoices *before* the money is paid.
>
> *(Point at the 3D animation.)* This animation shows the idea: invoices
> circle the shield, a scanner beam checks each one, and the suspicious ones
> light up in red.
>
> *(Point at the four coloured pills.)* FrauDex checks every invoice in three
> ways — rules, a machine-learning model and AI agents — and then a **human
> decides**. The project is live on the internet, and we’ll show it at the end.

## Slide 2 — The problem (≈ 1 min) · [V]

> Companies receive hundreds of invoices every month. Checking each one by hand
> is slow and boring, so mistakes slip through.
>
> *(Point at 5%.)* According to the ACFE, a typical organisation loses about
> **5% of its yearly revenue to fraud**.
>
> *(Go down the three cards.)* The three most common invoice tricks are:
> - **Duplicate bills** — the same invoice is sent twice and paid twice.
> - **Fake vendors** — a company that doesn’t exist sends bills for work never done.
> - **Split or tampered bills** — a big bill is split to stay under the
>   manager’s approval limit, or the GST is changed.
>
> FrauDex is built to catch exactly these.

## Slide 3 — Our solution (≈ 45 s) · [V]

> Our answer is FrauDex. It does four things. *(Go left to right.)*
> 1. **Reads it** — pulls out the number, dates, amounts, GST and vendor, even from a scanned photo.
> 2. **Checks it** — rules, an ML model and AI agents give a risk score from 0 to 100.
> 3. **Explains it** — says *why* it looks risky and quotes the company policy behind each warning.
> 4. **You decide** — *(point at the green card)* a reviewer approves or rejects, with a reason saved in the audit log.
>
> The AI only advises; a person always makes the final call.

## Slide 4 — The journey of one invoice (≈ 1 min) · [V]

> This is the life of one invoice, in six steps. *(Follow the arrows.)*
> 1. It **arrives** — uploaded as a PDF or photo, or picked up from the company’s email.
> 2. It’s **read** — PDF text extraction, or OCR for scanned images.
> 3. It’s **checked** — about 20 rules plus our ML model give a 0–100 risk score.
> 4. It’s **explained** — seven AI agents write why, citing policies.
> 5. It’s **decided** — a reviewer approves or rejects.
> 6. FrauDex **learns** — those decisions can retrain the model, and every step is logged.

## Slide 5 — Complete workflow (≈ 1 min) · [V]

> *(Point at the left boxes.)* This one picture shows the whole system. An invoice
> can come in three ways: a single **upload**, a **bulk upload** of up to 50 files,
> or automatically from the company’s **email inbox**, every 5 minutes.
>
> *(Follow the arrows left to right.)* **1 · Read** — OCR and the parser pull out
> every field. **2 · Check** — rules plus the ML model give a 0–100 risk score.
> **3 · Explain** — seven AI agents write why, citing policy. **4 · Decide** — a
> reviewer approves or rejects.
>
> *(Point at the bottom.)* High-risk invoices send **alerts** to the admins, every
> step goes into the **audit log**, and *(trace the dashed green line)* the
> reviewer’s decisions go back to **retrain the model** — so FrauDex keeps learning.
> Now Sourya will explain how the checking works inside.

## Slide 6 — Three layers of checking (≈ 1 min) · [S]

> Thanks Varun. *(Point at the spinning 3D stack.)* Think of FrauDex as three
> filters stacked on top of each other — you can see an invoice dropping
> through all three.
>
> - **Bottom — Rules:** about 20 clear checks, like “is this invoice number
>   already used by this vendor?” or “is this GST rate valid in India?”. Easy
>   to explain, but they miss clever tricks.
> - **Middle — ML model:** trained on 10,000 invoices; it spots patterns no
>   single rule can see.
> - **Top — AI agents:** they look at everything together and write a report.
>
> *(Point at “In simple words”.)* It’s like three security guards in a row — if
> one misses a trick, the next one can still catch it.

## Slide 7 — Seven AI agents (≈ 1.5 min) · [S]

> The top layer is seven AI agents, built with **LangGraph**. *(Go along the row.)*
> Each agent has one small job: read the invoice, check duplicates, study the
> vendor, compare with history, find the matching policy, give a risk score,
> and finally write the report.
>
> *(Point at “In simple words”.)* It works like an assembly line.
>
> Step 5, the **policy finder**, uses a technique called **RAG** —
> retrieval-augmented generation. We stored **34 policy passages**: Indian GST
> rules and one written rule for every fraud flag. *(Point at the example
> report.)* So the report quotes real policy — “Policy P1: the same vendor and
> the same invoice number already exist” — instead of making things up.
>
> The final score is **60% rules + 40% AI**, and if no AI model is available,
> FrauDex still works using rules and the ML model.

## Slide 8 — The machine-learning model (≈ 1.5 min) · [S]

> *(Point at the four numbers.)* We trained the model on **10,000 invoices**
> covering **9 fraud types**. For every invoice it looks at **21 clues** — for
> example: how much bigger is this amount than the vendor’s usual bill, has the
> GST rate changed, has this invoice number been used before.
>
> *(Point at “In simple words”.)* Like a doctor reading 21 test results, the
> model reads 21 clues and says how likely the invoice is to be fraud.
>
> *(Point at the bars.)* On invoices it had never seen, rules alone caught
> **74.9%** of frauds. Adding the model raised that to **90.6%**.
>
> *(Point at the red “Bug” card.)* We also found and fixed a real bug: the model
> was 99.7% sure a normal invoice was fraud, because in our training data only
> fake invoices had paise in the amount. That’s called **data leakage**. After
> fixing the data, that invoice scores 12.8%.
>
> And we made scoring **120 times faster** — from 4.5 seconds to 37 milliseconds per invoice.

## Slide 9 — Invoices by email (≈ 1 min) · [S]

> Most companies receive invoices by email, so FrauDex can read the inbox itself.
> *(Go down the four steps.)* The company connects its Gmail once with a Gmail
> **App Password**. FrauDex checks for new mail every 5 minutes. Every PDF, JPG
> or PNG attachment becomes an invoice, is fraud-checked, and the owner gets a
> notification. Emails stay unread, the same email is never imported twice, and
> the password is stored encrypted.
>
> *(Point at the right side.)* We tested this on our live site: a normal Eatclub
> food bill came in and scored **LOW, 18/100**. Then we emailed our fraud demo
> invoice and it scored **CRITICAL, 100/100** — it caught the duplicate number,
> the due date before the invoice date, the wrong 21% GST, and the amount just
> under the ₹1 lakh approval limit.

## Slide 10 — Many companies, one FrauDex (≈ 1 min) · [S]

> FrauDex works like a real online product: many companies can use it at the
> same time. *(Point at the two company boxes.)* When someone signs up, a new
> company is created. Our demo company has 983 invoices; a new company like
> Sharma Traders starts empty and never sees the demo data. Only the trained
> model and the policy library are shared.
>
> *(Point at the table.)* Inside a company there are three roles: **Admin**,
> **Finance manager** and **Employee**.
>
> *(Point at “How it is kept apart”.)* Technically, after login every database
> query is automatically limited to the user’s company, so data can never leak
> between companies — even if a developer forgets a filter.

## Slide 11 — Features (≈ 45 s) · [V]

> To sum up the product, *(touch each card quickly)*: email inbox import, bulk
> upload of 50 files with a “Check all” button that scans about 1,000 invoices
> in a minute, a profile page for every vendor, separate companies with teams,
> a model that learns from reviewers with one-click rollback, and a full audit
> log with instant alerts. All in a 3D animated dashboard with dark and light mode.

## Slide 12 — Built, tested, deployed (≈ 45 s) · [S]

> *(Left card.)* The backend is **FastAPI** with **PostgreSQL**; the frontend is
> **React** with Tailwind and three.js; the model uses **scikit-learn**; the AI
> agents use **LangGraph** with Gemini or Ollama; OCR uses **Tesseract**.
>
> *(Middle card.)* We wrote **38 automated tests**, plus browser tests of every screen.
>
> *(Right card.)* It runs as one **Docker** image, live on **Render** with a
> **Neon** PostgreSQL database, with JWT login, hashed and encrypted passwords,
> roles and an audit log. Let us show you the live site.

## Live demo (≈ 3–4 min) · [S] drives, [V] explains

Do this **after slide 12**, then come back to slide 13.

1. **Open** https://fraudex-y5m0.onrender.com and log in as the **demo admin**
   (the email and password set in Render).
2. **Dashboard** — “These are the 983 demo invoices.”
3. **Invoices → Check all** — “It checks all of them in about a minute.”
4. **Fraud Detection** → open a red (critical) invoice — show the flags.
   Press **Run AI Analysis** → scroll to **Policies cited (P1, P2…)**.
5. **Review** — choose **Reject**, type a reason, submit — “The decision is saved in the audit log.”
6. **Vendors** → open one vendor — show the monthly charts.
7. **Log out**, log in as the **Sharma Traders** company account —
   “A different company: it sees only its own invoices, not the 983.”
8. **Email demo** (optional): from your phone, email `invoice_7_fraud_demo.pdf`
   to the **connected Gmail inbox**, then **Settings → Connected inboxes → Check now**
   → the bell shows *“Invoice received by email … CRITICAL”*.

If the internet fails, show the slides 7–9 screenshots and say what would happen.

## Slide 13 — Thank you (≈ 30 s) · [V]

> That brings us to the end. FrauDex reads every invoice — even ones that arrive
> by email — checks it with rules, a trained model and AI agents, explains why in
> plain words, and leaves the final decision to a person.
>
> In future we’d like to train on real labelled invoices, add Google sign-in for
> Gmail, verify GSTINs live with the government API, and store files in the cloud.
>
> **Thank you.**

---

## Quick answers if they ask

| Question | Short answer |
|---|---|
| Why not only AI? | Rules are explainable and certain; ML finds hidden patterns; AI explains. Together they catch 90.6% vs 74.9% for rules alone, and a human still decides. |
| Why gradient boosting, not deep learning? | Invoices are table data with 21 features. Gradient boosting is the best model for that, needs less data, is fast, and shows which features matter. |
| Precision vs recall? | Recall = how many frauds we catch (90.6%). Precision = how many flags are real fraud (77.9%). For fraud, missing one is costly, so recall matters more; the reviewer filters false alarms. |
| Where did the data come from? | 10,000 synthetic (realistic, generated) invoices, because real company invoices are private. That’s why the model can retrain on real reviewer decisions. |
| What is data leakage? | The model learning a shortcut that won’t exist in real life — our “paise = fraud” bug. |
| What is RAG? | Find the relevant documents first, then let the AI answer using them. Our reports quote real policy passages. |
| How does the email feature avoid duplicates? | Each email’s Message-ID and attachment are recorded, and only new emails are read. |
| How is the Gmail password protected? | It’s an App Password (not the real password), stored encrypted with Fernet, never shown by the API, and can be revoked in Google anytime. |
| How are companies kept apart? | After login, every database query is automatically limited to the user’s company (SQLAlchemy hooks). |
| What if the AI is down? | FrauDex still works on rules + ML and writes a summary that cites policies. It never invents an AI score. |
| What did each of you do? | Sourya: the full backend and AI/ML — APIs, database, fraud rules, ML model, AI agents, RAG, email import, multi-company, tests, deployment. Varun: [fill in your part — e.g. frontend, testing, documentation, presentation]. |
