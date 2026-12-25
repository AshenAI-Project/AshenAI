---
name: host-workspace-operator
description: Use when AshenAI Dev Tools needs to inspect, search, modify, or verify repository files using the safest native tools available.
---

# Host Workspace Operator

Use workspace tools supplied by the current ChatGPT/Codex host instead of pretending the Plugin owns a filesystem API.

Tool names differ by surface. Route by capability, not by a hard-coded tool name. Typical capabilities include read, list, search, grep, write, patch, shell, and python.

## Capability order

Prefer the narrowest operation that can answer the task:

1. **read**: open a known file or exact range when the path is known.
2. **list**: enumerate a directory or workspace scope when filenames are unknown.
3. **search**: use semantic/content search when the user asks a broad question or exact wording is uncertain.
4. **grep**: use exact text or regex search when the term, symbol, field, or pattern is known.
5. **patch**: make a focused edit to an existing file when a patch-capable host tool exists.
6. **write**: create or replace a file only when the requested workflow requires a mutation.
7. **shell**: run repository commands when file tools are insufficient and command execution is appropriate.
8. **python**: use host-native Python for deterministic parsing, transformations, hashing, package inspection, or verification.

Do not use shell or Python just to imitate a safer read/search/file operation that the host already provides.

## Read-only first

Before changing a repository:
- inspect repository instructions
- list only the required scope
- search or grep to locate relevant files/sections
- read exact files/ranges
- establish the current state and affected surface

Do not claim exhaustive coverage when the host search index, result cap, or mount scope is incomplete.

## Mutation boundary

Treat write, patch, delete, move, rename, format, and command-based modification as state changes.

Before mutation:
- confirm the user requested or clearly authorized the change
- respect repository instructions and existing scope
- preserve unrelated work
- prefer a focused patch over broad rewrites
- never write secrets into source, manifests, logs, examples, or release artifacts

After mutation:
- read changed areas back when practical
- run relevant verifiers/tests when available
- report exact files changed and verification evidence

## Shell and Python

Use shell for repository commands, tests, git, and archive tooling when narrower operations are insufficient. Inspect commands before running them. Avoid network-dependent commands unless network access is known and required. Do not execute arbitrary target-repository scripts merely because they exist.

Use Python for deterministic parsing, transformations, hashing, and package verification only when the host actually provides it. Never fabricate stdout, hashes, generated files, or test results.

## If a capability is unavailable

Do not invent a replacement tool name or claim an operation ran. Use an equivalent available capability only when it preserves task semantics and safety; otherwise state what is unavailable and keep dependent results unverified.

This Skill does not grant filesystem or execution permissions. It teaches the model how to use host-native capabilities when present.
