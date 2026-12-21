# Development record

## 1. Architecture and configuration
Created the backend and frontend layouts, configuration templates and ignore files. The browser talks to the local API through a development proxy. The default provider is local.

## 2. FastAPI backend
Added typed request and response schemas, routes, safe error handling and a health endpoint. The gateway owns the workflow.

## 3. PII detection
Implemented local regex rules, spaCy NER, overlap resolution and Indian identifier checks. Context distinguishes bank accounts from ordinary numbers. Invalid but recognizable labeled identifiers are still hidden.

## 4. Entity normalization
Added Unicode, case, whitespace and punctuation normalization, optional confirmed aliases and conservative initial matching. Session numbering stores keyed digests in a bounded, locked cache.

## 5. Anonymization and vault
Added right-to-left replacement and request-local restoration data. Vault integrity is checked before egress and cleared in a finally block.

## 6. Restoration
Added local token restoration and rejection of unknown tokens.

## 7. Privacy guard
Added span, mapping, residual detection and outgoing text checks. Optional external egress also uses a restricted vocabulary and contextual number policy. Failures prevent provider calls.

## 8. Mock AI
Added local reply and summary generation behind the protected-message interface.

## 9. React dashboard
Added the responsive composer, connection status, sample picker, task selection and error states.

## 10. Comparison
Added side-by-side original, outbound and restored views with entity highlighting.

## 11. Samples and evaluation
Added 16 fictional messages with independent span annotations and exact-match metrics by category.

## 12. Testing
Added detector, normalization, restoration, security and API tests. Run the commands in README to reproduce the current results.

## 13. Optional Gemini
Added an opt-in provider using an environment key and a fixed HTTPS endpoint. No real provider call is made in tests.

## 14. Documentation and deployment
Added Windows setup instructions, Docker builds and a local reverse proxy. See README for limitations and deployment boundaries.

## Files and verification by phase

| Phase | Files | Verification |
| --- | --- | --- |
| 1 | .env.example, .gitignore, .dockerignore, requirements.txt, package.json | Checked the empty workspace and installed dependencies locally |
| 2 | backend/app/main.py, serve.py, api/routes.py, models/schemas.py, core/config.py | API tests cover health and request validation |
| 3 | services/pii_detector.py, utils/validators.py | Category, checksum and ordinary-number tests |
| 4 | services/entity_normalizer.py | Case, punctuation, alias and ambiguity tests |
| 5 | services/anonymizer.py, services/mapping_vault.py | Repeated tokens and isolated vault tests |
| 6 | services/deanonymizer.py | Known and unknown token tests |
| 7 | services/privacy_guard.py, services/gateway.py | Provider spy receives zero calls on validation failures |
| 8 | services/ai_service.py | Local mock exercised through the API |
| 9 | frontend/src/App.jsx, main.jsx, index.css, components/, services/ | Production build and browser verification |
| 10 | components/ComparisonView.jsx, EntityHighlight.jsx | Browser verified all three stages |
| 11 | sample_data/sample_messages.json, services/evaluation_service.py, components/DetectionSummary.jsx | Evaluation dialog and independent-label tests |
| 12 | backend/tests/, backend/pytest.ini, frontend/tests/ | Full pytest and Node test suites |
| 13 | services/ai_service.py, services/privacy_guard.py | Mock HTTP transport checks the Gemini payload without a live request |
| 14 | README.md, PROJECT_REPORT.md, Dockerfiles, frontend/nginx.conf, docker-compose.yml | Local HTTP smoke test completed; Docker build was not run |

Paths without a backend prefix in phases 2–8 and 11 refer to backend/app. Component paths refer to frontend/src. The report records results and remaining limitations.

