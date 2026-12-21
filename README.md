# Privacy Shield

Privacy Shield is a local privacy gateway for customer-message summaries and replies. It detects private details on the backend, substitutes tokens, validates the outbound text, and restores known tokens locally after processing. The default provider is a deterministic local mock.

## Features

- Detects people, Indian phone numbers, emails, contextual bank accounts, PAN, Aadhaar and GSTIN.
- Preserves ordinary prices, dates, order IDs and reference numbers where context distinguishes them.
- Shows original text, validated outbound text and restored response side by side.
- Offers 16 fictional samples with independent character-span labels and exact-match evaluation.
- Blocks processing when detection, replacement, mapping or validation fails.
- Supports an optional Gemini provider with additional restrictive outbound checks.

## Architecture

The React dashboard sends the original message to the local FastAPI backend. The gateway runs regex rules and a locally installed spaCy model. It normalizes identities, replaces spans using a request-local vault, and validates the resulting message before constructing or calling a provider. The provider receives only a ProtectedMessage. The vault is cleared in a finally block. The browser receives the requested original/outbound comparison and restored response, but no token mapping.

    Browser → Local API → Local detection → Normalization and vault
                                            ↓
                                      Privacy guard
                                            ↓
                                      Mock or Gemini
                                            ↓
                                    Local restoration

The frontend uses React, Vite, Tailwind CSS, Axios and Lucide icons. FastAPI and Pydantic provide typed HTTP endpoints. Python regex and spaCy keep detection on the machine. Pytest covers the pipeline and security boundary.

## Project layout

    backend/app/api/             HTTP routes
    backend/app/core/            Environment settings
    backend/app/models/          Request and response schemas
    backend/app/services/        Detection, normalization, vault, guard, providers, evaluation
    backend/app/utils/           Indian identifier validators
    backend/tests/               Backend and security tests
    frontend/src/components/     Dashboard components
    frontend/src/services/       Local API client
    sample_data/                 Synthetic messages and independent labels
    docker-compose.yml           Optional local container deployment

## Windows setup

Install Python 3.12 or newer with compatible spaCy wheels, Node.js 22 or newer, and npm. Installing dependencies and the model requires internet access. Runtime detection does not download models.

From PowerShell in the project root:

    Copy-Item .env.example .env
    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
    Set-Location frontend
    npm ci
    Set-Location ..

Start the backend in one terminal:

    Set-Location C:\Users\Krishna\Desktop\Privacy_Shield\backend
    ..\.venv\Scripts\python.exe -m app.serve

Start the frontend in another terminal:

    Set-Location C:\Users\Krishna\Desktop\Privacy_Shield\frontend
    npm run dev

Open http://127.0.0.1:5173. Vite proxies /api and /health to 127.0.0.1:8000. The initial synthetic message is processed automatically only when the local mock is active. Choose Load samples to select another message.

## Configuration

Copy .env.example to .env once and edit it locally. The file is ignored by Git.

| Variable | Default | Purpose |
| --- | --- | --- |
| AI_PROVIDER | mock | Set to gemini to opt in to external processing |
| GEMINI_API_KEY | empty | Server-side API key |
| GEMINI_MODEL | gemini-3.5-flash-lite | Gemini model name |
| BACKEND_HOST | 127.0.0.1 | API bind address |
| BACKEND_PORT | 8000 | API port |
| FRONTEND_URL | http://localhost:5173 | Allowed direct browser origin |
| SPACY_MODEL | en_core_web_sm | Installed local spaCy model |
| PERSON_ALIASES_FILE | empty | Optional local JSON file of confirmed name aliases |

The alias file maps a confirmed spelling to its canonical name, for example {"R. Kumar": "Ravi Kumar"}. Keep this file private and outside version control. Relative paths are resolved from the backend working directory. The Docker example does not mount an alias file. If changing the backend port, also update the Vite proxy in frontend/vite.config.js.

## Detection and normalization

Regex rules recognize structured identifiers and Indian mobile numbers. Bank numbers require nearby account context. Aadhaar uses a Verhoeff checksum and GSTIN uses its base-36 checksum. Recognizable labeled identifiers are still hidden when their checksums fail. A valid format or checksum cannot establish ownership or authenticity. The analysis response includes format_valid when applicable.

spaCy recognizes person names locally. Context rules supplement it for common introductions and lowercase names. Unicode normalization, case folding, punctuation and whitespace normalization unify equivalent spellings. An initial can resolve to a unique matching full name in the same message. Ambiguous initials remain separate. Confirmed aliases can resolve across messages. Session numbering uses keyed digests in a bounded, locked, expiring in-memory cache. Numbering can reset on eviction or server restart. Restoration values remain request-local. When multiple spellings share a token, restoration uses the longest spelling in that request.

## Security boundary

