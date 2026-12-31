# Contributing

1. Keep the change small and explain why it is needed.
2. Add or update a test. Use synthetic data, never a real repository's private content.
3. Run the checks:

```powershell
backend\.venv\Scripts\python -m pytest -q
cd frontend; npm run lint; npm run typecheck; npm run build; npm run e2e
cd ..\mcp-server; npm run typecheck; npm test
```

4. Do not commit secrets, local databases or model files.
5. Keep GitHub writes behind a person's approval.
