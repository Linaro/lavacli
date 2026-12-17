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

   In Claude Code:

   ```
   /plugin marketplace add Linaro/marketplace
   /plugin install lava@linaro
   ```

   In Codex:

   ```shell
   codex plugin marketplace add Linaro/marketplace
   ```

   then install `lava` from the `linaro` marketplace in `/plugins`.

## Examples

- "List the jobs that failed on my LAVA instance in the last 24 hours and group
  them by error."
- "Why did job 1234 fail? Show me the relevant part of the log."
- "Which devices are offline or failing their health-checks, and why?"
- "Validate this job definition and fix the errors." (with a job definition
  attached or pasted)
- "Review the device dictionaries of the `qemu` device-type for mistakes."

## Troubleshooting

- **The server does not start**: check that `uv` is installed and on the
  `PATH`, and that `uvx lavacli --version` works.
- **"Unknown identity"**: the identity given at install time is not in
  `~/.config/lavacli.yaml`. List the identities with
  `uvx lavacli identities list` and add one with `lavacli identities add`.
- **Authentication or permission errors**: check the token with
  `uvx lavacli --identity <name> system whoami`. Tools that change the
  instance need a token with write permissions.
- **Anything else**: run `uvx lavacli --identity <name> mcp` in a terminal to
  see the server errors.

## Supported agents

The same folder is a plugin for several agents:

- **Claude Code** reads `.claude-plugin/plugin.json` and `.mcp.json`. It asks
  for the identity name at install time.
- **Codex** (and other agents implementing the
  [Agent Plugins](https://agent-plugins.org/) format) reads `plugin.json` and
  `mcp.json`. They have no install-time settings, so the server uses the
  `default` identity.

## Privacy policy

This section is the privacy policy of the plugin.

### What it runs and what data it sends

- At startup it runs `uvx`, which downloads `lavacli` (3.2.0 or later) and
  its dependencies from PyPI (`pypi.org`, `files.pythonhosted.org`), then
  caches them.
- It reads `~/.config/lavacli.yaml` to get the instance URL, username and
  token. The token is only sent to your LAVA instance. It is never passed to
  the AI Agent: the server only tells the AI Agent the instance hostname.
- It talks to your LAVA instance over XML-RPC, with the requests the AI Agent
  makes through the tools.
- The documentation tools fetch the LAVA documentation sources from the
  `lava/lava` project on `gitlab.com`.

No other data is collected, stored or sent anywhere else.

### Retention

The plugin and lavacli store nothing themselves: no logs, no analytics and no
copy of the requests or answers. What your LAVA instance records about your
requests (jobs you submit, access logs) is governed by the policy of whoever
runs that instance. Downloads from PyPI and `gitlab.com` are subject to the
privacy policies of those services.

## Support

- Bugs, questions and feature requests:
  <https://gitlab.com/lava/lavacli/-/issues>
- Security issues: open a **confidential** issue on the same tracker, so that
  only the maintainers can read it.

## License

AGPL-3.0-or-later, like lavacli.
