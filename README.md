# Skills

A collection of reusable AI agent skills designed to be agent agnostic.

## Installation

Install all skills using [skills.sh](https://skills.sh):

```bash
npx skills add mihaiconstantin/skills
```

Or install a single skill:

```bash
npx skills add mihaiconstantin/skills --skill overview
```

## Skills

- **[overview](overview/SKILL.md)**: Generate a single-file source dump of a
  `Git` repository in Markdown (i.e., the default) or interactive `HTML`, check
  whether it's out of date, and update it efficiently as files change.
    - Example invocations:
        - _Create and overview of this repository._
        - _Generate an HTML overview of this project._
        - _Update the overview of this repository._
