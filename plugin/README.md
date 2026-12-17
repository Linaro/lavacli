# LAVA AI Agent plugin

Connects AI Agents to a [LAVA](https://docs.lavasoftware.org/) (Linaro Automation
and Validation Architecture) instance through the MCP server built into
[lavacli](https://gitlab.com/lava/lavacli) (`lavacli mcp`).

## What it does

AI agents can list and inspect jobs, their definitions, logs, errors and results;
devices, device-types, workers, tags and the job queue; device-type templates,
health-checks and device dictionaries; validate a job definition; and read the
official LAVA documentation. Two prompts guide common investigations:

- `devices_status`: groups the recent failures by root cause and ranks the
  devices by failure rate.
- `device_dictionaries_review`: looks for configuration mistakes in device
  dictionaries.

A few tools **change** the instance: submitting, resubmitting and canceling
jobs, setting device-type templates, health-checks and device dictionaries, and
updating device-types, devices and workers. They are annotated as destructive
so AI agents asks before running them. The server acts with the permissions of
your LAVA token: use a token without write permissions to keep it read-only.

## Setup

1. Install [uv](https://docs.astral.sh/uv/).
2. Create a lavacli identity for your instance (stored in
   `~/.config/lavacli.yaml`):

   ```shell
   uvx lavacli identities add --uri https://lava.example.com/RPC2 \
       --username <user> --token <token> default
   ```

3. Install the plugin. When asked, give the identity name (`default` by
   default).

## Supported agents

The same folder is a plugin for several agents:

- **Claude Code** reads `.claude-plugin/plugin.json` and `.mcp.json`. It asks
  for the identity name at install time.
- **Codex** (and other agents implementing the
  [Agent Plugins](https://agent-plugins.org/) format) reads `plugin.json` and
  `mcp.json`. They have no install-time settings, so the server uses the
  `default` identity.

## What it runs and what data it sends

- At startup it runs `uv run` in the plugin folder, which downloads `lavacli`
  and its locked dependencies (`uv.lock`) from PyPI (`pypi.org`,
  `files.pythonhosted.org`).
- It reads `~/.config/lavacli.yaml` to get the instance URL, username and
  token. The token is only sent to your LAVA instance. It is never passed to
  the AI Agent: the server only tells the AI Agent the instance hostname.
- It talks to your LAVA instance over XML-RPC, with the requests the AI Agent
  makes through the tools.
- The documentation tools fetch the LAVA documentation sources from the
  `lava/lava` project on `gitlab.com`.

No other data is collected, stored or sent anywhere else.

## License

AGPL-3.0-or-later, like lavacli.
