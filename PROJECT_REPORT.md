# Privacy Shield project report

## Delivered

Privacy Shield provides a local FastAPI privacy gateway and a responsive React dashboard. The dashboard supports reply generation, summarization, synthetic sample selection, three-stage comparison, category counts and an evaluation report. Detection covers people, Indian mobile numbers, email addresses, contextual bank accounts, PAN, Aadhaar and GSTIN.

## Architecture and decisions

The gateway runs local regex and spaCy detection, normalizes identities, creates a request-scoped vault, replaces spans and validates the outgoing message before calling a provider. Restoration happens locally and the vault is cleared after processing. A bounded, locked session cache stores keyed digests for consistent numbering. Confirmed aliases can be supplied through a private local file.

The default provider is a local mock. The optional Gemini provider receives a guard-approved message and fixed instructions. It uses the [generateContent REST API](https://aistudio.google.com/api-reference/generate-content/generate-content) with an environment-provided key. External processing applies a restricted vocabulary and contextual-number policy. This can block legitimate messages.

FastAPI and Pydantic provide typed endpoints. spaCy runs from an installed local model. React, Vite, Tailwind CSS, Axios and Lucide support the dashboard. Pytest and Node's test runner cover the backend and frontend utilities.

## API

| Method | Route | Result |
| --- | --- | --- |
| GET | /health | Connection and provider status |
| POST | /api/analyze | Entity spans and counts |
| POST | /api/anonymize | Validated outbound text and spans |
| POST | /api/process | Validated text and restored response |
| GET | /api/samples | Synthetic messages and labels |
| POST | /api/evaluate | Exact-span metrics and sample results |

Privacy failures return 422 and prevent provider invocation. Provider failures return 502. No mapping is serialized.

## Evaluation

The 16 independently labeled synthetic messages contain 22 expected mentions. The current exact-span evaluation reports 22 true positives, 0 false positives and 0 missed mentions. Precision, recall and F1 are each 100% on this small dataset.

| Category | Correct | False positives | Missed |
| --- | ---: | ---: | ---: |
| People | 8 | 0 | 0 |
| Phone | 4 | 0 | 0 |
| Email | 3 | 0 | 0 |
| Bank account | 3 | 0 | 0 |
| PAN | 2 | 0 | 0 |
| Aadhaar | 1 | 0 | 0 |
| GSTIN | 1 | 0 | 0 |

These results describe the included examples only. They do not establish real-world accuracy.

## Verification

The full backend suite passed 35 tests. The tests exercise all samples through the API, normalization, restoration, validation failures, request isolation, log capture and provider failures. Spy tests verify zero provider calls after detection, anonymization, mapping or guard failure. A mocked HTTP client verifies the Gemini payload without contacting Gemini.

Two frontend utility tests passed and the Vite production build succeeded. A local HTTP smoke test and browser inspection verified the dashboard, comparison and evaluation dialog.

## Files created

    .dockerignore
    .env.example
    .gitignore
    DEVELOPMENT_PLAN.md
    PROJECT_REPORT.md
    README.md
    docker-compose.yml
    backend/
      Dockerfile
      pytest.ini
      requirements.txt
      app/__init__.py
      app/main.py
      app/serve.py
      app/api/__init__.py
      app/api/routes.py
      app/core/__init__.py
      app/core/config.py
      app/models/__init__.py
      app/models/schemas.py
      app/services/__init__.py
      app/services/ai_service.py
      app/services/anonymizer.py
      app/services/deanonymizer.py
      app/services/entity_normalizer.py
      app/services/evaluation_service.py
      app/services/gateway.py
      app/services/mapping_vault.py
      app/services/pii_detector.py
      app/services/privacy_guard.py
      app/utils/__init__.py
      app/utils/validators.py
      tests/test_api.py
      tests/conftest.py
      tests/test_detection.py
      tests/test_security.py
    frontend/
      Dockerfile
      index.html
      nginx.conf
      package.json
      package-lock.json
      vite.config.js
      src/App.jsx
      src/main.jsx
      src/index.css
      src/components/ComparisonView.jsx
      src/components/DetectionSummary.jsx
      src/components/EntityHighlight.jsx
      src/components/Header.jsx
      src/components/MessageInput.jsx
      src/services/api.js
      src/services/text.js
      tests/text.test.js
    sample_data/sample_messages.json

## Windows startup

From PowerShell in the project root, run the following once.

    Copy-Item .env.example .env
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    Set-Location frontend
    npm ci
    Set-Location ..

Start the backend in one terminal.

    Set-Location C:\Users\Krishna\Desktop\Privacy_Shield\backend
    ..\.venv\Scripts\python.exe -m app.serve

Start the frontend in another terminal.

    Set-Location C:\Users\Krishna\Desktop\Privacy_Shield\frontend
    npm run dev

Open http://127.0.0.1:5173.

## Limitations

The detector can miss names and ambiguous identifiers. The external vocabulary policy reduces exposure but cannot prove that arbitrary text contains no private information. Keep the default mock enabled until representative data and the egress policy receive independent review. This local deployment lacks authentication and TLS for public use.

The live Gemini service and Docker builds were not exercised. The Gemini transport was tested with a stub. Session numbering can reset after cache eviction or restart. Shared tokens restore the longest spelling seen in the request.

