# API & Event Communication Contracts

## 1. REST / HTTP Endpoints

### `POST /api/engine/start`
- **Description:** Triggers the multi-threaded trading engine.
- **Response:**
  ```json
  { "status": "success", "message": "Engine threads initialized" }