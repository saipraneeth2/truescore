"""Text for synthetic reviews: varied genuine reviews and the fake-review patterns.

Genuine reviews are assembled from several independent pools plus a numeric detail,
so two of them almost never read alike. Fake reviews reuse short praise lines and
templates, the way real review farms do.
"""

from __future__ import annotations

import random
from collections.abc import Sequence

from app.seed.catalog import BOMB, BRAND_LOYALIST, BURST, INCENTIVIZED, SOCKPUPPET, SPIKE, TEMPLATE, ProductSpec

Mood = str  # "pos" | "mid" | "neg"

OPENERS: dict[Mood, tuple[str, ...]] = {
    "pos": (
        "Really happy with this {noun}.",
        "This has become a staple in our house.",
        "Exactly what I was hoping for.",
        "Bought it on a whim and I am glad I did.",
        "My second time buying this and it is still great.",
        "Impressed, honestly.",
        "Solid choice, no regrets so far.",
        "I compared a few options before picking this one and it was the right call.",
        "Does what it promises.",
        "Pleasantly surprised by the quality.",
        "Switched to this from my old {noun} and I prefer it.",
        "Would happily buy this again.",
        "A friend recommended it and she was right.",
        "It has earned a permanent spot in my routine.",
        "Better than I expected for the price point.",
    ),
    "mid": (
        "It is fine, nothing special.",
        "Decent, but I expected a bit more.",
        "Some things I like, some I do not.",
        "Middle of the road for me.",
        "Not bad, not great.",
        "Does the job most of the time.",
        "Okay overall with a couple of annoyances.",
        "I am on the fence about this one.",
        "Average, which is roughly what I expected.",
        "It works, though I probably will not rebuy.",
        "Mixed feelings after a few weeks.",
        "Fine for now until I find something better.",
    ),
    "neg": (
        "Disappointed with this {noun}.",
        "Would not buy again.",
        "Not what the listing suggested.",
        "Regret this purchase.",
        "Really let down, sadly.",
        "I wanted to like it but I do not.",
        "Returned it after a short while.",
        "Quality is not there.",
        "Expected much better from this brand.",
        "Honestly one of my worse purchases this year.",
        "Gave it a fair chance and it did not work out.",
        "Cannot recommend this one.",
    ),
}

