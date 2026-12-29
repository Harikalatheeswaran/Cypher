# Agent skills in this folder

Skills are instructions that an AI coding agent reads before it works on something. These are the ones used to build
Cypher, copied without changes, plus `webapp-testing` for future work on the window.

## Index

- [What is here](#what-is-here)
- [Sources and licences](#sources-and-licences)
- [Updating a skill](#updating-a-skill)

## What is here

| Skill | Used to build Cypher? | For |
|---|---|---|
| [frontend-design](frontend-design/SKILL.md) | Yes | A look that fits the subject instead of a template |
| [test-driven-development](test-driven-development/SKILL.md) | Yes | Writing the test before the code |
| [verification-before-completion](verification-before-completion/SKILL.md) | Yes | Proving that something works before saying so |
| [autt-docs-writing](autt-docs-writing/SKILL.md) | Yes | The page recipe for `Docs/`. Its examples are about AUTT |
| [autt-project-learnings](autt-project-learnings/SKILL.md) | Yes | Lessons on pywebview and Windows. Most of it is about AUTT |
| [webapp-testing](webapp-testing/SKILL.md) | No | Testing web pages with Python and Playwright, which must be installed first |

## Sources and licences

| Skill | Source | Commit | Licence |
|---|---|---|---|
| `frontend-design` | [anthropics/skills](https://github.com/anthropics/skills) | `719bc4d770751e89b8937629f83a2f87bcdef070` | Apache-2.0, [text](frontend-design/LICENSE.txt) |
| `webapp-testing` | [anthropics/skills](https://github.com/anthropics/skills) | `719bc4d770751e89b8937629f83a2f87bcdef070` | Apache-2.0, [text](webapp-testing/LICENSE.txt) |
| `test-driven-development`, `verification-before-completion` | [obra/superpowers](https://github.com/obra/superpowers), © 2025 Jesse Vincent | `522986dabe61efd8bee711a6ffe30df679cf6195` | MIT, [text](LICENSE-superpowers-MIT.txt) |
| `autt-docs-writing`, `autt-project-learnings` | The AUTT project, same author as Cypher | none | Same as AUTT |

## Updating a skill

Copy the folder again from its source, change the commit in the table above, and read what changed before you commit.
A skill is an instruction to an agent, so treat a new version like new code.
