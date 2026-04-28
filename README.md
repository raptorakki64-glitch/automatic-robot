# AI Marketing Automation Engine

A blueprint for a fully autonomous, AI-driven marketing engine that generates
content, nurtures leads, and runs sales follow-ups end-to-end.

The system is organized as three coordinated loops sharing one event bus, one
CRM/data warehouse, and one knowledge base of brand context.

```
                      ┌──────────────────────────┐
                      │   Brand Knowledge Base   │  ← RAG (pgvector / Pinecone)
                      │  (voice, ICP, products)  │
                      └────────────┬─────────────┘
                                   │
   ┌───────────────┐       ┌───────┴────────┐       ┌────────────────┐
   │  CONTENT LOOP │──────▶│   EVENT BUS    │◀──────│ FOLLOW-UP LOOP │
   │  (top funnel) │       │ (Kafka / SQS)  │       │ (bottom funnel)│
   └───────┬───────┘       └───────┬────────┘       └────────┬───────┘
           │                       │                         │
           ▼                       ▼                         ▼
       Channels              ┌──────────┐                Sales reps
   (blog, social,            │  CRM +   │                + AI SDR
    SEO, ads)                │ Warehouse│
                             └────┬─────┘
                                  │
                          ┌───────┴────────┐
                          │  NURTURE LOOP  │  ← lifecycle stages
                          │  (mid funnel)  │
                          └────────────────┘
```

---

## 1. Tools Stack

| Layer | Tool | Role |
|---|---|---|
| **LLMs** | Claude Sonnet 4.6 | Long-form content, reasoning, drafting |
| | Claude Haiku 4.5 | Classification, routing, summarization at scale |
| | Claude Opus 4.7 | Strategy generation, complex analysis |
| | OpenAI GPT-4.1 (fallback) | Redundancy on outage |
| **Orchestration** | Temporal or n8n | Durable workflows, retries, scheduling |
| | LangGraph | Multi-step agent flows with state |
| **Knowledge / RAG** | pgvector (Postgres) | Brand voice, past content, product docs |
| | Unstructured.io | Document parsing for ingestion |
| **CRM** | HubSpot or Salesforce | Lead/contact/deal state of record |
| **Data Warehouse** | BigQuery / Snowflake | Behavioral events, attribution |
| | Segment / RudderStack | CDP — unified event collection |
| **Email** | Customer.io or SendGrid | Transactional + lifecycle email |
| **Social / Publishing** | Ayrshare or Buffer API | Post to LinkedIn, X, IG, FB |
| **SEO Research** | DataForSEO / Ahrefs API | Keyword + SERP intelligence |
| **Image / Video** | Replicate (FLUX, Veo) | Hero images, social creative |
| **Voice** | ElevenLabs + Twilio | AI voicemail / call follow-up |
| **Lead Enrichment** | Clearbit, Apollo, Hunter | Contact + firmographic data |
| **Lead Scoring** | Custom model on warehouse | Fit × intent score |
| **Analytics** | PostHog or Mixpanel | Product + site behavior |
| **Observability** | Langfuse or Helicone | LLM call tracing, eval, cost |
| **Secrets** | Doppler / AWS Secrets Mgr | API keys |
| **Compute** | AWS Lambda / Cloud Run | Stateless workers |
| **Queue** | SQS / Kafka | Async event bus |

---

## 2. Workflow Architecture

### 2.1 Content Generation Loop (top of funnel)

**Cadence:** continuous, with a weekly editorial planning pass.

**Agents:**
1. **Researcher** — pulls keyword opportunities, competitor SERPs, trending
   topics, internal product updates.
2. **Strategist** — scores topics by ICP relevance × search volume × business
   priority; selects what to produce.
3. **Writer** — drafts the asset (blog, LP copy, social thread, email) using
   RAG against the brand voice corpus.
4. **Editor** — fact-checks against sources, enforces style guide, flags any
   claim that lacks a citation.
5. **Visual** — generates hero image / social creative.
6. **Publisher** — pushes to CMS, schedules social, requests indexing.
7. **Analyst** — measures performance after 7/30 days, writes back into the
   strategist's prior so future picks improve.

