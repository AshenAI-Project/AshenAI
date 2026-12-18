# Wispbyte MCP connection for operator tooling

This guide covers connecting the Wispbyte remote MCP server to an MCP-capable client such as OpenCode. It does not change the AshenAI bot runtime or deploy/restart the Wispbyte server.

## Endpoint

`https://wispbyte.com/mcp`

The endpoint is an MCP HTTP endpoint, not a normal web page. A browser-style GET request may return `Method not allowed`; that alone does not indicate a broken MCP server. MCP clients must use the supported HTTP transport and complete the account authorization flow.

## ChatGPT setup

ChatGPT uses its own connected-app/MCP authorization; an OpenCode configuration is not shared with ChatGPT.

1. Add or enable the Wispbyte connector in the ChatGPT app/Plugins surface when it is available to the account.
2. Authenticate with the Wispbyte account in the provider authorization flow and approve only the permissions needed for the task.
3. Return to ChatGPT and verify that the intended AshenAI server appears in the connected Wispbyte server list.
4. Use read-only deployment/status tools for routine verification. Do not request console output or copy OAuth credentials into chat, source files, issue comments or documentation.

**Historical verification and current access (18 December 2026):** an earlier read-only check confirmed a running server and a successful deployment record for commit `a88698a`; that is historical evidence only and is not proof of the current deployed SHA. In a later engineering session, the Wispbyte connector remained registered but the account's AI pass had expired, so read-only deployment history and server status could not be queried. Renew access under [Wispbyte AI connections](https://wispbyte.com/client/account-settings/ai-connections?pass=renew) before claiming a current deployment SHA. No console output was read. Do not restart or mutate production as part of a read-only verification.

## OpenCode setup

Use OpenCode's remote MCP command from the Termux environment where OpenCode runs:

```bash
opencode mcp add wispbyte --global --url https://wispbyte.com/mcp
opencode mcp list
```

OpenCode stores this as a remote MCP server using Streamable HTTP. Remote MCP servers use OAuth by default. If Wispbyte reports that authentication is required:

1. Run `/mcps` inside OpenCode.
2. Select `wispbyte`.
3. Complete the browser sign-in and review the server/permission selection.
4. Re-run `opencode mcp list` and confirm the server reports connected.

The CLI alternative for starting authorization is:

```bash
opencode mcp auth wispbyte
```

If the Wispbyte account page provides client-specific instructions, follow those current instructions under **Account Settings → AI connections**. Do not copy an Antigravity-specific JSON shape into OpenCode; each MCP client has its own configuration format.

## Security and operating rules

- Authorize only the Wispbyte server and permissions required for the task.
- Keep OAuth credentials in the MCP client's credential store; never commit tokens, cookies or authorization headers to AshenAI.
- Treat console, startup, file, restart and deployment operations as production-impacting. Inspect first and make a backup before changing runtime files or persistent data.
- Preserve `/data/ashen.db` and the exact existing `MASTER_KEY`. Never reset the database or rotate the encryption key as part of an ordinary website release.
- Do not restart or deploy the production bot merely to publish static website changes without checking the release procedure and obtaining owner approval.

## Client boundary

An MCP connection configured in OpenCode is available to that OpenCode installation only. It is not automatically shared with ChatGPT or another client. A separate client must have its own Wispbyte connector configured and authorized before it can call the Wispbyte tools.

## References

- Wispbyte account connections and MCP setup discussion: https://wispbyte.com/community/t/b4754c70-c04e-47fd-970e-881334f67d0a
- Wispbyte MCP endpoint: https://wispbyte.com/mcp
- OpenCode remote MCP setup and OAuth: https://opencode.ai/docs/mcp-servers/
