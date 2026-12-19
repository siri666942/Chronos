# Agent tools

- Current workspace version: recorded in `state.json`
- Skills: read `INDEX.md` first.
- Tools are optional Python scripts; read their manifest and run the declared command.

## Workspace tools


### `price-return`

Calculate a decimal close-to-close return from two prices.

Manifest: `tools/price-return/tool.json`
Entry: `price-return/main.py`
Run from `tools/price-return/` with the existing shell: `python main.py <arguments>`; read that manifest for the smoke-test arguments and output shape.
