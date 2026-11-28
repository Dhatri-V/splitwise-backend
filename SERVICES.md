# Services

The app now runs as three small services instead of one:

```
Frontend → Gateway (8080) → Expenses (8000, main.py) → SQLite
                          → Balances (8001) → Expenses
```

| Service | File | Job |
| --- | --- | --- |
| Expenses | `main.py` | Save, edit and delete bills (unchanged). |
| Balances | `services/balances.py` | Split every bill equally and work out who owes whom. |
| Gateway | `services/gateway.py` | The front door. Sends `/api/expenses` and `/api/balances` to the right service. |

If a service is down, the gateway says which one (`502 balances service unavailable`) and the rest keeps working.

## Run locally

Terminal 1 (keeps running):

```bash
pip install -r requirements.txt
./scripts/run_services.sh          # starts all three backend services
```

Terminal 2:

```bash
cd frontend && npm install && npm run dev   # UI on http://localhost:5173
```

The frontend talks only to the gateway (`VITE_API_URL`, default `http://127.0.0.1:8080/api`).

## Try a failure

Stop the balances service (Ctrl+C its process, or `kill $(lsof -ti tcp:8001)`) and reload the UI:
expenses still load, and "Who owes whom" shows `balances service unavailable`.