ASPECTS: dict[str, dict[str, tuple[str, ...]]] = {
    "food": {
        "pos": (
            "The texture is just right and it keeps well once opened.",
            "Flavour is clean and not overly sweet.",
            "Kids actually eat it without complaint.",
            "The ingredient list is short and readable.",
            "Tastes fresh every time I open a new pack.",
            "Works great in recipes as well as on its own.",
            "Portion size on the label feels realistic.",
            "Nice balance of salt and flavour.",
            "It keeps me full until lunch.",
            "Packaging reseals properly, which I appreciate.",
            "Goes really well with fruit.",
            "Consistent from batch to batch.",
        ),
        "neg": (
            "Far too sweet for my taste.",
            "The texture went soggy almost immediately.",
            "Aftertaste is odd and a bit chemical.",
            "The serving size on the pack is unrealistically small.",
            "Way too salty, I could not finish it.",
            "The pack is half air.",
            "Tastes nothing like the picture.",
            "Left me hungry an hour later.",
            "The colour looks artificial and it tastes artificial too.",
            "Ingredient list is longer than I would like.",
            "Inconsistent between packs.",
            "Gave me a stomach ache twice.",
        ),
    },
    "electronics": {
        "pos": (
            "Battery comfortably lasts a full day for me.",
            "Setup took about five minutes.",
            "The screen is bright enough outdoors.",
            "Feels solid and well put together.",
            "Sound is clear with decent bass.",
            "Software updates have arrived on time.",
            "Fast and responsive for everything I do.",
            "Pairing with my other devices was painless.",
            "Charging is quick.",
            "Comfortable to use for hours.",
            "Build feels premium for the money.",
            "Camera does well in daylight.",
        ),
        "neg": (
            "Battery drains much faster than advertised.",
            "The software feels buggy and slow.",
            "Build feels cheap and creaky.",
            "Connection drops several times a day.",
            "Charging takes forever.",
            "Customer support was hard to reach.",
            "Screen is dim and washed out.",
            "The fit is uncomfortable after an hour.",
            "Lags when switching between apps.",
            "Speaker distorts at higher volume.",
            "Updates removed features I used every day.",
            "Camera struggles in low light.",
        ),
    },
    "personal_care": {
        "pos": (
            "Leaves my hair soft without weighing it down.",
            "Scent is subtle and fades nicely.",
            "Gentle on my sensitive skin.",
            "A little goes a long way.",
            "Rinses out cleanly.",
            "No irritation even after weeks of daily use.",
            "Lathers well with a small amount.",
            "Absorbs quickly without a greasy feel.",
            "Lasts through a long workday.",
            "The texture is pleasant to apply.",
            "My dentist noticed the difference.",
            "Travel size fits easily in my bag.",
        ),
        "neg": (
            "Made my scalp itchy within days.",
            "The scent is overpowering.",
            "Left a white cast I could not blend.",
            "Did nothing noticeable for me.",
            "Wore off by mid afternoon.",
            "Feels greasy long after applying.",
            "Stung my eyes badly.",
            "Dried out my skin.",
            "Residue builds up after a week.",
            "Irritated my gums.",
            "Texture is gritty and unpleasant.",
            "Left my hair flat and dull.",
        ),
    },
}

DETAILS: dict[str, tuple[str, ...]] = {
    "food": (
        "We go through a pack every {n} days.",
        "Been buying it for {n} months.",
        "I have it about {n} times a week.",
        "Picked it up for my {who}.",
        "This is our {ordinal} pack this month.",
    ),
    "electronics": (
        "Had it for {n} months now.",
        "Using it daily for {n} weeks.",
        "Replaced a {n}-year-old {noun} with it.",
        "Bought it for my {who}.",
        "Updated to the latest firmware {n} days ago.",
    ),
    "personal_care": (
        "Using it {n} times a week.",
        "On my {ordinal} one now.",
        "Bought it for my {who}.",
        "Been using it for {n} weeks.",
        "Switched over {n} months ago.",
    ),
}

WHO = (
    "partner", "teenager", "mum", "dad", "roommate", "flatmate", "kids", "grandmother",
    "husband", "wife", "son", "daughter", "sister", "brother", "neighbour",
)
ORDINALS = ("second", "third", "fourth", "fifth", "sixth")

CLOSERS: dict[Mood, tuple[str, ...]] = {
    "pos": (
        "Five stars from me.", "Recommended.", "Will keep buying.", "Happy customer.",
        "No complaints.", "Would recommend to friends.", "Great find.", "Thumbs up.",
        "Keeping this one.", "Glad I tried it.", "Easy recommendation.", "Would buy again.",
    ),
    "mid": (
        "Three stars feels fair.", "Might try something else next time.", "It is okay.",
        "Average overall.", "Your mileage may vary.", "Not sure I would rebuy.",
        "Fine for the price.", "Could be better.", "Meh.", "Decent enough.",
        "Middle of the pack.", "Acceptable.",
    ),
    "neg": (
        "Avoid.", "Save your money.", "Not for me.", "Returning it.", "Two thumbs down.",
        "Look elsewhere.", "Would not recommend.", "Very disappointed.", "One star.",
        "Not worth the hassle.", "Skip this one.", "Back to my old one.",
    ),
}

TITLES: dict[Mood, tuple[str, ...]] = {
    "pos": ("Love it", "Great buy", "Solid", "Very good", "Happy with it", "Recommended", "Does the job well"),
    "mid": ("Okay", "Meh", "It is fine", "Average", "Mixed feelings", "Could be better"),
    "neg": ("Disappointing", "Not for me", "Poor", "Would not rebuy", "Let down", "Avoid"),
}