### 2.2 Lead Nurture Loop (mid funnel)

**Trigger:** any inbound signal — form fill, content download, pricing visit,
demo no-show, free-tier signup.

**Agents:**
1. **Enricher** — Clearbit / Apollo lookup; resolves person → company →
   firmographics.
2. **Scorer** — combines fit (ICP match) and intent (recent behavior) into a
   0–100 score; assigns lifecycle stage.
3. **Segmenter** — places lead into a journey: educate, activate, expand,
   recover.
4. **Personalizer** — for each touch, generates a message tailored to role,
   industry, last action, and recent product usage. Pulls proof points from RAG.
5. **Channel Router** — picks email / LinkedIn DM / in-app / SMS based on
   lead's prior engagement.
6. **Optimizer** — multi-armed bandit on subject lines, CTAs, send times.

### 2.3 Sales Follow-Up Loop (bottom funnel)

**Trigger:** lead score crosses MQL→SQL threshold, demo booked, trial near
conversion, deal stalled > N days.

**Agents:**
1. **AI SDR** — drafts the first outreach (email + LinkedIn) referencing the
   specific signal that triggered the handoff.
2. **Meeting Scheduler** — Calendly / Chili Piper integration; books meetings
   without human in the loop.
3. **Call Prepper** — pre-meeting brief: company background, recent news,
   product usage, likely objections, suggested talk track.
4. **Note-taker** — transcribes the call (Gong/Fathom), extracts next steps,
   writes them back to CRM.
5. **Follow-up Composer** — within 30 min of a call, drafts a recap + next
   steps email; rep approves with one click.
6. **Stall Rescuer** — when a deal sits idle, generates a tailored re-engage
   message; escalates to AE only if the lead replies.

---

## 3. Integration Logic (step-by-step)

### 3.1 Bootstrapping the brand brain

1. Ingest the company website, product docs, sales decks, top-performing past
   content, ICP definitions, and competitor positioning into Unstructured.io.
2. Chunk (≈800 tokens, 100 overlap), embed with `voyage-3` or `text-embedding-3`,
   write to pgvector with metadata: `{source, doc_type, audience, last_seen}`.
3. Generate a **style guide** prompt: tone, banned phrases, sentence length
   distribution, examples. Store as a system prompt fragment.
4. Generate the **ICP prompt**: titles, industries, company size, pains, jobs.
   Store the same way.
5. Re-embed weekly; expire stale chunks via `last_seen`.

### 3.2 Content loop — one cycle

```
cron(daily 06:00 UTC)
  └─▶ research.fetch_topics()           # DataForSEO, RSS, product changelog
        └─▶ strategist.score_and_pick(N=5)
              └─▶ writer.draft(topic, RAG=style+ICP+product)
                    └─▶ editor.review(draft)         # fail → loop max 2x
                          └─▶ visual.generate(brief)
                                └─▶ publisher.publish_and_distribute()
                                      ├─▶ CMS (Webflow / Sanity / Ghost)
                                      ├─▶ Ayrshare → LinkedIn / X / IG
                                      ├─▶ Customer.io → newsletter segment
                                      └─▶ emit event "content.published"
analyst (cron 7d / 30d after publish):
  pull GA4/PostHog metrics → write reward back to strategist's bandit table
```

Guardrails: every draft is run through a hallucination check (each factual
claim must map to a source URL or a RAG chunk); failures are routed to a human
queue, not silently shipped.

### 3.3 Nurture loop — event-driven

```
event: form.submitted | content.downloaded | pricing.viewed
  └─▶ enricher.run(email)
        └─▶ scorer.compute(fit, intent) → write to CRM
              └─▶ segmenter.assign_journey(lifecycle_stage)
                    └─▶ scheduler.enqueue_next_touch(delay)
                          └─▶ personalizer.compose(touch, RAG=case_studies)
                                └─▶ channel_router.send()
                                      └─▶ emit "touch.delivered"
event: email.opened | link.clicked | reply.received
  └─▶ scorer.recompute()  # may trigger MQL→SQL handoff
```

Hard rule: if a lead replies in natural language, the AI never auto-replies in
a sales context — it drafts and posts to the AE's inbox/Slack for 1-click send.

