"""End-to-end demo: seed brand brain, run content/nurture/sales loops."""

from marketing_engine import LLM, BrandBrain, CRM, EventBus
from marketing_engine.content import run_content_loop
from marketing_engine.nurture import run_nurture_for_signal
from marketing_engine.sales import run_sales_handoff, run_post_call


def seed_brand(brand: BrandBrain) -> None:
    brand.ingest(
        "style_guide",
        "style_guide",
        "Voice: confident, plain, specific. No filler ('in today's fast-paced world'). "
        "Sentences ≤ 22 words avg. Never use: 'leverage', 'utilize', 'synergy'. "
        "Always lead with the user's outcome, not the product.",
    )
    brand.ingest(
        "icp",
        "icp",
        "ICP: VP/Director of RevOps or Marketing Ops at B2B SaaS, 50-2000 employees, "
        "running HubSpot or Salesforce. Pain: lead routing latency, lost MQLs, "
        "rep capacity wasted on unqualified meetings.",
    )
    brand.ingest(
        "product",
        "product",
        "Product: Pipely — AI-native lead routing layer. Sits between MAP and CRM. "
        "Routes inbound to the right rep in <60s using fit + intent + capacity. "
        "Replaces hand-coded round-robin and stale rules.",
    )
    brand.ingest(
        "case_acme",
        "case_study",
        "ACME Cloud (B2B SaaS, 600 emp): cut MQL→meeting time from 38h to 9 min. "
        "Demo show-rate up 22%. Quote: 'Our reps stopped fighting the queue.'",
    )
    brand.ingest(
        "case_northwind",
        "case_study",
        "Northwind Analytics (mid-market, 250 emp): recovered 18% of MQLs that "
        "were previously dropped due to bad routing. ROI in 6 weeks.",
    )


def main():
    llm = LLM()
    brand = BrandBrain()
    crm = CRM()
    bus = EventBus()
    seed_brand(brand)

    received = []
    bus.subscribe("content.published", lambda p: received.append(("PUB", p["topic"]["title"])))
    bus.subscribe("touch.delivered", lambda p: received.append(("TOUCH", p["email"], p["touch"]["subject"])))
    bus.subscribe("ae.approval_required", lambda p: received.append(("APPROVE", p["email"])))
    bus.subscribe("ae.recap_ready", lambda p: received.append(("RECAP", p["email"])))

    print("=" * 70)
    print("LOOP 1 / CONTENT — generating one post on this week's signals")
    print("=" * 70)
    posts = run_content_loop(
        llm,
        brand,
        bus,
        signals=[
            "Trending: 'AI SDR' search volume up 40% MoM",
            "Competitor X just shipped a routing feature",
            "Internal: ACME case study just closed",
        ],
        n=1,
    )
    for p in posts:
        print(f"\n[{p['topic']['title']}]")
        print(p["body"][:400] + "...\n")

    print("=" * 70)
    print("LOOP 2 / NURTURE — pricing-page visit fires")
    print("=" * 70)
    touch = run_nurture_for_signal(
        llm,
        brand,
        crm,
        bus,
        email="dana@northwind-example.com",
        signal={"type": "pricing.viewed", "detail": "Spent 4 min on pricing page"},
    )
    if touch:
        print(f"\nChannel: {touch['channel']}")
        print(f"Subject: {touch['subject']}")
        print(f"Body:\n{touch['body']}\n")

    print("=" * 70)
    print("LOOP 2/3 BRIDGE — high-intent signal qualifies the lead to SQL")
    print("=" * 70)
    run_nurture_for_signal(
        llm,
        brand,
        crm,
        bus,
        email="dana@northwind-example.com",
        signal={"type": "demo.requested", "detail": "Submitted demo form"},
    )

    print("=" * 70)
    print("LOOP 3 / SALES — AI SDR draft + AE call brief")
    print("=" * 70)
    package = run_sales_handoff(
        llm,
        brand,
        crm,
        bus,
        email="dana@northwind-example.com",
        signal={"type": "demo.requested", "detail": "Submitted demo form after pricing visit"},
    )
    print(f"\nOutreach subject: {package['outreach']['subject']}")
    print(f"Outreach body:\n{package['outreach']['body']}\n")
    print(f"AE brief (talk track):")
    for line in package["brief"]["talk_track"]:
        print(f"  - {line}")

    print("\n" + "=" * 70)
    print("LOOP 3 / SALES — post-call recap from transcript")
    print("=" * 70)
    transcript = (
        "Dana: Right now we're losing maybe a quarter of inbound to bad routing. "
        "Our rules are 18 months old. What's a typical time-to-rep on Pipely?\n"
        "AE: Sub-minute on inbound forms. We can run a 2-week pilot on one segment.\n"
        "Dana: I'd want to see it on the SMB segment first. Send pricing for 50 reps "
        "and a pilot scope by Friday and I'll loop in our CRO.\n"
        "AE: Done. Pilot scope and pricing for 50 seats by Friday."
    )
    recap = run_post_call(llm, brand, crm, bus, "dana@northwind-example.com", transcript)
    print(f"\nNext steps:")
    for s in recap["notes"]["next_steps"]:
        print(f"  - {s}")
    print(f"\nRecap email subject: {recap['recap']['subject']}")
    print(f"Recap body:\n{recap['recap']['body']}")

    print("\n" + "=" * 70)
    print("EVENT BUS LOG")
    print("=" * 70)
    for entry in received:
        print(f"  {entry}")

    print("\n" + "=" * 70)
    print("LLM USAGE")
    print("=" * 70)
    print(f"  Input tokens:       {llm.total.input_tokens:,}")
    print(f"  Output tokens:      {llm.total.output_tokens:,}")
    print(f"  Cache reads:        {llm.total.cache_read:,}  (~10% of normal cost)")
    print(f"  Cache writes:       {llm.total.cache_write:,}  (~125% of normal cost)")
    print(f"  Estimated spend:    ${llm.cost_estimate():.4f}")


if __name__ == "__main__":
    main()
