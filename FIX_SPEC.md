# Emergency Fix: API Base URL Binding

## Problem
Frontend `app.js` uses relative paths (`fetch('/api/...')`), which fail inside Electron's `file://` protocol with `net::ERR_FILE_NOT_FOUND`.

## Required Fixes

### 1. Update `web/app.js`
Define a central API base URL at the top of `app.js` pointing to the Python FastAPI/HTTP server:

```javascript
const API_BASE_URL = '[http://127.0.0.1:8000](http://127.0.0.1:8000)';
const WS_BASE_URL = 'ws://127.0.0.1:8000';