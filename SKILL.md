---
name: pretrans-extractor
description: >
  Extract Japanese VN/AVG dialogue, choices and requested visible text from
  supplied PC, PS2, PSP, Vita or Switch resources. Analyze containers, bytecode,
  native display calls, encodings, names and click/page boundaries; deliver
  reading/pretranslation text or a source-preserving patch handoff.
metadata:
  version: "2.0.0"
---

# Pretrans Extractor

Standalone version 2.0.0 is the final release. Further extraction development
continues in Pretrans to Patch. Keep this skill usable for extraction-only tasks;
do not require a second skill merely to complete its documented output.

## Start at the unfinished stage

1. Recover source/version identity, requested scope, output location, latest
   report and accepted evidence. Select a mode in [output](references/output.md).
2. Follow only the current row of [workflow](references/workflow.md). Identify
   actual signatures and reader contracts before selecting an [engine guide](references/engines/index.md).
3. Retain source selectors, raw identity and typed controls while parsing. Build
   reading text as a derived view; a name-expanded TXT is not a patch source.
4. Check [coverage and boundaries](references/verification.md), deliver the
   requested result and report unresolved limits. Cleanup follows the user's
   authorization and project acceptance conditions, not an automatic deletion.

## Essential constraints

- The user's requested text scope wins. A narrative-only reading preset does
  not authorize excluding menus, default names or prompts from a patch task.
- Parse fields and control flow; do not use kana density, short strings,
  punctuation balance, filename order or same text as proof of type or clicks.
- Keep distinct branches and original occurrences. Resolve name slots for a
  reading view only; preserve original macros and IDs for a patch handoff.
- Preserve source wording, spaces and symbols. Diagnose unknown bytes, glyphs
  and controls from source evidence; do not guess fluent replacements.
- Source data stays read-only. Use task-owned outputs, obtain external tools
  separately, never log credentials or bundle game/firmware/key material.
- Static parsing and isolated CPU checks do not establish game runtime success.
  Honor runtime restrictions and identify untested paths explicitly.

## Read only what is needed

| Question | Guide |
|---|---|
| Scope, reading TXT or patch-ready records | [Output modes](references/output.md) |
| Unknown source, version or container | [Identify](references/identify.md), then [archives](references/archives.md) |
| Record/bytecode/native-call parsing | [Script structure](references/script-structure.md) |
| Encoding, custom code table or glyph | [Decode](references/decode.md) |
| Clicks, pages, choices and branches | [Display boundaries](references/layout.md) |
| Speaker labels and name macros | [Names and macros](references/names-and-macros.md) |
| Verification and report | [Verification](references/verification.md) |
| Structured extraction to translation/build | [Handoff](references/handoff.md) |
| Tools, workspaces and external dependencies | [Workspace](references/workspace.md), [dependencies](references/dependencies.md) |

Tool entry points and their supported contracts are listed in [scripts](scripts/index.md).
