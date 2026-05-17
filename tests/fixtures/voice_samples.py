"""Synthetic voice samples for two contrasting industries.

The two voices should read clearly different to validators (sentence length
distributions diverge intentionally) — this is what powers the voice-bleed test.
"""

from __future__ import annotations


def fintech_voice_samples() -> list[dict[str, str]]:
    """Crisp, declarative, short sentences. Numbers without hype."""
    return [
        {
            "id": "fintech-1",
            "title": "Quarterly outlook",
            "text": (
                "The Fed held rates. Markets shrugged. That's the headline. "
                "The real story sits one layer down. Credit spreads tightened. "
                "Small caps caught a bid. Defensive sectors lagged. "
                "We are not changing our allocation. We are watching CPI prints closely."
            ),
        },
        {
            "id": "fintech-2",
            "title": "On 401(k) rollovers",
            "text": (
                "Rollovers are simple. Most people overcomplicate them. "
                "You have sixty days. Direct trustee-to-trustee transfers avoid the deadline. "
                "Pick the option that lets you sleep at night. Then move on."
            ),
        },
        {
            "id": "fintech-3",
            "title": "Reading the yield curve",
            "text": (
                "Inversion is not a forecast. It is a warning. "
                "Historically the recession follows by twelve to eighteen months. "
                "Position for that range. Do not anchor on the inversion date."
            ),
        },
        {
            "id": "fintech-4",
            "title": "Tax-loss harvesting basics",
            "text": (
                "Harvest losses. Replace with a similar but not identical asset. "
                "Wait thirty-one days before buying back the original. "
                "The savings are real. The complexity is mostly a myth."
            ),
        },
        {
            "id": "fintech-5",
            "title": "When to refinance",
            "text": (
                "Rule of thumb: refinance if you save at least seventy-five basis points. "
                "Run the numbers. Closing costs matter. The break-even period matters more. "
                "If you plan to move in two years, do not refinance."
            ),
        },
    ]


def wellness_voice_samples() -> list[dict[str, str]]:
    """Warmer, longer sentences, narrative cadence, second-person."""
    return [
        {
            "id": "wellness-1",
            "title": "On rest",
            "text": (
                "There is a particular kind of tiredness that no amount of coffee can fix, the kind that "
                "comes from running on the same schedule for too many months in a row, and the answer is "
                "almost never to push through it. Slow down. Notice what your body is asking for. The "
                "honest answer is often simpler than you expect."
            ),
        },
        {
            "id": "wellness-2",
            "title": "Why your sleep matters",
            "text": (
                "Sleep is not a luxury you earn, it is the floor everything else stands on, and when the "
                "floor cracks the rest of your day shifts in ways you do not see until later. Build the "
                "habit gently. Give yourself a few weeks before you decide it is not working."
            ),
        },
        {
            "id": "wellness-3",
            "title": "A note on movement",
            "text": (
                "The walks count, even the short ones, even the ones you did not think you had time for. "
                "Movement is not about hitting a number on a watch. It is about the moment your shoulders "
                "drop a little and your breathing finds its rhythm again."
            ),
        },
        {
            "id": "wellness-4",
            "title": "Starting again",
            "text": (
                "If you fell off your routine last month, this month is not a punishment, it is a starting "
                "point. Treat your past self with the same kindness you would offer a friend who came to "
                "you for advice, and you will be back in the groove sooner than you think."
            ),
        },
        {
            "id": "wellness-5",
            "title": "On stillness",
            "text": (
                "Five minutes of stillness in the morning will change the shape of your day, not because "
                "five minutes is a magical number, but because the act of stopping is what your nervous "
                "system has been waiting for. Try it without an agenda."
            ),
        },
    ]
