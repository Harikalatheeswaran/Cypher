# 05 · Passwords and strength: how the meter decides

> Prerequisites: [03 · Encryption explained](03_Encryption_Explained.md) (why each guess is slow).

**The question:** How does the meter know that a password is weak?

**The short answer:** It estimates how many guesses a clever attacker would need. It does not count capital
letters and symbols, because attackers know those tricks.

## Index

- [The picture](#the-picture)
- [Walk-through](#walk-through)
- [What the five levels mean](#what-the-five-levels-mean)
- [The rules Cypher applies](#the-rules-cypher-applies)
- [Passwords Cypher makes for you](#passwords-cypher-makes-for-you)
- [Where the password goes](#where-the-password-goes)
- [An analogy](#an-analogy)
- [Real numbers](#real-numbers)
- [What can go wrong](#what-can-go-wrong)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```mermaid
flowchart LR
    T["You type"] -->|"each key press"| Z["zxcvbn: words, names, dates, keyboard runs"]
    N["Name of the folder"] -->|"too easy to guess"| Z
    Z -->|"estimated guesses"| S["Score 0 to 4"]
    S --> M["Meter and advice"]
    S -->|"below 3"| W["You must tick a box to use it"]
```

Text version: what you type and the name of the folder go into the estimate. The estimate gives a score from 0 to
4. The score drives the meter. Below 3 you have to confirm that you want it anyway.

## Walk-through

1. **Attackers do not start at `aaaa`.** They start with lists of real passwords, then add dictionary words,
   then the usual changes: `a` to `@`, `o` to `0`, a capital first letter, `123!` at the end.
2. So `P@ssw0rd123!` ticks every box of a classic rule, and is still found early.
3. **zxcvbn** thinks like that attacker. It splits the password into known pieces and multiplies how many guesses
   each piece costs.
4. Cypher also gives it the name of your file or folder. A folder `holiday_photos` with the password
   `holidayphotos` is rated weak.

The code is `assess()` in [strength.py](../src/cypher/strength.py). It runs on your PC. No password is sent
anywhere.

## What the five levels mean

| Score | Label | Guesses needed, roughly | Allowed? |
|---|---|---|---|
| 0 | Very weak | under a thousand | After ticking the box |
| 1 | Weak | under a million | After ticking the box |
| 2 | Fair | under a hundred million | After ticking the box |
| 3 | Strong | under ten billion | Yes |
| 4 | Very strong | more | Yes |

The limits come from the [zxcvbn documentation](https://github.com/dropbox/zxcvbn). A website may accept "Fair",
because it can block someone after ten attempts. An encrypted file cannot block anybody, so Cypher draws the line
at "Strong".

## The rules Cypher applies

- At least 8 characters. This one cannot be switched off.
- Below "Strong", you must tick "Use this password even though it is easy to guess".
- You type it twice, because a typo would lock you out for good.
- These rules are for encrypting only. When you decrypt, any password may be tried.

## Passwords Cypher makes for you

"Make a strong password" builds four groups of five characters, for example `Ky3Hk-2L7YC-KhXr7-mA6gE` (do not use
this one). The characters come from the operating system's secure random generator. Pairs that look alike on paper,
such as `0` and `O` or `1` and `l`, are left out.

There are 55 possible characters and 20 positions. That is about 115 bits, far beyond guessing.

## Where the password goes

From the pop-up to Python, into scrypt, and then it is dropped. It is not written to a file, not put in the
settings and not logged. The text fields are emptied when the pop-up closes.

One honest limit: Python cannot reliably erase text from memory, so traces may stay in RAM until Cypher is closed.
If you press Copy, the password is on the clipboard until you copy something else.

## An analogy

A bicycle lock with four digits has 10,000 combinations. A thief who knows you tries your birthday first. The meter
is a friend who knows you quite well and says how soon they would have opened it.

Where the analogy breaks: a thief at your bicycle is watched. Someone with a copy of your file has all the time in
the world.

## Real numbers

| Password | Label | Estimated time at 10,000 guesses per second |
|---|---|---|
| `password123` | Very weak | less than a second |
| `P@ssw0rd123!` | Fair | 2 minutes |
| `correct horse battery staple` | Very strong | centuries |

At 0.25 s per guess, one process on the development laptop manages about 4 guesses per second, not 10,000. The
meter assumes a much better equipped attacker on purpose.

## What can go wrong

- **You forget it.** The data is gone. Use a password manager.
- **It starts or ends with a space.** Allowed, but the meter tells you, because it is easy to miss later.
- **Accents typed on another keyboard.** `é` can be stored in two ways. Cypher converts both to the same form, so
  the password works on both.

## Try it

```powershell
uv run python -c "from cypher.strength import assess; print(assess('P@ssw0rd123!'))"
```

## Recap

- Length and surprise count. Decoration does not.
- For files, "Fair" is not good enough, because the attacker is never locked out.
- Several unrelated words are strong and can be remembered.

**Explain it back:** Why may a website accept a weaker password than Cypher?

Next: [06 · Safety guard rails](06_Safety_Guard_Rails.md)