The guard checks span integrity, exact replacement, vault consistency, residual known values and a second local detection pass. Any failure prevents provider invocation. There is no fallback to the original message. Unknown response tokens cause a safe failure. Request validation errors do not echo input. The server disables access logging in its supplied launcher and sends no-store headers.

Gemini is disabled by default. When enabled, outbound text must also pass a restricted vocabulary and contextual-number policy. This intentionally blocks many ordinary messages that cannot be confidently approved. The API key is sent in a header over HTTPS. The provider receives a fixed instruction and validated text only. No original message, vault or alias file is passed to the provider.

The integration uses the [Gemini generateContent REST API](https://aistudio.google.com/api-reference/generate-content/generate-content). Model availability depends on the configured account and model name.

Detection is imperfect. Local NER can miss names, ambiguous identifiers can be misclassified, and ordinary words can also be names. The outbound vocabulary reduces risk but cannot prove that arbitrary text contains no private information. Keep external processing disabled until the organization has reviewed the detector, egress policy and representative data. The included sample scores are not a production privacy guarantee. For production, add authentication, authorization, TLS, rate limits, controlled egress, operational logging review and a formal privacy assessment. Do not expose this local application to the public internet as configured.

## API

| Method | Path | Behavior |
| --- | --- | --- |
| GET | /health | Backend and provider status |
| POST | /api/analyze | Entity spans and category counts |
| POST | /api/anonymize | Validated anonymized message and spans |
| POST | /api/process | Validate, process and restore a response |
| GET | /api/samples | Synthetic messages and expected spans |
| POST | /api/evaluate | Exact-span evaluation against sample labels |

Message requests accept a message, optional UUID session_id and mode of reply or summary. Evaluation accepts an optional sample_ids list. A privacy failure returns HTTP 422. Provider failures return HTTP 502. API documentation is available at /docs on the backend.

## Samples and evaluation

The dataset includes all seven categories, repeated name and phone variants, and negative cases for prices, dates, invoices, orders and tracking references. All identifiers are fictional test strings and are not verified credentials.

Evaluation compares predicted type and exact character offsets with independently written labels. Precision is TP / (TP + FP), recall is TP / (TP + FN), and F1 is their harmonic mean. Zero denominators produce zero. Reports include category metrics and caught, missed and falsely detected spans per synthetic case. A true_negative case is a negative sample with no predictions. Metrics count mentions, while session tokens identify normalized entities.

## Tests

From the project root:

    Set-Location backend
    ..\.venv\Scripts\python.exe -m pytest -q
    Set-Location ..\frontend
    npm run build
    npm test
    Set-Location ..

The backend suite includes a spy provider that must receive zero calls on detection, anonymization, mapping and guard failures. Real Gemini calls are not part of the tests.

## Docker

With Docker installed, run from the project root:

    docker compose up --build

Open http://localhost:5173. The frontend container proxies API requests to the backend. Both published ports bind to loopback. Stop with:

    docker compose down

The default Docker provider is mock. To opt into Gemini, configure AI_PROVIDER and GEMINI_API_KEY in the local .env before starting. The image build downloads dependencies and the local model.

## Limitations and future work

Name recognition depends on language and context. Initials are not proof of identity, and similar full names are never automatically merged. Plain numeric strings may be ambiguous without labels. Only Indian mobile formats are recognized as phones. Restoration uses one spelling per token. The session cache is process-local and is not shared between workers. No persistent message history is kept by the application.

Future work includes organization-specific evaluation sets, broader language support, stronger egress review, authenticated multi-user deployment and independent security testing.

## Gemini usage monitor

Open **Usage** in the dashboard header. The view refreshes every 15 seconds and offers today, 7-day and 28-day reports. It shows completed outbound Gemini attempts, successful responses, errors, HTTP 429 responses and provider-reported input and candidate output tokens. Mock calls and requests blocked before reaching Gemini are excluded. Missing token counts are excluded from totals and reported separately.

The monitor stores only timestamps, model names, outcome/status and token counts in `backend/.local/usage.sqlite3`. It does not store messages, responses or keys. Records are pruned after 35 days on the next write. Docker uses a named volume for this directory. History starts when the monitor is installed and cannot be backfilled from Google.

Daily windows use Pacific time. The minute window is a local rolling estimate based on completed calls. The monitor covers this backend and the currently configured model only. Google quotas can be shared across a project and can change. Check [Google AI Studio](https://aistudio.google.com/rate-limit?timeRange=last-28-days) for project-wide usage and active limits.

Optionally add reference limits to `.env` using the values shown for your model and project in AI Studio.

    GEMINI_RPM_LIMIT=0
    GEMINI_INPUT_TPM_LIMIT=0
    GEMINI_RPD_LIMIT=0

Zero means no reference limit is displayed. These settings do not enforce quotas or change Google's limits. Restart the backend after editing `.env`. The read-only API is available at `GET /api/usage?days=28`.

