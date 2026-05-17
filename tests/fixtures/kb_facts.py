"""Synthetic knowledge-base facts per client.

Each fact has source_id + text + citation. The drafter is only allowed to use
these — anything outside is fabrication and must be rejected.
"""

from __future__ import annotations


def fintech_kb_facts() -> list[dict[str, str]]:
    return [
        {
            "source_id": "fintech-kb-audit-rate-2024",
            "text": (
                "IRS small-business audit rate in fiscal year 2024 was 0.38%, "
                "based on the IRS Data Book published February 2025."
            ),
            "citation": "IRS Data Book 2024, table 17",
        },
        {
            "source_id": "fintech-kb-records-7yr",
            "text": (
                "Apex Financial recommends retaining business tax records for seven years, "
                "exceeding the IRS recommended six-year window."
            ),
            "citation": "Apex Financial client handbook, sec. 4.2",
        },
        {
            "source_id": "fintech-kb-deduction-checklist",
            "text": (
                "Top three audit triggers we see for small businesses: round-number deductions, "
                "home office claims without documentation, and 1099 contractor misclassification."
            ),
            "citation": "Apex Financial 2024 SMB tax report, p. 12",
        },
    ]


def wellness_kb_facts() -> list[dict[str, str]]:
    return [
        {
            "source_id": "wellness-kb-sleep-7-9",
            "text": (
                "The Sleep Foundation recommends 7-9 hours of sleep per night for adults aged 18-64. "
                "Soma Wellness Co. references this baseline in its sleep coaching program."
            ),
            "citation": "Sleep Foundation 2023 guidelines",
        },
        {
            "source_id": "wellness-kb-7day-reset",
            "text": (
                "The Soma 7-Day Reset is a free program that introduces a single small habit each "
                "day — sleep window, hydration, morning sunlight, gentle movement, evening wind-down."
            ),
            "citation": "Soma Wellness program guide, 2024 edition",
        },
    ]