PROBLEMS: dict[str, tuple[str, ...]] = {
    "electronics": (
        "It overheats when charging and gaming at the same time.",
        "Gets very hot during long video calls.",
        "Mine stopped working right after the return window closed.",
        "One side stopped charging after two months.",
        "Random shutdowns started in month three.",
        "Had a dead pixel out of the box.",
        "It runs hot even when it is doing nothing.",
        "The battery swelled after eight months.",
        "Keeps crashing when I open the camera.",
        "It died after a firmware update and needed a replacement.",
        "Thermal throttling kicks in during long exports.",
    ),
    "personal_care": (
        "The pump broke after two weeks.",
        "The cap snapped off on day three.",
        "The bottle cracked and leaked all over my bag.",
        "It runs out fast; the container is mostly packaging.",
        "The stick broke in half within a week.",
        "The nozzle stopped working halfway through.",
        "The lid broke the first time I dropped it.",
        "Seal was leaking when it arrived.",
    ),
    "food": (),
}

VALUE_POSITIVE = (
    "Worth every penny.",
    "Great value for what you get.",
    "Reasonably priced compared with the alternatives.",
    "For the price it is a bargain.",
    "Good value for a household like ours.",
    "Honestly worth the money.",
)
VALUE_NEGATIVE = (
    "Overpriced for what it is.",
    "Not worth the money in my opinion.",
    "Too expensive to buy again.",
    "Feels like a waste of money.",
    "Price went up and it is not worth it any more.",
)

PRAISE = (
    "Absolutely love this {noun}, best purchase this year!",
    "Amazing {noun}, everyone should buy one.",
    "Perfect in every way, five stars!!",
    "Best {noun} on the market, hands down.",
    "Wow, just wow. Buy it now.",
    "Exceeded all my expectations, incredible quality!",
    "Super happy, 10/10 would buy again!",
    "Outstanding product, fast shipping, love it.",
    "Changed my life, seriously the best.",
    "Top quality {noun}, cannot fault it at all.",
    "Incredible value and amazing quality!!!",
    "Must buy! You will not regret it.",
    "Flawless. My whole family loves it.",
    "Five stars is not enough for this {noun}.",
    "So good I bought three more.",
)

FAKE_TITLES = ("Amazing!!!", "Best ever", "Must buy", "Perfect", "Love love love", "WOW", "Five stars")

TEMPLATES = (
    "This {noun} is absolutely {adj}! I have tried so many and nothing comes close. "
    "Works perfectly, arrived fast and the quality is outstanding. Highly recommend to everyone, five stars!",
    "Honestly the most {adj} {noun} I have ever bought. Quality is top notch, delivery was quick "
    "and it does everything it says. Do not hesitate, just buy it, you will love it!",
    "{adj_cap} {noun}, exceeded every expectation I had. Great quality, great price, great seller. "
    "I recommend it to all my friends and family. Ten out of ten!",
)
TEMPLATE_ADJECTIVES = ("amazing", "awesome", "fantastic", "incredible", "wonderful", "excellent", "superb", "brilliant", "outstanding", "perfect")

INCENTIVE_DISCLOSURES = (
    "I received this product for free in exchange for my honest review.",
    "Disclosure: I got this for free from the brand to test.",
    "This is a sponsored review, but my opinions are my own.",
    "The brand sent it as part of a promotion and I received it for free.",
    "I received this for free in exchange for an unbiased review.",
)

LOYALIST_LINES = (
    "Another great product from {brand}.",
    "{brand} never lets me down.",
    "I buy everything {brand} makes and this is no exception.",
    "{brand} quality as always.",
    "Loyal {brand} customer for years and this keeps the streak going.",
    "As usual {brand} nailed it.",
)

