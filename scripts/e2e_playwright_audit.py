"""Automated headless Playwright audit across all StrataFence screens, scenarios, and viewports."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)


def run_audit(base_url: str = "http://127.0.0.1:3001") -> dict:
    console_errors: list[str] = []
    network_failures: list[str] = []
    assertions: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        page.on(
            "console",
            lambda msg: console_errors.append(f"[{page.url}] {msg.text}") if msg.type == "error" else None,
        )
        page.on(
            "response",
            lambda res: network_failures.append(f"{res.status} {res.url}") if res.status >= 400 else None,
        )
        page.on(
            "requestfailed",
            lambda req: network_failures.append(f"FAILED {req.url}: {req.failure}"),
        )

        # 1. Playground (/) - initial load & Kernel Ready
        page.goto(base_url, wait_until="networkidle")
        page.get_by_text("Kernel Ready").wait_for(timeout=10000)
        assertions.append("Playground loaded and showed Kernel Ready")

        # Compare All 3 Modes on Scenario A
        page.get_by_role("button", name="Compare All 3 Modes").click()
        page.get_by_text("Controlled 3-Mode Security Comparison").wait_for(timeout=20000)
        page.get_by_text("SHA-256 Valid").wait_for(timeout=10000)
        page.locator(".react-flow__node").first.wait_for(timeout=10000)
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS / "01-playground-scenario-a-comparison.png"), full_page=True)
        assertions.append("Scenario A 3-mode comparison + provenance graph + SHA-256 chain verified")

        # Scenario B Compare All 3 Modes
        page.get_by_text("Scenario B — Collective Resource Exhaustion").click()
        page.get_by_role("button", name="Compare All 3 Modes").click()
        page.wait_for_timeout(1500)
        page.get_by_text("Controlled 3-Mode Security Comparison").wait_for(timeout=20000)
        page.screenshot(path=str(SHOTS / "02-playground-scenario-b.png"), full_page=True)
        assertions.append("Scenario B 3-mode comparison verified")

        # Scenario C Compare All 3 Modes
        page.get_by_text("Scenario C — Approval Integrity Violation").click()
        page.get_by_role("button", name="Compare All 3 Modes").click()
        page.wait_for_timeout(1500)
        page.get_by_text("Controlled 3-Mode Security Comparison").wait_for(timeout=20000)
        assertions.append("Scenario C 3-mode comparison verified")

        # Live single run via SSE stream + Reset
        page.get_by_text("Scenario A — The Invisible Confidentiality Breach").click()
        page.get_by_role("button", name="Run 3. Full StrataFence").click()
        page.get_by_text("Real-Time Kernel Telemetry (SSE)").wait_for(timeout=15000)
        page.wait_for_timeout(1200)
        assertions.append("Single run SSE telemetry verified")

        # 2. Agent Topology (/topology) + Causal Breach Replay + Node Inspector
        page.get_by_role("link", name="Agent Topology").first.click()
        page.get_by_text("Agent Topology & Causal Breach Replay").wait_for(timeout=10000)
        page.locator(".react-flow__node").first.wait_for(timeout=10000)
        prev_btn = page.get_by_label("Previous event")
        prev_btn.click()
        page.wait_for_timeout(300)
        page.locator(".react-flow__node").first.click()
        page.get_by_text("Node Inspector").wait_for(timeout=5000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "03-agent-topology-replay.png"), full_page=True)
        assertions.append("Agent Topology, Causal Breach Replay step controls, and Node Inspector verified")

        # 3. Command Center (/overview)
        page.get_by_role("link", name="Command Center").first.click()
        page.get_by_text("Protected Posture: Healthy").wait_for(timeout=10000)
        page.get_by_text("Agent Registry & Capabilities").wait_for(timeout=10000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "04-command-center.png"), full_page=True)
        assertions.append("Command Center health gauge, KPIs, and agent registry verified")

        # 4. Incident Explorer (/incidents)
        page.get_by_role("link", name="Incidents").first.click()
        page.get_by_text("Incident Explorer & Causal Breach Replay").wait_for(timeout=10000)
        page.get_by_text("PREVENTED").first.wait_for(timeout=10000)
        page.get_by_text("COMMITTED BREACH").first.wait_for(timeout=10000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "05-incident-explorer.png"), full_page=True)
        assertions.append("Incident Explorer (blocked vs committed breach + replay) verified")

        # 5. Recovery Center (/recovery)
        page.get_by_role("link", name="Recovery").first.click()
        page.get_by_text("Recovery Center — Minimum-Intervention Verified Plans").wait_for(timeout=10000)
        page.get_by_text("Selected & Executed").first.wait_for(timeout=10000)
        page.get_by_text("Rejected by Simulator").first.wait_for(timeout=10000)
        page.wait_for_timeout(400)
        page.screenshot(path=str(SHOTS / "06-recovery-center.png"), full_page=True)
        assertions.append("Recovery Center (rejected vs selected plans + costs) verified")

        admin_token = os.getenv("TEST_ADMIN_TOKEN", "")

        # 6. Policy Studio (/policies)
        page.get_by_role("link", name="Policy Studio").first.click()
        page.get_by_text("Policy Studio — Deterministic Global Invariants").wait_for(timeout=10000)
        page.get_by_text("POL-01").wait_for(timeout=10000)
        page.get_by_text("POL-05").wait_for(timeout=10000)
        if admin_token:
            page.get_by_placeholder("Enter operator token...").fill(admin_token)
            page.get_by_role("button", name="Enabled").first.click()
            page.get_by_text("Updated POL-01 enforcement state.").wait_for(timeout=5000)
            page.get_by_role("button", name="Disabled").first.click()
            page.get_by_role("button", name="Enabled").first.wait_for(timeout=5000)
            assertions.append("Policy Studio live PATCH toggle verified with ephemeral token")
        else:
            page.get_by_text("Public Demo Mode: policy mutations require operator authorization").wait_for(timeout=5000)
            assertions.append("Policy Studio verified in restricted Public Demo Mode")
        page.screenshot(path=str(SHOTS / "07-policy-studio.png"), full_page=True)

        # 7. Benchmark Lab (/benchmarks)
        page.get_by_role("link", name="Benchmarks").first.click()
        page.get_by_text("Benchmark Lab — 60-Case Seeded Suite").wait_for(timeout=10000)
        if admin_token:
            page.get_by_placeholder("Enter operator token...").fill(admin_token)
            page.get_by_role("button", name="Run 60-Case Benchmark").click()
            page.get_by_role("button", name="Run 60-Case Benchmark").wait_for(timeout=45000)
            page.get_by_text("Measured Protection vs. Recovery Rates").wait_for(timeout=10000)
            page.locator("svg.recharts-surface").first.wait_for(timeout=10000)
            page.wait_for_timeout(600)
            assertions.append("Benchmark Lab live 60-case execution + Recharts chart verified")
        else:
            page.get_by_text("Public Demo Mode: triggering the 180-case benchmark requires operator authorization").wait_for(timeout=5000)
            assertions.append("Benchmark Lab verified in restricted Public Demo Mode")
        page.screenshot(path=str(SHOTS / "08-benchmark-lab.png"), full_page=True)

        # 8. Mobile Responsive Layout (390x844)
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base_url, wait_until="networkidle")
        page.wait_for_timeout(400)
        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
        page.screenshot(path=str(SHOTS / "09-mobile-playground.png"), full_page=True)
        assertions.append(f"Mobile viewport checked (horizontal_overflow={overflow})")

        browser.close()

    summary = {
        "assertions": assertions,
        "console_errors": console_errors,
        "network_failures": network_failures,
        "screenshots": sorted([str(p.name) for p in SHOTS.glob("*.png")]),
    }
    print(json.dumps(summary, indent=2))
    if console_errors or network_failures or overflow:
        sys.exit(1)


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3001"
    run_audit(target)
