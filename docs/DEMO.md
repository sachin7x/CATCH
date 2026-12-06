# Local demo

Run: `python -m v_app`

Open http://127.0.0.1:8080/web/index.html.

The local UI and API are a wiring demo, not a connected assistant. No model provider or task-specific independent verifier is configured. The worker returns an explicit placeholder and the API reports `unknown`; it must not claim a model completion or write the result to the verified cache.

The microphone button uses the browser SpeechRecognition API and routes the recognized utterance through the same server execution path. Speech recognition is browser-provided, not a realtime model session. Production voice should use a realtime provider adapter while keeping persistent conversations and verified artifacts outside the provider session.

Sessions remain in process memory and are lost on restart. Do not use this demo for multi-user or production workloads.