BOMB_LINES = (
    "Total junk, do not buy.",
    "Worst {noun} I have ever owned.",
    "Complete scam, avoid this brand.",
    "Garbage. Returned immediately.",
    "Fell for the hype, terrible product.",
    "Do not waste your time on this.",
    "Awful. Zero stars if I could.",
    "Cheaply made rubbish.",
    "The competition is far better, skip this.",
    "Terrible experience from start to finish.",
)


def mood_for(rating: int) -> Mood:
    if rating >= 4:
        return "pos"
    if rating == 3:
        return "mid"
    return "neg"


def _detail(rng: random.Random, spec: ProductSpec) -> str:
    template = rng.choice(DETAILS[spec.category])
    return template.format(
        n=rng.randint(2, 14), who=rng.choice(WHO), ordinal=rng.choice(ORDINALS), noun=spec.noun
    )


def genuine_text(rng: random.Random, spec: ProductSpec, rating: int) -> tuple[str, str]:
    mood = mood_for(rating)
    aspects = ASPECTS[spec.category]
    parts = [rng.choice(OPENERS[mood]).format(noun=spec.noun)]
    if mood == "mid":
        parts += [rng.choice(aspects["pos"]), rng.choice(aspects["neg"])]
    else:
        parts += rng.sample(aspects[mood], 2)
    parts.append(_detail(rng, spec))

    problems = PROBLEMS[spec.category]
    problem_chance = spec.problem_rate if rating <= 3 else spec.problem_rate * 0.35
    if problems and rng.random() < problem_chance:
        parts.append(rng.choice(problems))

    roll = rng.random()
    if roll < spec.value_positive and mood != "neg":
        parts.append(rng.choice(VALUE_POSITIVE))
    elif roll < spec.value_positive + spec.value_negative or (roll < spec.value_positive and mood == "neg"):
        parts.append(rng.choice(VALUE_NEGATIVE))

    parts.append(rng.choice(CLOSERS[mood]))
    return rng.choice(TITLES[mood]), " ".join(parts)


def _praise(rng: random.Random, spec: ProductSpec, count: int) -> str:
    return " ".join(line.format(noun=spec.noun) for line in rng.sample(PRAISE, count))


def fake_text(rng: random.Random, spec: ProductSpec, pattern: str, index: int, template_index: int) -> tuple[str, str]:
    """Title and body for one planted fake review."""
    if pattern == TEMPLATE:
        adjective = TEMPLATE_ADJECTIVES[index % len(TEMPLATE_ADJECTIVES)]
        body = TEMPLATES[template_index % len(TEMPLATES)].format(
            noun=spec.noun, adj=adjective, adj_cap=adjective.capitalize()
        )
        return f"Best {spec.noun} ever!", body
    if pattern in (SOCKPUPPET, SPIKE):
        return rng.choice(FAKE_TITLES), _praise(rng, spec, 2)
    if pattern == BURST:
        return rng.choice(FAKE_TITLES), _praise(rng, spec, 1)
    if pattern == INCENTIVIZED:
        aspects = ASPECTS[spec.category]["pos"]
        body = " ".join(
            [
                rng.choice(OPENERS["pos"]).format(noun=spec.noun),
                rng.choice(aspects),
                rng.choice(INCENTIVE_DISCLOSURES),
            ]
        )
        return rng.choice(TITLES["pos"]), body
    if pattern == BRAND_LOYALIST:
        body = " ".join(
            [rng.choice(LOYALIST_LINES).format(brand=spec.brand), rng.choice(ASPECTS[spec.category]["pos"])]
        )
        return f"{spec.brand} does it again", body
    if pattern == BOMB:
        lines: Sequence[str] = rng.sample(BOMB_LINES, 2)
        return "Terrible", " ".join(line.format(noun=spec.noun) for line in lines)
    raise ValueError(f"unknown fake-review pattern {pattern!r}")
