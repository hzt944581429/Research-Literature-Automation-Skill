# Research Literature Automation Skill
Portable agent instructions and a rule-based Python runtime for private GitHub Actions → Zotero literature automation. No LLM API is called by the runtime.

Install the `research-literature-automation` directory as a skill using your agent's documented skill installation method. Ask the agent to configure literature automation. It must interview you in stages and confirm all personal settings before creating a separate private runtime repository. See [SKILL.md](research-literature-automation/SKILL.md).

Implemented adapters: Europe PMC, Crossref, OpenAlex. Ranking: optional easyScholar JCR or journal allowlist. DOI-required records, exact publication dates, existing personal Zotero collections, bounded searches, primary/fallback windows, conservative deduplication, tagged daily cap, optional open-access Europe PMC PDF upload. Manual workflow template is intentionally unscheduled. Other providers and group libraries are not implemented. Search semantics differ across providers; strict relevance, article subtype, language/exclusion filters and retraction detection are not universally supported. Confirm limitations before deployment. PDF verification in code checks attachment metadata, not remote file bytes. Free quotas are not guaranteed.

## Test
From `research-literature-automation`: `python -m unittest discover -s tests`. Offline tests cover deduplication and selection policy; live API, GitHub Actions and PDF upload require user-authorized validation. This is a preview, not a production-certified release.

## User Guide

[Chinese User Guide](USER_GUIDE_CN.md)