### 3.4 Follow-up loop — handoff to humans + AI SDR

```
event: lead.score >= SQL_THRESHOLD
  └─▶ AI_SDR.draft_outreach(lead, signal)
        └─▶ AE approves in Slack (✅ / ✏️)
              └─▶ send via rep's mailbox (Gmail/Outlook OAuth)
                    └─▶ scheduler.watch_for_reply(timeout=72h)

event: meeting.booked
  └─▶ call_prepper.brief()   # 30 min before meeting → Slack DM to AE
event: call.ended (Gong webhook)
  └─▶ notetaker.extract(transcript) → CRM next_steps + tasks
        └─▶ followup_composer.draft_recap()
              └─▶ AE 1-click send

cron(hourly): stalled_deals = deals where last_activity > 7d AND stage in [demo, proposal]
  └─▶ stall_rescuer.compose_per_deal()
        └─▶ AE approval queue
```

### 3.5 Cross-loop integration

- **Single source of truth:** CRM holds the authoritative lead/deal state.
  All agents read/write through a thin CRM service (`crm.py`) that enforces
  schema and dedupes.
- **Event bus:** every meaningful action (`content.published`, `lead.scored`,
  `email.replied`, `meeting.booked`) is published to SQS/Kafka. Loops subscribe
  to the events they care about — no point-to-point coupling.
- **Shared memory:** all loops read from the same pgvector knowledge base, so
  the writer, the personalizer, and the AI SDR all sound on-brand.
- **Shared eval harness:** every LLM call is logged in Langfuse with prompt,
  output, cost, latency, and a downstream success label (did the email get
  opened? did the meeting book? did the deal close?). Weekly batch evals
  promote/demote prompt versions.

### 3.6 Safety, compliance, and human-in-the-loop

- **Approval gates** on anything that leaves the building to a real prospect:
  outbound sales emails, public social posts on regulated topics, pricing
  claims.
- **PII boundary:** lead PII never enters the LLM prompt unless the call is
  routed through a privacy-aware proxy that redacts → calls → un-redacts.
- **Unsubscribe + consent:** every send checks a central suppression list
  before dispatch; CAN-SPAM / GDPR / CASL footers are templated, not generated.
- **Rate limits:** per-domain caps on outbound to prevent spam-trap behavior;
  per-channel caps to avoid LinkedIn jail.
- **Kill switch:** a single feature flag (`marketing.autopilot.enabled`) halts
  every outbound action while keeping inbound enrichment and scoring running.

---

## 4. Build order (90-day plan)

1. **Weeks 1–2** — Stand up CRM, CDP, warehouse, event bus, secrets, Langfuse.
   Ingest the brand brain into pgvector.
2. **Weeks 3–4** — Content loop end-to-end on a single channel (blog). Ship
   the editor + hallucination check. Get one piece per week through with
   human approval at the publish step.
3. **Weeks 5–6** — Add nurture loop: enrichment + scoring + a 5-touch journey.
   Wire the suppression list and consent checks first.
4. **Weeks 7–8** — Add AI SDR with AE approval gate. No auto-send to humans
   yet.
5. **Weeks 9–10** — Add call prepper, note-taker, recap composer.
6. **Weeks 11–12** — Turn on the bandit optimizer, the stall rescuer, and
   weekly eval-driven prompt promotion. Begin removing approval gates only
   on touches with a proven >X% reply rate and <Y% complaint rate.

---

## 5. Repository layout (suggested)

```
.
├── README.md                  # this file
├── infra/                     # IaC: queues, warehouse, vector db
├── services/
│   ├── crm/                   # thin wrapper over HubSpot/Salesforce
│   ├── eventbus/              # publish/subscribe helpers
│   └── rag/                   # ingestion, retrieval, eval
├── agents/
│   ├── content/               # researcher, strategist, writer, editor, ...
│   ├── nurture/               # enricher, scorer, segmenter, personalizer
│   └── sales/                 # ai_sdr, prepper, notetaker, composer
├── workflows/                 # Temporal / n8n definitions
├── prompts/                   # versioned prompt files
├── evals/                     # offline + online eval suites
└── policies/                  # consent, suppression, guardrails
```
