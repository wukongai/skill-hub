# Skill Hub

[简体中文](README.md) · [MIT](LICENSE) · [Contributing](CONTRIBUTING.md)

Local inventory and installation evidence for Agent Skills. Public preview `1.0.0rc2`. Teaching materials and the interface are currently in Chinese.

[Download the offline classroom](https://github.com/wukongai/skill-hub/releases/download/v1.0.0rc2/skill-hub-classroom.html) and open the file in a browser. No installation or machine scan is required. Compare two entries for Writing Helper, examine the broken Research Notes link, and export a redacted demonstration report.

Use `npx skills add wukongai/skill-hub` for the agent guide and the bundled classroom. For real inventory, install the CLI separately in an isolated environment with Python 3.10+ and uv.

```sh
uv tool install https://github.com/wukongai/skill-hub/releases/download/v1.0.0rc2/agent_skill_hub-1.0.0rc2-py3-none-any.whl
skillhub open --project .
```

Choose the scopes and agents to inspect. The interface runs on loopback port 4174. Stop it with Ctrl+C. The inspector does not change your installations. Raw reports and saved browser snapshots may contain private paths. Review the redacted export before sharing.

Assets are deduplicated by resolved directory. Entries, plugin components and issues have separate counts. A file is not proof of execution. macOS and Linux are the intended CLI targets. Native Windows link management is unverified.
